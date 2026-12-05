"""Unified Google Gemini sidecar for Open WebUI (TTS + STT + Document Extraction).

Runs 100% on official paid Google Gemini APIs via a single GEMINI_API_KEY:
1. POST /v1/audio/speech         — OpenAI-compatible TTS via gemini-3.8-flash-tts
2. GET  /v1/audio/voices         — Lists Gemini prebuilt multilingual voices for Open WebUI UI
3. POST /v1/audio/transcriptions — OpenAI-compatible STT via gemini-3.5-transcribe (or Flash)
4. PUT  /process                 — Open WebUI External Document Loader (PDF/image -> Markdown)
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import io
import logging
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Optional
from urllib.parse import unquote

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from google import genai
from google.genai import types
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("gemini-proxy")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
PROXY_API_KEY = os.environ.get("PROXY_API_KEY", "").strip()
DEFAULT_TTS_MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts").strip()
DEFAULT_TTS_VOICE = os.environ.get("GEMINI_TTS_VOICE", "Puck").strip()
DEFAULT_STT_MODEL = os.environ.get("GEMINI_STT_MODEL", "gemini-3.5-transcribe").strip()
DEFAULT_DOC_MODEL = os.environ.get("GEMINI_DOC_MODEL", "gemini-4-hydrogen").strip()

INLINE_BYTE_LIMIT = 18 * 1024 * 1024

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY environment variable is required")

client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})

app = FastAPI(title="Gemini Open WebUI Unified Bridge (TTS/STT/Docs)", docs_url=None, redoc_url=None)

GEMINI_VOICES = [
    {"id": "Puck", "name": "Puck (Multilingual)"},
    {"id": "Aoede", "name": "Aoede (Multilingual)"},
    {"id": "Kore", "name": "Kore (Multilingual)"},
    {"id": "Charon", "name": "Charon (Multilingual)"},
    {"id": "Zephyr", "name": "Zephyr (Multilingual)"},
    {"id": "Leda", "name": "Leda (Multilingual)"},
    {"id": "Callirrhoe", "name": "Callirrhoe (Multilingual)"},
    {"id": "Fenrir", "name": "Fenrir (Multilingual)"},
    {"id": "Orus", "name": "Orus (Multilingual)"},
]

# Map standard OpenAI fallback voice names to Gemini prebuilt multilingual voices
OPENAI_TO_GEMINI_VOICE = {
    "alloy": "Puck",
    "echo": "Charon",
    "fable": "Zephyr",
    "onyx": "Charon",
    "nova": "Aoede",
    "shimmer": "Kore",
}

AUDIO_EXT_TO_MIME = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mp3",
    ".mpeg": "audio/mp3",
    ".mpga": "audio/mp3",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}

TEXT_EXTENSIONS = {
    ".md",
    ".markdown",
    ".txt",
    ".csv",
    ".tsv",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
    ".html",
    ".htm",
}

GEMINI_DOC_EXT_TO_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".heic": "image/heic",
    ".heif": "image/heif",
}

BASE_TRANSCRIPTION_PROMPT = (
    "Transcribe the spoken audio verbatim into plain text.\n"
    "Rules:\n"
    "- The speaker is a German secondary-school student who may speak German, French, "
    "or mix German and French within the same sentence (code-switching).\n"
    "- Keep every spoken word in its original spoken language. NEVER translate between German and French.\n"
    "- When French words or phrases are spoken (even hesitantly or with a German accent), "
    "transcribe them in proper French spelling with accents (e.g., 'je suis allé', 'c’est', 'où').\n"
    "- Output ONLY the raw transcript with standard punctuation. No timestamps, no speaker labels, "
    "no markdown, no quotes, and no explanations.\n"
    "- If the audio contains only silence, clicks, breathing, or unintelligible background noise, "
    "return an empty string."
)

DOCUMENT_TO_MARKDOWN_PROMPT = (
    "Convert the entire attached document faithfully into clean GitHub-Flavored Markdown.\n"
    "Strict rules:\n"
    "- Extract EVERY page completely in its original language (German, French, or English). "
    "NEVER summarize, skip sections, or translate.\n"
    "- Preserve heading hierarchy, bullet/numbered lists, and multi-column layouts in natural reading order.\n"
    "- Convert all tables into clean Markdown tables without dropping cells or columns.\n"
    "- Transcribe all math, physics, and chemistry formulas accurately in LaTeX ($...$ inline, $$...$$ display), "
    "preserving German decimal commas (e.g. 3,5), unit brackets (e.g. [F] = 1 N), chemical state symbols "
    "(s), (l), (g), (aq), and all German umlauts and French accents.\n"
    "- For diagrams, circuits, graphs, or technical drawings, insert a concise [Diagram: ...] description "
    "capturing all labels, axes, units, and key values.\n"
    "- Output ONLY the Markdown content itself — no introductory sentence, no commentary, and no outer "
    "```markdown code fence."
)

OUTER_MD_FENCE_RE = re.compile(r"^\s*```(?:markdown|md)?\s*\n(.*?)\n```\s*$", re.DOTALL | re.IGNORECASE)
LATEX_BLOCK_RE = re.compile(r"\$\$(.*?)\$\$|\$([^$\n]+)\$|\\\[(.*?)\\\]|\\\((.*?)\\\)", re.DOTALL)
LATEX_RAW_HINT_RE = re.compile(r"\\(?:begin|end|mid|cdot|frac|sqrt|mathbb|quad|aligned|text|Delta|varphi|neq|pm|approx)\b")


class SpeechRequest(BaseModel):
    model: Optional[str] = None
    input: str
    voice: Optional[str] = None
    response_format: Optional[str] = "mp3"
    speed: Optional[float] = 1.0


def verify_auth(authorization: Optional[str] = Header(default=None)) -> None:
    if not PROXY_API_KEY:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token, PROXY_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")


def latex_to_german_speech(expr: str) -> str:
    """Convert a LaTeX math expression into natural spoken German so TTS stays in German."""
    s = expr
    # Remove environment wrappers & alignment/spacing tokens
    s = re.sub(r"\\begin\{[^}]+\}", "", s)
    s = re.sub(r"\\end\{[^}]+\}", "", s)
    # Line breaks inside aligned/cases blocks become natural pauses (must run before \s spacing strip)
    s = re.sub(r"\\\\\s*", ". ", s)
    s = re.sub(r"\\(?:q?quad\b|,|;|!|:|\s)", " ", s)
    s = s.replace("\\left", "").replace("\\right", "")
    s = s.replace("&", " ")

    # Unwrap \text{...} / \mathrm{...} / \operatorname{...}
    s = re.sub(r"\\(?:text|mathrm|mathbf|operatorname)\{([^}]*)\}", r" \1 ", s)

    # Fractions & roots (simple non-nested forms)
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r" \1 geteilt durch \2 ", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r" Wurzel aus \1 ", s)

    # Blackboard bold sets (German Grade 8 math)
    s = re.sub(r"\\mathbb\{L\}", " Lösungsmenge L ", s)
    s = re.sub(r"\\mathbb\{D\}", " Definitionsmenge D ", s)
    s = re.sub(r"\\mathbb\{R\}", " reelle Zahlen ", s)
    s = re.sub(r"\\mathbb\{Q\}", " rationale Zahlen ", s)
    s = re.sub(r"\\mathbb\{Z\}", " ganze Zahlen ", s)
    s = re.sub(r"\\mathbb\{N\}", " natürliche Zahlen ", s)

    # German equivalence command bar (\mid or | followed by operation)
    s = re.sub(r"\\mid\b", ", Strich ", s)
    s = re.sub(r"\|\s*(?=[+\-:·*])", ", Strich ", s)

    # Common operators & Greek symbols
    replacements = [
        (r"\\setminus\b", " ohne "),
        (r"\\cdot\b", " mal "),
        (r"\\times\b", " mal "),
        (r"\\div\b", " geteilt durch "),
        (r"\\pm\b", " plus minus "),
        (r"\\neq\b", " ungleich "),
        (r"\\approx\b", " ungefähr "),
        (r"\\leq\b", " kleiner gleich "),
        (r"\\geq\b", " größer gleich "),
        (r"\\rightarrow\b", " reagiert zu "),
        (r"\\to\b", " nach "),
        (r"\\Delta\b", " Delta "),
        (r"\\varphi\b", " Phi "),
        (r"\\phi\b", " Phi "),
        (r"\\rho\b", " Rho "),
        (r"\\theta\b", " Theta "),
        (r"\\pi\b", " Pi "),
    ]
    for pat, rep in replacements:
        s = re.sub(pat, rep, s)

    # Exponents
    s = re.sub(r"\^\{([^}]+)\}", r" hoch \1 ", s)
    s = re.sub(r"\^([0-9a-zA-Z])", r" hoch \1 ", s)
    # Strip remaining braces and unknown backslash commands
    s = s.replace("\\{", " ").replace("\\}", " ")
    s = re.sub(r"\\[a-zA-Z]+", " ", s)
    s = s.replace("{", " ").replace("}", " ")

    # Verbalize bare math symbols inside the formula
    s = s.replace("=", " gleich ")
    s = s.replace("+", " plus ")
    s = s.replace("–", " minus ")
    s = s.replace("-", " minus ")
    s = s.replace(":", " geteilt durch ")
    s = s.replace("·", " mal ")
    s = s.replace("*", " mal ")

    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([.,])", r"\1", s)
    return s


def prepare_tts_text(text: str) -> str:
    """Clean Markdown and convert LaTeX math to spoken German before sending to Gemini TTS."""
    # Open WebUI splits messages by punctuation; sometimes a chunk contains raw LaTeX
    # whose opening/closing $$ was in an adjacent chunk.
    if LATEX_BLOCK_RE.search(text):
        cleaned = LATEX_BLOCK_RE.sub(
            lambda m: " " + latex_to_german_speech(next(g for g in m.groups() if g is not None)) + " ",
            text,
        )
    elif LATEX_RAW_HINT_RE.search(text):
        cleaned = latex_to_german_speech(text)
    else:
        cleaned = text

    # Strip leftover markdown formatting characters that can confuse TTS
    cleaned = re.sub(r"[`*_#]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or text.strip()


def resolve_audio_mime(upload: UploadFile) -> str:
    content_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
    if content_type.startswith("audio/") and content_type != "audio/octet-stream":
        return "audio/mp3" if content_type == "audio/mpeg" else content_type
    suffix = Path(upload.filename or "").suffix.lower()
    return AUDIO_EXT_TO_MIME.get(suffix, "audio/webm")


def resolve_doc_mime(filename: str, content_type_header: Optional[str]) -> str:
    content_type = (content_type_header or "").split(";", 1)[0].strip().lower()
    suffix = Path(filename).suffix.lower()
    if suffix in GEMINI_DOC_EXT_TO_MIME:
        return GEMINI_DOC_EXT_TO_MIME[suffix]
    if content_type in GEMINI_DOC_EXT_TO_MIME.values():
        return content_type
    if suffix in TEXT_EXTENSIONS or content_type.startswith("text/"):
        return content_type or "text/plain"
    return content_type or "application/octet-stream"


def wrap_pcm_as_wav(audio_bytes: bytes, sample_rate: int = 24000) -> bytes:
    if audio_bytes[:4] == b"RIFF":
        return audio_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_bytes)
    return buf.getvalue()


def transcode_wav(wav_bytes: bytes, target_format: str, speed: float = 1.0) -> tuple[bytes, str]:
    fmt = (target_format or "mp3").lower().strip()
    clamped_speed = max(0.5, min(2.0, float(speed or 1.0)))
    needs_speed = abs(clamped_speed - 1.0) > 0.02

    if fmt == "wav" and not needs_speed:
        return wav_bytes, "audio/wav"

    ffmpeg_formats = {
        "mp3": ("mp3", "libmp3lame", "audio/mpeg"),
        "opus": ("ogg", "libopus", "audio/ogg"),
        "aac": ("adts", "aac", "audio/aac"),
        "flac": ("flac", "flac", "audio/flac"),
        "wav": ("wav", "pcm_s16le", "audio/wav"),
    }
    muxer, codec, media_type = ffmpeg_formats.get(fmt, ("mp3", "libmp3lame", "audio/mpeg"))

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "pipe:0"]
    if needs_speed:
        cmd += ["-filter:a", f"atempo={clamped_speed:.2f}"]
    cmd += ["-c:a", codec]
    if codec == "libmp3lame":
        cmd += ["-b:a", "128k"]
    cmd += ["-f", muxer, "pipe:1"]

    proc = subprocess.run(cmd, input=wav_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg transcoding failed: {proc.stderr.decode('utf-8', errors='replace')}")
    return proc.stdout, media_type


def synthesize_speech_sync(text: str, voice_name: str, model_name: str) -> bytes:
    """Synthesize speech using Gemini TTS (Interactions API with generate_content fallback)."""
    if hasattr(client, "interactions"):
        try:
            interaction = client.interactions.create(
                model=model_name,
                input=[
                    {
                        "type": "user_input",
                        "content": [{"type": "text", "text": text}],
                    }
                ],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": voice_name}]},
            )
            audio_obj = getattr(interaction, "output_audio", None)
            if audio_obj is not None and getattr(audio_obj, "data", None):
                raw_data = audio_obj.data
                raw_bytes = base64.b64decode(raw_data) if isinstance(raw_data, str) else bytes(raw_data)
                return wrap_pcm_as_wav(raw_bytes)
        except Exception as exc:
            logger.warning("Interactions TTS failed (%s); falling back to generate_content", exc)

    response = client.models.generate_content(
        model=model_name,
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        ),
    )
    parts = response.candidates[0].content.parts
    for part in parts:
        inline = getattr(part, "inline_data", None)
        if inline and getattr(inline, "data", None):
            raw_data = inline.data
            raw_bytes = base64.b64decode(raw_data) if isinstance(raw_data, str) else bytes(raw_data)
            return wrap_pcm_as_wav(raw_bytes)
    raise RuntimeError("Gemini TTS response contained no audio bytes")


def extract_interaction_text(interaction: object) -> str:
    direct = getattr(interaction, "output_text", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    outputs = getattr(interaction, "outputs", None) or []
    chunks: list[str] = []
    for item in outputs:
        txt = getattr(item, "text", None)
        if isinstance(txt, str) and txt.strip():
            chunks.append(txt.strip())
        elif isinstance(item, dict) and isinstance(item.get("text"), str):
            chunks.append(item["text"].strip())
    return " ".join(chunks).strip()


def build_stt_prompt(language: Optional[str], extra_prompt: Optional[str]) -> str:
    parts = [BASE_TRANSCRIPTION_PROMPT]
    if language:
        parts.append(f"Primary expected language hint: {language} (still preserve any code-switched words).")
    if extra_prompt:
        parts.append(f"Additional domain context: {extra_prompt}")
    return "\n".join(parts)


def transcribe_sync(
    audio_bytes: bytes,
    mime_type: str,
    filename: str,
    model_name: str,
    instruction: str,
) -> str:
    # Specialized gemini-*-transcribe models use the Interactions API with typed AudioContent
    if "transcribe" in model_name.lower() and hasattr(client, "interactions"):
        uploaded = None
        tmp_path: Optional[Path] = None
        try:
            if len(audio_bytes) <= INLINE_BYTE_LIMIT:
                audio_item = {
                    "type": "audio",
                    "data": base64.b64encode(audio_bytes).decode("ascii"),
                    "mime_type": mime_type,
                }
            else:
                suffix = Path(filename or "audio.webm").suffix or ".webm"
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(audio_bytes)
                    tmp_path = Path(tmp.name)
                uploaded = client.files.upload(
                    file=str(tmp_path),
                    config=types.UploadFileConfig(mime_type=mime_type),
                )
                audio_item = {
                    "type": "audio",
                    "uri": uploaded.uri,
                    "mime_type": getattr(uploaded, "mime_type", None) or mime_type,
                }
            response = client.interactions.create(model=model_name, input=[audio_item])
            return extract_interaction_text(response)
        finally:
            if uploaded is not None and getattr(uploaded, "name", None):
                try:
                    client.files.delete(name=uploaded.name)
                except Exception:
                    logger.warning("Failed to delete temporary audio file %s", uploaded.name)
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
    response = client.models.generate_content(
        model=model_name,
        contents=[instruction, audio_part],
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (response.text or "").strip()


def extract_document_sync(doc_bytes: bytes, mime_type: str, filename: str) -> str:
    uploaded_file = None
    tmp_path: Optional[Path] = None
    try:
        if len(doc_bytes) <= INLINE_BYTE_LIMIT:
            doc_input = types.Part.from_bytes(data=doc_bytes, mime_type=mime_type)
        else:
            suffix = Path(filename).suffix or ".pdf"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(doc_bytes)
                tmp_path = Path(tmp.name)
            uploaded_file = client.files.upload(
                file=str(tmp_path),
                config=types.UploadFileConfig(mime_type=mime_type),
            )
            doc_input = uploaded_file

        response = client.models.generate_content(
            model=DEFAULT_DOC_MODEL,
            contents=[DOCUMENT_TO_MARKDOWN_PROMPT, doc_input],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        markdown = (response.text or "").strip()
        fence_match = OUTER_MD_FENCE_RE.match(markdown)
        if fence_match:
            markdown = fence_match.group(1).strip()
        return markdown
    finally:
        if uploaded_file is not None and getattr(uploaded_file, "name", None):
            try:
                client.files.delete(name=uploaded_file.name)
            except Exception:
                logger.warning("Failed to delete temporary Gemini file %s", uploaded_file.name)
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "tts_model": DEFAULT_TTS_MODEL,
        "tts_voice": DEFAULT_TTS_VOICE,
        "stt_model": DEFAULT_STT_MODEL,
        "doc_model": DEFAULT_DOC_MODEL,
    }


@app.get("/v1/audio/voices", dependencies=[Depends(verify_auth)])
def list_voices() -> dict[str, list[dict[str, str]]]:
    return {"voices": GEMINI_VOICES}


@app.post("/v1/audio/speech", dependencies=[Depends(verify_auth)])
async def create_speech(req: SpeechRequest):
    raw_text = (req.input or "").strip()
    if not raw_text:
        raise HTTPException(status_code=400, detail="TTS input text is empty")

    spoken_text = prepare_tts_text(raw_text)
    requested_voice = (req.voice or DEFAULT_TTS_VOICE).strip()
    voice_name = OPENAI_TO_GEMINI_VOICE.get(requested_voice.lower(), requested_voice)
    requested_model = (req.model or "").strip()
    target_model = requested_model if requested_model.startswith("gemini-") else DEFAULT_TTS_MODEL

    try:
        wav_bytes = await asyncio.to_thread(synthesize_speech_sync, spoken_text, voice_name, target_model)
        out_bytes, media_type = await asyncio.to_thread(
            transcode_wav, wav_bytes, req.response_format or "mp3", req.speed or 1.0
        )
    except Exception as exc:
        logger.exception("Gemini TTS failed (model=%s, voice=%s)", target_model, voice_name)
        raise HTTPException(status_code=502, detail=f"Gemini TTS error: {exc}") from exc

    logger.info(
        "Synthesized %d chars with %s (voice=%s) -> %d bytes (%s)",
        len(spoken_text),
        target_model,
        voice_name,
        len(out_bytes),
        media_type,
    )
    return Response(content=out_bytes, media_type=media_type)


@app.post("/v1/audio/transcriptions", dependencies=[Depends(verify_auth)])
async def create_transcription(
    file: UploadFile = File(...),
    model: Optional[str] = Form(default=None),
    language: Optional[str] = Form(default=None),
    prompt: Optional[str] = Form(default=None),
    response_format: Optional[str] = Form(default="json"),
):
    audio_bytes = await file.read()
    if len(audio_bytes) < 100:
        logger.info("Ignoring empty/tiny audio payload (%d bytes)", len(audio_bytes))
        return PlainTextResponse("") if response_format == "text" else JSONResponse({"text": ""})

    mime_type = resolve_audio_mime(file)
    requested_model = (model or "").strip()
    target_model = requested_model if requested_model.startswith("gemini-") else DEFAULT_STT_MODEL
    instruction = build_stt_prompt(language, prompt)

    try:
        text = await asyncio.to_thread(
            transcribe_sync,
            audio_bytes,
            mime_type,
            file.filename or "audio.webm",
            target_model,
            instruction,
        )
    except Exception as exc:
        logger.exception("Gemini transcription failed (model=%s, mime=%s)", target_model, mime_type)
        raise HTTPException(status_code=502, detail=f"Gemini transcription error: {exc}") from exc

    logger.info(
        "Transcribed %d bytes (%s) with %s -> %d chars",
        len(audio_bytes),
        mime_type,
        target_model,
        len(text),
    )

    if response_format == "text":
        return PlainTextResponse(text)
    return JSONResponse({"text": text})


@app.put("/process", dependencies=[Depends(verify_auth)])
@app.post("/process", dependencies=[Depends(verify_auth)])
async def process_document(
    request: Request,
    x_filename: Optional[str] = Header(default="document.pdf", alias="X-Filename"),
    content_type: Optional[str] = Header(default=None, alias="Content-Type"),
):
    filename = unquote(x_filename or "document.pdf")
    raw_bytes = await request.body()
    if not raw_bytes:
        return JSONResponse({"page_content": "", "metadata": {"source": filename}})

    mime_type = resolve_doc_mime(filename, content_type)
    suffix = Path(filename).suffix.lower()

    if suffix in TEXT_EXTENSIONS or mime_type.startswith("text/"):
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_bytes.decode("latin-1", errors="replace")
        logger.info("Passed text document '%s' (%d bytes) straight through", filename, len(raw_bytes))
        return JSONResponse(
            {
                "page_content": text,
                "metadata": {"source": filename, "content_type": mime_type, "extractor": "passthrough"},
            }
        )

    if mime_type not in GEMINI_DOC_EXT_TO_MIME.values():
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported document type '{mime_type}' for '{filename}'. "
                "Upload PDF, Markdown/Text, or image files."
            ),
        )

    try:
        markdown = await asyncio.to_thread(extract_document_sync, raw_bytes, mime_type, filename)
    except Exception as exc:
        logger.exception("Gemini document extraction failed (file=%s, mime=%s)", filename, mime_type)
        raise HTTPException(status_code=502, detail=f"Gemini document extraction error: {exc}") from exc

    logger.info(
        "Extracted '%s' (%d bytes, %s) with %s -> %d chars Markdown",
        filename,
        len(raw_bytes),
        mime_type,
        DEFAULT_DOC_MODEL,
        len(markdown),
    )

    return JSONResponse(
        {
            "page_content": markdown,
            "metadata": {
                "source": filename,
                "content_type": mime_type,
                "extractor": f"gemini:{DEFAULT_DOC_MODEL}",
            },
        }
    )

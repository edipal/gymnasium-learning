#!/usr/bin/env python3
"""Idempotent one-shot bootstrapper for the Grade 8 Open WebUI + Gemini study stack.

Automates:
1. Initial Admin account creation (or sign-in on re-runs) with a generated one-time password
2. Downloading, registering, enabling, and configuring Valves for:
   - owndev/Open-WebUI-Functions google_gemini.py (using GEMINI_API_KEY from .env)
   - owndev/Open-WebUI-Functions google_search_tool.py (Global OFF)
3. Task Model (gemini-3.5-flash-lite) + custom Voice Mode Prompt
4. Default Interface Settings (Artifact Sandbox + Call Mode Issue #14756 fix)
5. Additive RBAC lockdown (clears global defaults, creates locked-down Schueler group)
6. Scoped Knowledge Bases (KB_Lessing_Methoden_Curricula, KB_Francais_A2_Lessing)
7. Workspace Skill (French_Artifact_UI_Kit) from prompts/skills/
8. Three Workspace Assistants (mint-wbs-coach, coach-francais, pruefungs-trainer) from prompts/assistants/
9. Seven Slash Commands (/tipp, /quiz, /klassenarbeit, /fehlercheck, /vokabeln, /sprachmittlung, /dialog)

Uses Python 3 standard library only — zero pip installs required on the VM host.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import string
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent

GEMINI_PIPE_URL = (
    "https://raw.githubusercontent.com/owndev/Open-WebUI-Functions/"
    "main/pipelines/google/google_gemini.py"
)
SEARCH_FILTER_URL = (
    "https://raw.githubusercontent.com/owndev/Open-WebUI-Functions/"
    "main/filters/google_search_tool.py"
)

PREFERRED_MODELS = [
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-4-carbon",
    "gemini-3.5-flash-lite",
]


def load_dotenv(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def extract_code_block(md_path: Path, lang: str = "text") -> str:
    content = md_path.read_text(encoding="utf-8")
    pattern = rf"```{re.escape(lang)}\s*\n(.*?)\n```"
    match = re.search(pattern, content, re.DOTALL)
    if not match:
        raise ValueError(f"Could not find ```{lang} block in {md_path}")
    return match.group(1).strip()


def parse_slash_commands(md_path: Path) -> list[dict[str, str]]:
    content = md_path.read_text(encoding="utf-8")
    pattern = r"##\s+\d+\.\s+`(/[^`]+)`\s+[—-]\s+([^\n]+)\n+```text\n(.*?)\n```"
    commands: list[dict[str, str]] = []
    for match in re.finditer(pattern, content, re.DOTALL):
        cmd, title, body = match.group(1).strip(), match.group(2).strip(), match.group(3).strip()
        commands.append({"command": cmd, "name": title, "content": body})
    if len(commands) != 7:
        raise ValueError(f"Expected 7 slash commands in {md_path}, parsed {len(commands)}")
    return commands


def generate_temp_password(length: int = 20) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in pwd)
            and any(c.isupper() for c in pwd)
            and any(c.isdigit() for c in pwd)
            and any(c in "!@#$%^&*" for c in pwd)
        ):
            return pwd


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "gymnasium-learning-bootstrap/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


class OpenWebUIClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.token: str | None = None

    def request(
        self,
        method: str,
        path: str,
        payload: Any = None,
        allow_error: bool = False,
    ) -> tuple[int, Any]:
        url = f"{self.base_url}{path}"
        headers = {"Accept": "application/json"}
        data = None
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, (json.loads(raw) if raw.strip() else None)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = raw
            if allow_error:
                return exc.code, body
            raise RuntimeError(f"{method} {path} failed ({exc.code}): {body}") from exc


def zero_all_booleans(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: zero_all_booleans(v) for k, v in obj.items()}
    if isinstance(obj, bool):
        return False
    return obj


def build_schueler_permissions(template: dict[str, Any]) -> dict[str, Any]:
    perms = zero_all_booleans(template)
    # Apply exact allowlist from blueprint (only toggling keys that exist in this Open WebUI version)
    allow_map = {
        "chat": {
            "file_upload": True,
            "stt": True,
            "tts": True,
            "call": True,
            "delete": True,
            "edit": True,
            "continue_response": True,
            "regenerate_response": True,
            "temporary": True,
            "controls": False,
            "system_prompt": False,
            "params": False,
            "valves": False,
            "temporary_enforced": False,
        },
        "features": {
            "folders": True,
            "web_search": True,
            "memories": True,
            "notes": True,
            "code_interpreter": False,
            "channels": False,
            "api_keys": False,
            "direct_tool_servers": False,
            "image_generation": False,
        },
        "settings": {
            "interface": False,
        },
    }
    for section, flags in allow_map.items():
        if section in perms and isinstance(perms[section], dict):
            for key, val in flags.items():
                if key in perms[section]:
                    perms[section][key] = val
    return perms


def resolve_model_id(available_ids: list[str], preferred_suffixes: list[str]) -> str | None:
    for suffix in preferred_suffixes:
        for mid in available_ids:
            if mid == suffix or mid.endswith(f".{suffix}") or mid.endswith(f"/{suffix}"):
                return mid
    for suffix in preferred_suffixes:
        for mid in available_ids:
            if suffix in mid:
                return mid
    return None


def upsert_function(
    client: OpenWebUIClient,
    func_id: str,
    name: str,
    description: str,
    source_code: str,
    want_active: bool = True,
    want_global: bool = False,
) -> None:
    status, existing = client.request("GET", f"/api/v1/functions/id/{func_id}", allow_error=True)
    payload = {
        "id": func_id,
        "name": name,
        "content": source_code,
        "meta": {"description": description, "manifest": {}},
    }
    if status == 200 and existing:
        client.request("POST", f"/api/v1/functions/id/{func_id}/update", payload)
        print(f"  [ok] Updated function '{func_id}'")
    else:
        client.request("POST", "/api/v1/functions/create", payload)
        print(f"  [ok] Created function '{func_id}'")

    _, current = client.request("GET", f"/api/v1/functions/id/{func_id}")
    if bool(current.get("is_active")) != want_active:
        client.request("POST", f"/api/v1/functions/id/{func_id}/toggle")
    if bool(current.get("is_global")) != want_global:
        client.request("POST", f"/api/v1/functions/id/{func_id}/toggle/global")


def configure_gemini_valves(client: OpenWebUIClient, func_id: str, gemini_api_key: str) -> None:
    _, current_valves = client.request("GET", f"/api/v1/functions/id/{func_id}/valves")
    _, spec = client.request("GET", f"/api/v1/functions/id/{func_id}/valves/spec")
    props = (spec or {}).get("properties", {}) if isinstance(spec, dict) else {}
    valves = dict(current_valves) if isinstance(current_valves, dict) else {}

    desired = {
        "GEMINI_API_KEY": gemini_api_key,
        "GOOGLE_API_KEY": gemini_api_key,
        "MODEL_WHITELIST": ",".join(PREFERRED_MODELS),
        "GOOGLE_MODEL_WHITELIST": ",".join(PREFERRED_MODELS),
        "INCLUDE_THOUGHTS": True,
        "GOOGLE_INCLUDE_THOUGHTS": True,
        "IMAGE_MAX_DIMENSION": 2048,
        "GOOGLE_IMAGE_MAX_DIMENSION": 2048,
        "IMAGE_COMPRESSION_QUALITY": 85,
        "GOOGLE_IMAGE_COMPRESSION_QUALITY": 85,
        "IMAGE_HISTORY_MAX_REFERENCES": 5,
        "GOOGLE_IMAGE_HISTORY_MAX_REFERENCES": 5,
        "IMAGE_DEDUP_HISTORY": True,
        "GOOGLE_IMAGE_DEDUP_HISTORY": True,
        "IMAGE_ADD_LABELS": True,
        "GOOGLE_IMAGE_ADD_LABELS": True,
    }

    applied_keys: list[str] = []
    for key, val in desired.items():
        if key in props or key in valves:
            valves[key] = val
            applied_keys.append(key)

    client.request("POST", f"/api/v1/functions/id/{func_id}/valves/update", valves)
    print(f"  [ok] Configured '{func_id}' valves: {', '.join(applied_keys)}")


def ensure_group(client: OpenWebUIClient, name: str, description: str, permissions: dict[str, Any]) -> str:
    _, groups = client.request("GET", "/api/v1/groups/")
    for g in groups or []:
        if g.get("name") == name:
            gid = g["id"]
            client.request(
                "POST",
                f"/api/v1/groups/id/{gid}/update",
                {"name": name, "description": description, "permissions": permissions},
            )
            print(f"  [ok] Updated RBAC group '{name}' ({gid})")
            return gid
    _, created = client.request(
        "POST",
        "/api/v1/groups/create",
        {"name": name, "description": description, "permissions": permissions},
    )
    gid = created["id"]
    print(f"  [ok] Created RBAC group '{name}' ({gid})")
    return gid


def ensure_knowledge_base(
    client: OpenWebUIClient,
    name: str,
    description: str,
    access_grants: list[dict[str, Any]],
) -> dict[str, Any] | None:
    status, kbs = client.request("GET", "/api/v1/knowledge/", allow_error=True)
    if status != 200:
        print(f"  [warn] Knowledge API returned {status}; create '{name}' manually in Workspace -> Knowledge")
        return None
    items = kbs.get("items", kbs) if isinstance(kbs, dict) else (kbs or [])
    for kb in items:
        if isinstance(kb, dict) and kb.get("name") == name:
            print(f"  [ok] Knowledge Base '{name}' already exists ({kb.get('id')})")
            return kb
    status, created = client.request(
        "POST",
        "/api/v1/knowledge/create",
        {"name": name, "description": description, "access_grants": access_grants},
        allow_error=True,
    )
    if status == 200 and isinstance(created, dict):
        print(f"  [ok] Created Knowledge Base '{name}' ({created.get('id')})")
        return created
    print(f"  [warn] Could not create Knowledge Base '{name}' ({status}: {created})")
    return None


def upsert_skill(
    client: OpenWebUIClient,
    skill_id: str,
    name: str,
    description: str,
    content: str,
    access_grants: list[dict[str, Any]],
) -> None:
    status, existing = client.request("GET", f"/api/v1/skills/id/{skill_id}", allow_error=True)
    payload = {
        "id": skill_id,
        "name": name,
        "description": description,
        "content": content,
        "meta": {},
        "is_active": True,
        "access_grants": access_grants,
    }
    if status == 200 and existing:
        client.request("POST", f"/api/v1/skills/id/{skill_id}/update", payload)
        print(f"  [ok] Updated skill '{name}'")
    else:
        client.request("POST", "/api/v1/skills/create", payload)
        print(f"  [ok] Created skill '{name}'")


def upsert_model(client: OpenWebUIClient, model_payload: dict[str, Any]) -> None:
    mid = model_payload["id"]
    query = urllib.parse.urlencode({"id": mid})
    status, existing = client.request("GET", f"/api/v1/models/model?{query}", allow_error=True)
    if status == 200 and isinstance(existing, dict) and existing.get("id") == mid:
        client.request("POST", "/api/v1/models/model/update", model_payload)
        print(f"  [ok] Updated assistant '{mid}' (base: {model_payload['base_model_id']})")
    else:
        client.request("POST", "/api/v1/models/create", model_payload)
        print(f"  [ok] Created assistant '{mid}' (base: {model_payload['base_model_id']})")


def upsert_prompt(
    client: OpenWebUIClient,
    cmd_spec: dict[str, str],
    access_grants: list[dict[str, Any]],
    existing_by_cmd: dict[str, dict[str, Any]],
) -> None:
    raw_cmd = cmd_spec["command"]
    clean_cmd = raw_cmd.lstrip("/")
    existing = existing_by_cmd.get(clean_cmd) or existing_by_cmd.get(raw_cmd)

    def make_payload(command_value: str) -> dict[str, Any]:
        return {
            "command": command_value,
            "name": cmd_spec["name"],
            "content": cmd_spec["content"],
            "access_grants": access_grants,
        }

    if existing:
        pid = existing.get("id") or existing.get("command")
        status, resp = client.request(
            "POST",
            f"/api/v1/prompts/id/{pid}/update",
            make_payload(existing["command"]),
            allow_error=True,
        )
        if status == 200:
            print(f"  [ok] Updated slash command '/{clean_cmd}'")
            return
        print(f"  [warn] Update for '/{clean_cmd}' returned {status}: {resp}")
        return

    # Open WebUI v0.13 expects command without leading slash (or normalizes it); try both cleanly
    for candidate in (clean_cmd, raw_cmd):
        status, resp = client.request("POST", "/api/v1/prompts/create", make_payload(candidate), allow_error=True)
        if status == 200:
            print(f"  [ok] Created slash command '/{clean_cmd}'")
            return
    raise RuntimeError(f"Failed to create slash command '{raw_cmd}': {resp}")


def main() -> int:
    env = load_dotenv(ROOT_DIR / ".env")
    default_domain = env.get("WEBUI_DOMAIN", "").strip() or "study.example.com"
    default_url = f"https://{default_domain}"
    default_email = os.environ.get("ADMIN_EMAIL") or env.get("ADMIN_EMAIL") or f"admin@{default_domain}"
    default_name = os.environ.get("ADMIN_NAME") or env.get("ADMIN_NAME") or "Administrator"
    default_password = (
        os.environ.get("ADMIN_PASSWORD")
        or os.environ.get("ADMIN_INITIAL_PASSWORD")
        or env.get("ADMIN_INITIAL_PASSWORD", "")
    )
    if default_password == "CHANGE_ME":
        default_password = ""

    parser = argparse.ArgumentParser(description="Bootstrap Open WebUI with the Grade 8 Gemini study stack")
    parser.add_argument("--url", default=default_url, help=f"Open WebUI base URL (default: {default_url})")
    parser.add_argument("--email", default=default_email, help=f"Admin login email (default: {default_email})")
    parser.add_argument("--name", default=default_name, help=f"Admin display name (default: {default_name})")
    parser.add_argument("--password", default=default_password, help="Admin password (reads ADMIN_INITIAL_PASSWORD from .env, or auto-generates if unset)")
    args = parser.parse_args()

    gemini_api_key = os.environ.get("GEMINI_API_KEY") or env.get("GEMINI_API_KEY", "")
    if not gemini_api_key or gemini_api_key == "CHANGE_ME":
        print("ERROR: GEMINI_API_KEY is missing or still CHANGE_ME in .env", file=sys.stderr)
        return 1

    client = OpenWebUIClient(args.url)

    # 1. Authenticate (Auto-signup first Admin if fresh instance, else sign in)
    print(f"[1/8] Authenticating against {args.url} as {args.email}...")
    generated_password: str | None = None
    password = args.password
    if not password:
        candidate_pwd = generate_temp_password()
        status, resp = client.request(
            "POST",
            "/api/v1/auths/signup",
            {"name": args.name, "email": args.email, "password": candidate_pwd},
            allow_error=True,
        )
        if status == 200 and isinstance(resp, dict) and resp.get("token"):
            client.token = resp["token"]
            generated_password = candidate_pwd
            print(f"  [ok] Created initial Admin account '{args.email}' (role: {resp.get('role')})")
        else:
            print("  [info] Initial Admin account already exists — signing in instead.")
            password = getpass.getpass(f"  Enter existing Admin password for {args.email}: ")
            _, resp = client.request(
                "POST",
                "/api/v1/auths/signin",
                {"email": args.email, "password": password},
            )
            client.token = resp["token"]
            print(f"  [ok] Signed in as '{args.email}'")
    else:
        status, resp = client.request(
            "POST",
            "/api/v1/auths/signup",
            {"name": args.name, "email": args.email, "password": password},
            allow_error=True,
        )
        if status == 200 and isinstance(resp, dict) and resp.get("token"):
            client.token = resp["token"]
            print(f"  [ok] Created initial Admin account '{args.email}'")
        else:
            _, resp = client.request(
                "POST",
                "/api/v1/auths/signin",
                {"email": args.email, "password": password},
            )
            client.token = resp["token"]
            print(f"  [ok] Signed in as '{args.email}'")

    # 2. Install & configure Native Gemini Pipe + Google Search Filter
    print("[2/8] Installing owndev/Open-WebUI-Functions (google_gemini + google_search_tool)...")
    gemini_pipe_src = fetch_text(GEMINI_PIPE_URL)
    search_filter_src = fetch_text(SEARCH_FILTER_URL)
    upsert_function(
        client,
        func_id="google_gemini",
        name="Google Gemini Manifold",
        description="Native Google Gemini API pipe (google-genai) with thinking, vision dedup, and search grounding",
        source_code=gemini_pipe_src,
        want_active=True,
        want_global=False,
    )
    configure_gemini_valves(client, "google_gemini", gemini_api_key)

    upsert_function(
        client,
        func_id="google_search_tool",
        name="Google Search Grounding Filter",
        description="Translates Open WebUI web_search toggle into native Gemini Google Search Grounding",
        source_code=search_filter_src,
        want_active=True,
        want_global=False,
    )

    # Discover live Gemini model IDs exposed by the newly registered pipe
    _, models_resp = client.request("GET", "/api/models")
    raw_models = models_resp.get("data", []) if isinstance(models_resp, dict) else (models_resp or [])
    available_ids = [m["id"] for m in raw_models if isinstance(m, dict) and "id" in m]
    print(f"  [info] Discovered {len(available_ids)} live model(s): {', '.join(available_ids[:10])}")

    hydrogen_id = resolve_model_id(
        available_ids,
        ["gemini-4-hydrogen", "gemini-3-flash", "gemini-2.5-flash", "gemini-flash"],
    )
    neon_id = resolve_model_id(
        available_ids,
        ["gemini-4-neon", "gemini-3-pro", "gemini-2.5-pro", "gemini-pro"],
    ) or hydrogen_id
    task_id = resolve_model_id(
        available_ids,
        ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-4-hydrogen", "gemini-2.5-flash"],
    ) or hydrogen_id

    if not hydrogen_id:
        print("  [warn] No Gemini models discovered yet — falling back to 'google_gemini.gemini-4-hydrogen'")
        hydrogen_id = "google_gemini.gemini-4-hydrogen"
        neon_id = "google_gemini.gemini-4-neon"
        task_id = "google_gemini.gemini-3.5-flash-lite"

    # 3. Configure Task Model & Voice Mode Prompt
    print("[3/8] Configuring Task Model & Voice Mode Prompt...")
    voice_prompt = extract_code_block(ROOT_DIR / "prompts/assistants/voice-mode-prompt.md", "text")
    _, task_cfg = client.request("GET", "/api/v1/tasks/config")
    task_cfg["TASK_MODEL"] = task_id
    task_cfg["TASK_MODEL_EXTERNAL"] = task_id
    task_cfg["ENABLE_VOICE_MODE_PROMPT"] = True
    task_cfg["VOICE_MODE_PROMPT_TEMPLATE"] = voice_prompt
    client.request("POST", "/api/v1/tasks/config/update", task_cfg)
    print(f"  [ok] Task Model -> {task_id}; Voice Mode Prompt enabled")

    # 4. Harden Default Interface Settings (Artifact Sandbox + Call Mode Issue #14756 fix)
    print("[4/8] Applying Default Interface Settings (Artifact Sandbox + Call Mode fix)...")
    status, cfg_export = client.request("GET", "/api/v1/configs/export", allow_error=True)
    if status == 200 and isinstance(cfg_export, dict):
        ui_cfg = cfg_export.setdefault("ui", {})
        if isinstance(ui_cfg, dict):
            ui_cfg["detect_artifacts"] = True
            ui_cfg["iframe_sandbox_allow_scripts"] = True
            ui_cfg["iframe_sandbox_allow_forms"] = True
            ui_cfg["iframe_sandbox_allow_same_origin"] = False
            ui_cfg["show_emoji_in_call"] = False
            ui_cfg["voice_interruption"] = False
        imp_status, imp_resp = client.request(
            "POST", "/api/v1/configs/import", {"config": cfg_export}, allow_error=True
        )
        if imp_status == 200:
            print("  [ok] Updated UI defaults via /api/v1/configs/import")
        else:
            print(f"  [warn] /api/v1/configs/import returned {imp_status} ({imp_resp}); verify UI defaults manually")

    # 5. Additive RBAC Lockdown (Clear Global Defaults + Create Schueler Group)
    print("[5/8] Locking down global default permissions & creating 'Schueler' group...")
    _, perm_defaults = client.request("GET", "/api/v1/users/default/permissions/defaults")
    locked_defaults = zero_all_booleans(perm_defaults)
    client.request("POST", "/api/v1/users/default/permissions", locked_defaults)
    print("  [ok] Cleared ALL global default user permissions")

    schueler_perms = build_schueler_permissions(perm_defaults)
    schueler_group_id = ensure_group(
        client,
        name="Schueler",
        description="Grade 8 student group (Socratic assistants, audio/call mode, folders, notes; no system prompt/controls access)",
        permissions=schueler_perms,
    )
    schueler_read_grant = [
        {"principal_type": "group", "principal_id": schueler_group_id, "permission": "read"}
    ]

    # 6. Create Scoped Knowledge Bases & French_Artifact_UI_Kit Skill
    print("[6/8] Creating scoped Knowledge Bases & Workspace Skill...")
    kb_lessing = ensure_knowledge_base(
        client,
        name="KB_Lessing_Methoden_Curricula",
        description="Lessing-Gymnasium BP 2016 Curricula, GFS-Leitfaden, Quellenangaben, Fehlerkorrektur, Physik-Formelsammlung & publisher plans",
        access_grants=schueler_read_grant,
    )
    kb_francais = ensure_knowledge_base(
        client,
        name="KB_Francais_A2_Lessing",
        description="À plus! 3 (2012) Planungsraster, BW Sprachmittlung Bewertungsraster A2, Individuelle Fehlerkorrektur",
        access_grants=schueler_read_grant,
    )

    skill_html = extract_code_block(ROOT_DIR / "prompts/skills/French_Artifact_UI_Kit.md", "html")
    upsert_skill(
        client,
        skill_id="french_artifact_ui_kit",
        name="French_Artifact_UI_Kit",
        description="Reusable QWERTZ French accent toolbar + fr-FR SpeechSynthesis helper for null-origin Open WebUI HTML Artifacts",
        content=skill_html,
        access_grants=schueler_read_grant,
    )

    # 7. Create the 3 Workspace Assistants
    print("[7/8] Creating the 3 Grade 8 Workspace Assistants...")
    mint_prompt = extract_code_block(ROOT_DIR / "prompts/assistants/mint-wbs-coach.md", "text")
    fr_prompt = extract_code_block(ROOT_DIR / "prompts/assistants/coach-francais.md", "text")
    exam_prompt = extract_code_block(ROOT_DIR / "prompts/assistants/pruefungs-trainer.md", "text")

    def kb_ref(kb: dict[str, Any] | None) -> list[dict[str, Any]]:
        if not kb:
            return []
        return [{"type": "collection", "id": kb["id"], "name": kb["name"]}]

    assistants = [
        {
            "id": "mint-wbs-coach",
            "base_model_id": hydrogen_id,
            "name": "MINT & WBS Lern-Coach",
            "is_active": True,
            "access_grants": schueler_read_grant,
            "params": {
                "system": mint_prompt,
                "temperature": 0.3,
                "thinking_level": "medium",
                "function_calling": "native",
            },
            "meta": {
                "description": "Sokratischer Lern-Coach für Mathe, Physik, Chemie, NwT, WBS & GFS (Klasse 8 G8, Lessing-Gymnasium)",
                "capabilities": {
                    "vision": True,
                    "web_search": True,
                    "citations": True,
                    "builtin_tools": True,
                    "code_interpreter": False,
                },
                "filterIds": ["google_search_tool"],
                "knowledge": kb_ref(kb_lessing),
                "voice": {"tts_voice": "de-DE-FlorianMultilingualNeural"},
            },
        },
        {
            "id": "coach-francais",
            "base_model_id": hydrogen_id,
            "name": "Coach Français (A2)",
            "is_active": True,
            "access_grants": schueler_read_grant,
            "params": {
                "system": fr_prompt,
                "temperature": 0.4,
                "thinking_level": "low",
                "function_calling": "native",
            },
            "meta": {
                "description": "A2 Französisch-Coach für À plus! 3 (2012), Call Mode Rollenspiele, BW Sprachmittlung & Fehlerkorrektur",
                "capabilities": {
                    "vision": True,
                    "web_search": False,
                    "citations": True,
                    "builtin_tools": True,
                    "code_interpreter": False,
                },
                "filterIds": ["google_search_tool"],
                "knowledge": kb_ref(kb_francais),
                "voice": {"tts_voice": "fr-FR-VivienneMultilingualNeural"},
            },
        },
        {
            "id": "pruefungs-trainer",
            "base_model_id": neon_id,
            "name": "Prüfungs- & Quiz-Trainer",
            "is_active": True,
            "access_grants": schueler_read_grant,
            "params": {
                "system": exam_prompt,
                "temperature": 0.2,
                "thinking_level": "high",
                "function_calling": "native",
            },
            "meta": {
                "description": "Interaktive HTML-Quiz-Artifacts & realistische 45-Min-Klassenarbeiten nach BW-Erwartungshorizont",
                "capabilities": {
                    "vision": True,
                    "web_search": False,
                    "citations": True,
                    "builtin_tools": True,
                    "code_interpreter": False,
                },
                "knowledge": kb_ref(kb_lessing) + kb_ref(kb_francais),
                "skillIds": ["french_artifact_ui_kit"],
                "voice": {"tts_voice": "de-DE-SeraphinaMultilingualNeural"},
            },
        },
    ]

    for model_payload in assistants:
        upsert_model(client, model_payload)

    # 8. Create the 7 Slash Commands
    print("[8/8] Creating the 7 one-click Slash Commands...")
    _, existing_prompts = client.request("GET", "/api/v1/prompts/")
    existing_by_cmd = {
        p["command"].lstrip("/"): p for p in (existing_prompts or []) if isinstance(p, dict) and p.get("command")
    }
    for cmd_spec in parse_slash_commands(ROOT_DIR / "prompts/slash-commands/commands.md"):
        upsert_prompt(client, cmd_spec, schueler_read_grant, existing_by_cmd)

    print("\n" + "=" * 72)
    print("BOOTSTRAP COMPLETE!")
    print("=" * 72)
    print(f"URL:          {args.url}")
    print(f"Admin Name:   {args.name}")
    print(f"Admin Email:  {args.email}")
    if generated_password:
        print(f"Temp Pass:    {generated_password}")
    elif password:
        print("Temp Pass:    (from ADMIN_INITIAL_PASSWORD in .env)")
    print("\nIMPORTANT: Sign in now and immediately change the initial Admin password")
    print("           under Settings -> Account!")
    print("\nQuick UI verification (30 seconds):")
    print("  1. Admin Panel -> Settings -> General -> Default Interface Settings:")
    print("     Confirm 'Display Emoji in Call' = OFF and 'iframe Sandbox Allow Same Origin' = OFF.")
    print("  2. Admin Panel -> Users -> Add User for your son and assign him to group 'Schueler'.")
    print("  3. Upload your Lessing-Gymnasium & publisher PDFs into the two Knowledge Bases")
    print("     (Gemini automatically converts them to clean Markdown!).")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

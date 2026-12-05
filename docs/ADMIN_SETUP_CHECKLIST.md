# Open WebUI Admin Setup & Verification Checklist

## Option A — Automated One-Shot Bootstrap (Recommended)

Once `https://<WEBUI_DOMAIN>` shows the **"Welcome to your AI home. -> Get started"** screen, run on the VM:

```bash
cd ~/gymnasium-learning
python3 scripts/bootstrap-openwebui.py
```

This automatically creates the initial `Administrator` account (`admin@<WEBUI_DOMAIN>`, Open WebUI does not send emails — this is just the login identifier) using `ADMIN_INITIAL_PASSWORD` from `.env` (or a generated one-time password if not set), downloads & configures `google_gemini.py` + `google_search_tool.py` with your `.env` `GEMINI_API_KEY`, sets Task Model + Voice Mode Prompt, locks down global RBAC defaults, creates the `Schueler` group, creates both Knowledge Bases + `French_Artifact_UI_Kit` Skill, creates all 3 Assistants, and creates all 7 Slash Commands.

After it finishes:
1. Log in at `https://<WEBUI_DOMAIN>` and **change the temporary Admin password immediately** under **Settings -> Account**.
2. Double-check **Admin Panel -> Settings -> General -> Default Interface Settings** (`Display Emoji in Call = OFF`, `iframe Sandbox Allow Same Origin = OFF`).
3. Create your son's standard user account under **Admin Panel -> Users**, assign him to group `Schueler`, and upload your Lessing-Gymnasium & publisher PDFs to the two Knowledge Bases.

---

## Option B — Manual Reference Checklist (or Verification Details)

### 1. Admin Account & Native Gemini Pipeline

1. Open `https://<WEBUI_DOMAIN>`, click **Get started ->**, and register your **Admin** account (public sign-up closes automatically after the first user).
2. Go to **Admin Panel -> Functions -> + Create Function**.
3. Import `google_gemini.py` (v1.16.1+) from `https://github.com/owndev/Open-WebUI-Functions/blob/main/pipelines/google/google_gemini.py`, save, and toggle **ON**.
4. Click the **Gear (Valves)** icon on `google_gemini`:
   - `GEMINI_API_KEY`: Your Google AI Studio API key
   - `MODEL_WHITELIST` (`GOOGLE_MODEL_WHITELIST`): `gemini-4-hydrogen,gemini-4-neon,gemini-4-carbon,gemini-3.5-flash-lite`
   - `GOOGLE_INCLUDE_THOUGHTS`: `true`
   - `GOOGLE_IMAGE_MAX_DIMENSION`: `2048`
   - `GOOGLE_IMAGE_COMPRESSION_QUALITY`: `85`
   - `GOOGLE_IMAGE_HISTORY_MAX_REFERENCES`: `5`
   - `GOOGLE_IMAGE_DEDUP_HISTORY`: `true`
   - `GOOGLE_IMAGE_ADD_LABELS`: `true`
5. Import `google_search_tool.py` from `https://github.com/owndev/Open-WebUI-Functions/blob/main/filters/google_search_tool.py`, toggle **ON**, and keep its **Global** switch **OFF** (attach it only to specific Workspace Models).
6. Go to **Admin Panel -> Settings -> Interface -> Task Model** and set both Local and External Task Model to `gemini-3.5-flash-lite`.

---

## 2. Audio (TTS/STT), Call Mode Bug Fix & Artifact Sandbox

Most TTS/STT env vars are pre-configured by `compose.yml`. Verify these in the UI:

### Audio (`Admin Panel -> Settings -> Audio`)
- **TTS Engine:** `OpenAI` | **Base URL:** `http://openai-edge-tts:5050/v1` | **Model:** `tts-1` | **Default Voice:** `de-DE-FlorianMultilingualNeural` | **Response Splitting:** `Punctuation`
- **STT Engine:** `OpenAI` | **Base URL:** `http://gemini-stt-proxy:5051/v1` | **Model:** `gemini-3.5-flash-lite` (or your `.env` `GEMINI_STT_MODEL`)
- **Voice Calls Mode:** `Standard` (preserves Per-Model TTS Voices and full Socratic System Prompts)

### Default Interface Settings (`Admin Panel -> Settings -> General -> Default Interface Settings`)
- **Detect Artifacts Automatically:** `ON`
- **iframe Sandbox Allow Scripts:** `ON`
- **iframe Sandbox Allow Forms:** `ON`
- **iframe Sandbox Allow Same Origin:** `OFF` *(critical: isolates generated JS in opaque null origin)*
- **Display Emoji in Call:** `OFF` *(mandatory fix for Open WebUI Issue #14756 — leaving ON causes `400 Bad Request` and breaks Call Mode TTS)*
- **Allow Voice Interruption in Call:** `OFF` *(prevents hesitation noises from interrupting the French coach)*

### Voice Mode Prompt (`Admin Panel -> Settings -> Interface -> Voice Mode Prompt`)
- Paste the prompt from `prompts/assistants/voice-mode-prompt.md`.

---

## 3. Automatic Gemini Document Extraction, Knowledge Bases & Skills

1. **Verify Automatic Gemini PDF-to-Markdown (`Admin Panel -> Settings -> Documents`):**
   - Content Extraction Engine: `External` *(pre-configured by `compose.yml`)*
   - External Document Loader URL: `http://gemini-stt-proxy:5051` *(Open WebUI automatically sends `PUT /process`; PDFs & images are converted to clean Markdown + LaTeX + tables via Gemini, while `.md`/`.txt` pass straight through at zero API cost)*
   - Hybrid Search (`ENABLE_RAG_HYBRID_SEARCH`): `ON`
   - PDF Loader Mode: `Page Mode` -> Click **Save**
2. **Create Scoped Knowledge Bases (`Workspace -> Knowledge`):**
   - `KB_Lessing_Methoden_Curricula`: Lessing-Gymnasium *Schulcurricula BP 2016 (Kl. 5–10)*, *GFS-Leitfaden*, *Quellenangaben in GFS*, *Individuelle Fehlerkorrektur*, *Physik-Formelsammlung*, Klett *Stoffverteilungsplan Lambacher Schweizer 8 BW* (`733381.pdf`), C.C. Buchner *Inhaltsverzeichnis Chemie BW 8–10* (`5412.pdf`, pp. 14–156), Westermann *Synopse Wirtschaft und DU Kl. 8–10*.
   - `KB_Francais_A2_Lessing`: *Individuelle Fehlerkorrektur*, BW *Planungsraster À plus! 3* (`05_planungsraster_aplus.pdf`), *Sprachmittlung Bewertungsraster Standard 8/A2*.
3. **Create Workspace Skill (`Workspace -> Skills -> Create`):**
   - Name: `French_Artifact_UI_Kit`
   - Content: copy from `prompts/skills/French_Artifact_UI_Kit.md`.

---

## 4. Additive RBAC Lockdown (`Schueler` Group)

> Open WebUI permissions are strictly additive (`True` overrides `False`). Always clear global defaults first!

1. Go to **Admin Panel -> Users -> Groups -> Default Permissions** and toggle **every switch OFF**.
2. Create group `Schueler` and add your son's standard `User` account to it.
3. Enable **only** these permissions on `Schueler`:
   - **Workspace & Sharing:** ALL `OFF`
   - **Chat:**
     - `ON`: Allow File Upload, Allow Speech to Text, Allow Text to Speech, Allow Call, Allow Chat Delete, Allow Chat Edit, Allow Continue Response, Allow Regenerate Response, Allow Temporary Chat
     - `OFF`: Allow Chat Controls, Allow Chat System Prompt, Allow Chat Params, Allow Chat Valves, Enforce Temporary Chat
   - **Features & Settings:**
     - `ON`: Folders, Web Search, Memories, Notes
     - `OFF`: Interface Settings Access, API Keys, Code Interpreter, Channels, Automations, Sub-agents
4. **Hide raw base models (`Admin Panel -> Settings -> Models`):** Set visibility to **Hidden** on raw `gemini-4-*` and `gemini-3.5-*` models so the student dropdown only lists the three guarded Workspace Assistants.

---

## 5. Create Assistants, Slash Commands & Subject Folders

1. **Create the 3 Workspace Models (`Workspace -> Models -> + Create Model`):**
   - `prompts/assistants/mint-wbs-coach.md`
   - `prompts/assistants/coach-francais.md`
   - `prompts/assistants/pruefungs-trainer.md`
   - Grant **Read-only** access on all three to `Schueler`.
2. **Create the 7 Slash Commands (`Workspace -> Prompts -> Create`):**
   - Copy each command from `prompts/slash-commands/commands.md` and grant **Read-only** access to `Schueler`.
3. **Create 7 Flat Top-Level Subject Folders (logged into the student account):**
   - `Mathe`, `Physik`, `Chemie`, `NwT`, `WBS`, `Französisch`, `GFS`
   - Keep them **flat** (not nested — parent folder Knowledge does not cascade to subfolders).
   - Set a 1-line **Folder System Prompt** per folder tracking the active classroom unit/chapter, and attach the active unit's "Golden Pages" Markdown Note to each folder's Knowledge field.
   - Set **Settings -> Audio -> Speech Playback Speed** (`0.85x–0.90x` for French practice, `1.0x` for German).

# Grade 8 Study Platform — Self-Hosted Open WebUI + Google Gemini (Docker)

Docker Compose deployment of a self-hosted **Open WebUI + Google Gemini** Socratic coaching and active self-testing environment tailored for **Grade 8 (G8 · Bildungsplan 2016 V1/V2)** at Lessing-Gymnasium Karlsruhe, running inside an **Ubuntu 24.04 LTS VM** behind **Caddy + Let's Encrypt (Cloudflare DNS-01)** on your own domain (`WEBUI_DOMAIN`, e.g. `https://study.example.com`).

## Stack Architecture

All internal services communicate exclusively over a private Docker bridge network (`study-net`). Only Caddy binds host ports (`80`/`443`).

| Service | Container | Internal Endpoint | Role |
|---|---|---|---|
| **caddy** | `study-caddy` | `:443` -> `open-webui:8080` | Custom `xcaddy` build with `caddy-dns/cloudflare` for trusted Let's Encrypt TLS on `$WEBUI_DOMAIN` (zero open router ports, zero Root CA installs on devices) |
| **open-webui** | `study-open-webui` | `http://open-webui:8080` | Open WebUI + pre-installed `google-genai>=1.68.0,<3`, Native Function Calling, Hybrid RAG, `ENABLE_KB_EXEC=true`, hardened null-origin Artifact sandbox, privacy lockdown |
| **openai-edge-tts** | `study-edge-tts` | `http://openai-edge-tts:5050/v1` | Bilingual neural TTS (`de-DE-FlorianMultilingualNeural`, `fr-FR-VivienneMultilingualNeural`, `de-DE-SeraphinaMultilingualNeural`) |
| **gemini-stt-proxy** | `study-gemini-stt` | `http://gemini-stt-proxy:5051` | Lightweight FastAPI sidecar using `google-genai` for **both** bilingual DE/FR Speech-to-Text (`/v1/audio/transcriptions`) and automatic PDF/image-to-Markdown extraction (`PUT /process`) |

---

## Prerequisites on the Ubuntu 24.04 LTS VM

Recommended VM sizing: **2–4 vCPUs, 4–8 GB RAM, 30 GB disk** (with LUKS full-disk encryption enabled).

### 1. Install Docker Engine & Docker Compose Plugin

```bash
sudo apt update && sudo apt install -y ca-certificates curl gnupg git ufw openssl nano
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update && sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
newgrp docker
```

### 2. Configure DNS & Cloudflare API Token

1. **Private LAN DNS:** Point your subdomain (e.g., `study.example.com`, set as `WEBUI_DOMAIN` in `.env`) to your VM's private LAN IP (e.g., `192.168.x.x`) in your router DNS / Pi-hole / AdGuard Home — or as an unproxied ("DNS only" grey cloud) `A` record in Cloudflare pointing to your VM's LAN IP. **Do not port-forward 80/443 on your router.**
2. **Cloudflare API Token:** In Cloudflare Dashboard -> **My Profile -> API Tokens -> Create Token** using the **Edit zone DNS** template scoped strictly to your domain zone (`Zone -> Zone -> Read`, `Zone -> DNS -> Edit`).

### 3. Configure UFW Firewall (LAN HTTPS + SSH only)

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw enable
```

---

## Quick Start

```bash
# 1. Clone this repository onto your Ubuntu 24.04 VM
git clone https://github.com/edipal/gymnasium-learning.git ~/gymnasium-learning
cd ~/gymnasium-learning

# 2. Generate .env with fresh random internal secrets
chmod +x scripts/init-env.sh scripts/backup.sh
./scripts/init-env.sh

# 3. Edit .env and set WEBUI_DOMAIN, CLOUDFLARE_API_TOKEN, and GEMINI_API_KEY
nano .env

# 4. Build custom images and start the stack
docker compose up -d --build

# 5. Watch Caddy TLS issuance and Open WebUI first-boot initialization
docker compose logs -f caddy open-webui

# 6. Auto-bootstrap Open WebUI (creates initial Administrator account using .env,
#    registers Gemini pipe & Search filter, locks down RBAC, creates all 3 Assistants,
#    7 Slash Commands & Skill)
python3 scripts/bootstrap-openwebui.py
```

Sign in at `https://<WEBUI_DOMAIN>` (default login `admin@<WEBUI_DOMAIN>` + `ADMIN_INITIAL_PASSWORD` from `.env`), **change your Admin password immediately under Settings -> Account**, and review the 30-second verification items in [docs/ADMIN_SETUP_CHECKLIST.md](docs/ADMIN_SETUP_CHECKLIST.md).

---

## Repository Contents

- `compose.yml` — Full 4-service Docker Compose definition
- `Caddyfile` — Reverse proxy for `$WEBUI_DOMAIN` with Cloudflare DNS-01 (`propagation_delay 30s`, `propagation_timeout -1`) + camera/microphone `Permissions-Policy`
- `docker/caddy/Dockerfile` — Multi-stage `xcaddy` build with `github.com/caddy-dns/cloudflare`
- `docker/open-webui/Dockerfile` — Extends `ghcr.io/open-webui/open-webui` with `google-genai>=1.68.0,<3`
- `services/gemini-stt-proxy/` — Dual-purpose Gemini sidecar (OpenAI-compatible STT + Open WebUI External Document Loader for automatic PDF -> Markdown)
- `prompts/assistants/` — Production prompts for `mint-wbs-coach`, `coach-francais`, `pruefungs-trainer`, and Voice Mode
- `prompts/slash-commands/commands.md` — All 7 one-click Open WebUI slash commands
- `prompts/skills/French_Artifact_UI_Kit.md` — Reusable QWERTZ accent toolbar & French `speechSynthesis` skill
- `scripts/bootstrap-openwebui.py` — One-shot idempotent API bootstrapper (Admin signup, Gemini pipe + Valves, Search filter, RBAC `Schueler`, KBs, Skill, 3 Assistants, 7 Slash Commands)
- `docs/ADMIN_SETUP_CHECKLIST.md` — Post-deploy verification & manual reference checklist
- `docs/ROLLOUT_AND_WORKFLOWS.md` — Verified 13-book inventory, Golden Pages workflow, daily routines & 4-week rollout

---

## Day-2 Operations

### Safe Backup (SQLite WAL-safe)

```bash
./scripts/backup.sh
```

Briefly stops `open-webui` to flush `webui.db-wal`, archives `data/open-webui`, `data/caddy/data`, `Caddyfile`, `compose.yml`, and `.env` into `backups/`, and automatically restarts `open-webui`.

### Upgrades & Rollbacks

```bash
# 1. Back up first
./scripts/backup.sh

# 2. (Recommended) Pin OPEN_WEBUI_TAG in .env (e.g. v0.6.x), then pull & rebuild:
docker compose pull
docker compose up -d --build
```

To roll back a bad Open WebUI release, set `OPEN_WEBUI_TAG` in `.env` back to the previous tag and run `docker compose up -d --build`.

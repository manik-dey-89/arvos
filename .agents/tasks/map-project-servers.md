# Project Map: Servers, Services, and Run Commands

Repo root: `e:\My Programming File\MS Visual Studio Code\ARVOS_AI_Assistant_MARK_I`

## Summary

The project is a three-tier local AI assistant ("AARIEES"):

1. **Ollama** (system service, not in-repo) — local LLM engine on port **11434**. **It is already installed, running, and has `phi3:mini` pulled** (verified via `GET http://localhost:11434/api/tags` during this investigation; models present: `llava:latest`, `phi3:mini`, `llama3:latest`).
2. **Flask backend** (`backend/main.py`) — REST + streaming API on port **5000**, driven by the repo-root `.venv` (Python 3.13.1, Flask 2.3.3 present).
3. **Next.js 14 frontend** (`frontend/`) — web UI on port **3000**, `npm run dev`.

Startup order: **Ollama → Backend → Frontend** (README.md states this; the backend serves no LLM itself, it proxies to Ollama at `http://localhost:11434/api/chat` — `backend/main.py` line 342).

No servers are currently running except Ollama (port 11434, PID 21568). Ports 3000 and 5000 are free.

## Server inventory

| # | Server | Type | Entry point | Port | Dependencies |
|---|--------|------|-------------|------|--------------|
| 1 | Ollama LLM engine | System service (Windows app at `C:\Users\ASUS\AppData\Local\Programs\Ollama\ollama.exe`) | `ollama serve` | 11434 | Model `phi3:mini` (already pulled) |
| 2 | AARIEES Flask backend | Python/Flask 2.3.3, single-file monolith | `backend/main.py` | 5000 (`host='0.0.0.0'`, `main.py` line 5405) | Root `.venv` + `backend/requirements.txt` + `backend/.env` |
| 3 | Frontend web UI | Next.js 14 (App Router), React 18, Tailwind | `frontend/` | 3000 | `frontend/node_modules` (already installed) + `frontend/.env.local` |

Non-server programs found (do NOT need to run for the web app):
- `backend/main_backup.py` — older Flask variant (debug=True, port 5000). Backup only.
- `backend/main_production.py` — alternate "production" Flask variant, same port 5000. Alternate entry point; running both it and `main.py` would conflict on port 5000.
- `backend/start_ollama.py` — helper that starts `ollama serve` and pulls `phi3:mini` via subprocess. Note: it contains a **syntax error** (`def check_phi3:mini_installed():` — colons in identifiers) and cannot run; harmless, it is not imported by `main.py`.
- `backend/test_ollama.py`, `backend/test_all_models.py` — ad-hoc test scripts.
- `ARVOS_AI_Assistant_MARK_I/` (nested duplicate folder) — an older **CLI** voice assistant (`main.py` there imports `pyttsx3`, `speech_recognition`, `langchain_ollama`; it uses `input()` loops, no `app.run`). It has its own `.venv`. It is not a server and not part of the web stack. `ollamachatbottesting.py` there is a langchain CLI chatbot.
- `chat_history.db` — SQLite file written by the backend (`main.py` line 3293, `CHAT_DB = "chat_history.db"`); no separate DB server.

No docker-compose, Makefile, start.bat, or run.sh exists anywhere in the repo (searched `*.bat`, `*.sh`, `docker-compose*`, `Makefile` — only hits inside `node_modules` and venv). There is no message broker. `socket.io-client` is a frontend dependency but the backend has no socketio server (grep of `backend/*.py` for `socketio` returns nothing) — it's unused for server communication; chat is HTTP/SSE.

## Exact run commands

### Terminal 1 — Ollama (already running; only needed if stopped)
```powershell
ollama serve
```
Model check: `ollama list` — `phi3:mini` present. Backend defaults to model `phi3:mini` (`frontend/src/lib/settings.ts` `llmModel: 'phi3:mini'`; `backend/main.py` `call_ollama_stream(messages, model='phi3:mini')`).

### Terminal 2 — Backend (port 5000)
From the project root:
```powershell
& "e:\My Programming File\MS Visual Studio Code\ARVOS_AI_Assistant_MARK_I\.venv\Scripts\python.exe" "e:\My Programming File\MS Visual Studio Code\ARVOS_AI_Assistant_MARK_I\backend\main.py"
```
(README's `.\.venv\Scripts\Activate.ps1` + `python .\backend\main.py` also works when activation isn't blocked. The direct-exe form avoids the PowerShell execution-policy issue the README warns about.)

Working directory matters: `main.py` resolves `assistant_memory.json`, `chat_log.txt`, `folder_permissions.json`, `chat_history.db` relative to the **cwd**. Those files currently sit in the **project root**, so start it with the project root as cwd (the command above run from root does that).

Health check:
```powershell
Invoke-RestMethod "http://localhost:5000/api/health"
```
Expected `{"status":"healthy", ...}` (route at `main.py` line 1899).

### Terminal 3 — Frontend (port 3000)
```powershell
cd "e:\My Programming File\MS Visual Studio Code\ARVOS_AI_Assistant_MARK_I\frontend"
npm.cmd run dev
```
Use `npm.cmd` in PowerShell if `npm` fails (README troubleshooting). Open http://localhost:3000. Production alternative: `npm.cmd run build && npm.cmd run start`.

## Dependencies and environment

**Backend** (`backend/requirements.txt`): Flask 2.3.3, Flask-CORS 4.0.0, requests 2.31.0, python-dotenv 1.0.0, google-api-python-client 2.108.0, google-auth, PyJWT, bcrypt, pytz, kerykeion, Pillow. Root `.venv` (Python 3.13.1) already has flask/flask_cors/langchain_ollama installed; if anything is missing: `& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt` (not needed now — do not run, read-only constraint).

**Backend env** (`backend/.env`): `YOUTUBE_API_KEY`, `SPOTIFY_CLIENT_ID/SECRET`, `SPOTIFY_REDIRECT_URI=http://127.0.0.1:5000/api/spotify/callback`, `OPENWEATHERMAP_API_KEY`, `NEWS_API_KEY`, `JWT_SECRET`, `GOOGLE_CLIENT_ID` (must match frontend's), `FRONTEND_URL=http://localhost:3000` (used for CORS). Already populated.

**Frontend env** (`frontend/.env.local`): `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (matches backend's Google Client ID), `NEXT_PUBLIC_API_URL=http://localhost:5000` (consumed in `frontend/src/lib/api.ts`: `API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000'`). Already populated.

**Node**: frontend `node_modules` is installed; `.next` build cache exists. Root `package.json` is only dev tooling (tailwind/postcss + accidental `init`/`npx` packages) — **not** a server, no `start` script.

## First-run install steps (for a clean machine; NOT needed on this one)

1. Install Node 18+ (README says tested with v22), Python 3.13, Ollama.
2. `python -m venv .venv` at root; `& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`.
3. `ollama pull phi3:mini`.
4. `cd frontend; npm install`.
5. Create `frontend/.env.local` (from `.env.example` + Google Client ID) and `backend/.env` (already present).

## Startup order and rationale

1. Ollama first — backend's chat endpoints 500/error out without it (`call_ollama_stream` yields "Could not reach Ollama").
2. Backend second — frontend pages call `http://localhost:5000/api/*` for health, chat, widgets; also Spotify OAuth redirects to port 5000.
3. Frontend last.

## Known issues / recommendations (not implemented, per read-only brief)

1. **`backend/start_ollama.py` has a syntax error** (`def check_phi3:mini_installed():` and `install_phi3:mini()`) — it can never run. Recommend deleting or fixing if it's meant to be used; the README's manual `ollama serve` makes it redundant.
2. **`backend/main.py` has TWO `app.run(...)` calls at the end** (lines ~5405 and ~5420, back-to-back `if __name__ == '__main__'` blocks printing the endpoint list twice). The second is dead code; harmless but should be removed.
3. **Duplicate nested project** `ARVOS_AI_Assistant_MARK_I\ARVOS_AI_Assistant_MARK_I\` (~2.5 GB with its own venv) is a legacy CLI version. Recommend archiving/removing from the repo to avoid confusion; it is not needed for the web stack.
4. **Root `package.json` contains junk devDependencies** (`init`, `npx` packages) — result of an accidental `npm install <wrong>`; a root `node_modules` of ~unneeded packages exists. Recommend pruning.
5. **Secrets committed**: `backend/.env` contains real API keys (YouTube, Spotify secret, NewsAPI, JWT_SECRET) and the frontend `.env.local` a Google Client ID. Recommend rotating those keys and moving to untracked env files. (Reported as data; not acted on.)
6. **Working-directory fragility**: backend writes `assistant_memory.json`, `chat_log.txt`, `chat_history.db` into cwd; run it from the project root or these files will be recreated elsewhere.
7. `main.py` references Spotify OAuth redirect at `http://127.0.0.1:5000/api/spotify/callback` — the Spotify app config must list this exact URI.
8. `.env.example` in frontend suggests `NEXT_PUBLIC_API_URL=http://localhost:8000` — wrong port (8000 vs actual 5000); the real `.env.local` correctly uses 5000. Recommend fixing the example.

## Verification of this mapping (evidence)

- README.md (root): architecture table, ports, order, all start commands — matches code.
- `backend/main.py` line 5405: `app.run(host='0.0.0.0', port=5000, debug=False)`; line 342: posts to `http://localhost:11434/api/chat`.
- `frontend/package.json` scripts: `dev/build/start/lint` on Next 14.
- `frontend/src/lib/api.ts`: `API_URL = NEXT_PUBLIC_API_URL || 'http://localhost:5000'`.
- Live check: Ollama responds on 11434 with `phi3:mini`; ports 3000/5000 free.
- `.venv` Python 3.13.1 with Flask 2.3.3 + flask_cors + langchain_ollama installed.

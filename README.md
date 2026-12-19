# ARVOS AI Assistant

Full-stack AI assistant: a **Next.js** web frontend, a **Flask** API backend, and a local **Ollama** LLM engine.

## Architecture / Ports

| Service  | Folder      | Port  | Purpose                                  |
| -------- | ----------- | ----- | ---------------------------------------- |
| Ollama   | (system)    | 11434 | Local LLM engine (`phi3:mini`)           |
| Backend  | `backend/`  | 5000  | Flask REST API + chat streaming          |
| Frontend | `frontend/` | 3000  | Next.js 14 web UI                        |

Start them **in this order**: Ollama → Backend → Frontend.

---

## Prerequisites

- **Node.js** 18+ (tested with v22) and npm
- **Python** 3.13 (virtual env at `.venv`)
- **Ollama** installed ([ollama.com](https://ollama.com))

---

## 1. Start Ollama (port 11434)

Ollama usually runs automatically as a background service after install. Verify it:

```powershell
ollama list
```

If it is not running, start it:

```powershell
ollama serve
```

Make sure the required model is available:

```powershell
ollama pull phi3:mini
```

---

## 2. Start the Backend (port 5000)

From the **project root**:

```powershell
.\.venv\Scripts\Activate.ps1
python .\backend\main.py
```

Or without activating the virtual environment:

```powershell
& ".\.venv\Scripts\python.exe" ".\backend\main.py"
```

> If PowerShell blocks `Activate.ps1`, use the second (direct) command instead — no need to change the execution policy.

Verify it is healthy:

```powershell
Invoke-RestMethod "http://localhost:5000/api/health"
```

Expected: `{"status":"healthy","model":"phi3:mini", ...}`

---

## 3. Start the Frontend (port 3000)

From the **project root**:

```powershell
cd frontend
npm install
npm run dev
```

> On Windows PowerShell, if `npm run dev` fails with a script-execution error, use `npm.cmd run dev` instead.

Open the app: **[](http://localhost:3000)**

---

## All commands (copy-paste, one block per terminal)

**Terminal 1 — Ollama**
```powershell
ollama serve
```http://localhost:3000

**Terminal 2 — Backend**
```powershell
& ".\.venv\Scripts\python.exe" ".\backend\main.py"
```

**Terminal 3 — Frontend**
```powershell
cd frontend; npm.cmd run dev
```

---

## Production build (frontend)

```powershell
cd frontend
npm.cmd run build
npm.cmd run start
```

---

## Troubleshooting

- **Voice not recognized** → Use **Chrome, Edge, or Safari** (Firefox does not support the Web Speech API). Allow microphone access when prompted, and open DevTools (F12) → Console to view diagnostics.
- **Frontend blank page / HTTP 500** → Check the frontend terminal for the compile error.
- **"Connection error" in chat** → Ensure the backend (port 5000) and Ollama (port 11434) are both running.
- **`npm` not running in PowerShell** → Use `npm.cmd` instead of `npm`.

---

## License

MIT

# AETHER — Mars Colony Command

AETHER is a local-first Mars colony command simulation. It combines a stylized, procedurally generated 3D colony UI with a Python FastAPI backend that runs colony simulation logic and AI agent decisions through a local Ollama model.

**Key principles:** no cloud API keys, no browser-to-Ollama calls, and no mock AI responses.

![AETHER demo](docs/media/aether-demo.gif)

## Overview

- **Frontend:** React 19, Vite, Tailwind CSS, React Three Fiber / Drei, Three.js, Lucide.
- **Backend:** FastAPI, Pydantic / pydantic-settings, requests, Uvicorn.
- **AI:** Local Ollama chat API using `qwen3.5:4b` by default.
- **Agents:** Five logical inhabitants with distinct roles, prompts, memory, and action policies, all sharing one local model and a serialized inference queue.

## Architecture

```text
Browser (React + R3F)
  └─ src/api/client.js
       └─ HTTP /api/*
            └─ FastAPI backend
                 ├─ Simulation engine (authoritative state + action validation)
                 ├─ Agent profiles/prompts/policies
                 └─ OllamaService (only Ollama integration)
                      └─ Local Ollama: http://localhost:11434 / qwen3.5:4b
```

The backend is the source of truth. AI agents may propose actions, but the simulation engine validates action type, target, intensity, preconditions, and per-agent permissions before applying changes.

## Repository Layout

```text
.
├── backend/                 # FastAPI app, simulation engine, agent logic, tests
│   ├── app/
│   ├── tests/
│   ├── .env.example
│   └── requirements.txt
├── frontend/                # React/Vite UI and 3D scene
│   ├── src/
│   ├── .env.example
│   └── package.json
├── .gitignore
├── README.md
└── run.ps1                  # Convenience launcher for local dev
```

## Prerequisites

- **Python** 3.10+ recommended
- **Node.js** 20+ recommended (Vite/frontend tooling)
- **Ollama** installed and running locally
- The configured Ollama model available locally (default: `qwen3.5:4b`)

Pull the default model if needed:

```bash
ollama pull qwen3.5:4b
```

## Quick Start

### 1. Start Ollama

Make sure Ollama is running and accessible at `http://localhost:11434` (or update backend config).

### 2. Backend

```powershell
cd backend
python -m pip install -r requirements.txt
Copy-Item .env.example .env -ErrorAction SilentlyContinue
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Backend endpoints:
- API root: `http://127.0.0.1:8000/`
- Health: `http://127.0.0.1:8000/api/health`

### 3. Frontend

```powershell
cd frontend
npm install
Copy-Item .env.example .env -ErrorAction SilentlyContinue
npm run dev
```

Open `http://localhost:5173`. The Vite dev server proxies `/api` requests to the FastAPI backend during development.

### 4. Convenience Launcher (Windows)

From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

`run.ps1` starts both backend and frontend processes. Review/edit it first if your local Node/Python paths differ.

## Configuration

### Backend (`backend/.env`)

Copy `backend/.env.example` to `backend/.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `AETHER_OLLAMA_URL` | `http://localhost:11434` | Local Ollama base URL |
| `AETHER_OLLAMA_MODEL` | `qwen3.5:4b` | Local Ollama model name |
| `AETHER_OLLAMA_REQUEST_TIMEOUT` | `180` | AI request timeout in seconds |
| `AETHER_OLLAMA_HEALTH_TIMEOUT` | `12` | Health probe timeout in seconds |
| `AETHER_OLLAMA_THINK` | `false` | Enables/disables model thinking mode where supported |
| `AETHER_CORS_ORIGINS` | localhost dev origins | Allowed browser origins for API requests |
| `AETHER_PERSISTENCE_ENABLED` | `true` | Persist colony state to local SQLite |
| `AETHER_DB_PATH` | `data/aether.db` | SQLite file, relative to `backend/` unless absolute |

### Frontend (`frontend/.env`)

Copy `frontend/.env.example` to `frontend/.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `VITE_API_URL` | empty | Optional API base URL. Leave empty to use the Vite `/api` proxy in development. |

Do not expose Ollama configuration to the browser.

## API

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Backend and Ollama/model health status |
| `GET` | `/api/state` | Full colony simulation snapshot |
| `POST` | `/api/simulation/advance` | Advance simulation time |
| `POST` | `/api/simulation/event` | Trigger a colony event |
| `POST` | `/api/simulation/reset` | Reset colony to the initial Sol 014 state and clear saved data |
| `GET` | `/api/persistence` | SQLite status (enabled, saved time, event/decision counts) |
| `POST` | `/api/agents/message` | Send a message to a specific agent by `agent_id` |
| `POST` | `/api/aria/message` | Compatibility alias for messaging Commander Aria |

When Ollama is unavailable or the configured model is missing, AI-dependent operations return a clear `503` error rather than a mock response.

## Persistence

Colony state is saved to a local SQLite file (`backend/data/aether.db` by default) so restarts pick up where you left off. The database is created automatically on first run and is ignored by Git.

- **Saved state:** resources, habitat/morale, clock, active event, agent memory/status, and the recent event log.
- **Append-only logs:** every colony event and every AI decision (message, reasoning, action, outcome, latency) is recorded for analysis.
- **No extra dependencies:** uses Python's built-in `sqlite3` with WAL mode.
- **Opt out:** set `AETHER_PERSISTENCE_ENABLED=false` to run entirely in memory.
- **Start over:** `POST /api/simulation/reset` clears the save and logs and returns a fresh colony.

The simulation engine remains the single source of truth; persistence only snapshots it at checkpoints.

## AI & Simulation Behavior

- **Single Ollama integration:** `OllamaService` is responsible for Ollama communication.
- **Structured decisions:** Agent responses are parsed/normalized into decisions before being applied.
- **Authoritative engine:** The simulation engine validates every model-proposed action.
- **Shared model, multiple personas:** Aria, Marcus, Elena, David, and Nova use role-specific prompts, memory, and permissions.
- **Serialized inference:** Requests share one model/queue to avoid concurrent local-model contention.
- **Background briefs:** Emergency/status briefs run in background work so UI/simulation clock responsiveness is preserved.
- **Recoverable power economy:** Solar recharge is always modelled, and `reroute_power → power` / `repair_module → power` work even at 0 energy, so a drained grid can always bootstrap itself instead of deadlocking.
- **Supply unloading:** `dispatch_rover → food` unloads a recovered supply pod (+food, +water, +energy).
- **Action availability:** Each agent receives an `available_actions` guide with per-target preconditions, so it picks an executable action rather than a blocked one.

## Development & Verification

### Backend tests

```powershell
cd backend
python -m pytest tests
```

### Ollama verification

```powershell
cd backend
python verify_ollama.py
```

### Live API check

With the backend running:

```powershell
cd backend
python check_api_live.py
```

### Frontend build

```powershell
cd frontend
npm run build
```

## 3D Scene Notes

- The colony scene is built from procedural geometry; no large external model downloads are required.
- Rendering is tuned for usability with instancing, capped device pixel ratio, no shadow maps, and lightweight particle effects.
- If WebGL is unavailable or rendering fails, the UI falls back to a telemetry-oriented view while command panels remain usable.

## Troubleshooting

- **Ollama unavailable / model missing:** Start Ollama and ensure `AETHER_OLLAMA_MODEL` is installed locally.
- **CORS issues:** Confirm the frontend origin is included in `AETHER_CORS_ORIGINS`.
- **Frontend cannot reach backend:** Use the Vite proxy (`VITE_API_URL` empty) or set `VITE_API_URL` to the backend URL.
- **Slow AI responses:** Local model latency depends on hardware/model load; request timeouts are configurable in backend `.env`.
- **Port conflicts:** Backend defaults to `8000`, frontend dev server to `5173`.

## License

No license file is currently included. Add a `LICENSE` file if you intend to distribute this project publicly.
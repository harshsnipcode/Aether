# AETHER — Mars Colony Command

AETHER is a local-first Mars colony command simulation. It combines a stylized, procedurally generated 3D colony UI with a Python FastAPI backend that runs colony simulation logic and AI agent decisions through a local LiteLLM gateway backed by Ollama.

**Key principles:** no cloud API keys, no browser-to-LLM calls, and no mock AI responses.

![AETHER demo](docs/media/aether-demo.gif)

## Overview

- **Frontend:** React 19, Vite, Tailwind CSS, React Three Fiber / Drei, Three.js, Lucide.
- **Backend:** FastAPI, Pydantic / pydantic-settings, requests, Uvicorn, LangGraph.
- **AI gateway:** LiteLLM proxy exposing the model alias `aether-qwen` through an OpenAI-compatible API.
- **Inference provider:** Local Ollama using `qwen2.5:3b` by default.
- **Agents:** Five logical inhabitants with distinct roles, prompts, memory, and action policies, coordinated by a LangGraph state machine that shares one local model and a serialized inference queue.

## Architecture

```text
Browser (React + R3F)
  └─ src/api/client.js
       └─ HTTP /api/*
            └─ FastAPI backend
                 ├─ LangGraph orchestration (Aria plans -> agent nodes -> validation -> commit)
                 │    ├─ Agent profiles/prompts/policies (one node per participant)
                 │    └─ OllamaService (LLM gateway client)
                 │         └─ LiteLLM proxy: http://litellm:4000 / aether-qwen
                 │              └─ Local Ollama: http://host.docker.internal:11434 / qwen2.5:3b
                 └─ Deterministic simulation engine (authoritative state + action validation)
                      └─ SQLite persistence (checkpoints, events, decisions)
```

The backend is the source of truth. Aria's graph plans and routes work, AI agents may propose actions, but the simulation engine independently validates action type, target, intensity, preconditions, and per-agent permissions before applying changes.

## Repository Layout

```text
.
├── backend/                 # FastAPI app, simulation engine, agent logic, tests
│   ├── app/
│   │   ├── orchestration/    # LangGraph state, routing, validation, commit nodes
│   │   └── simulation/       # Deterministic colony engine
│   ├── tests/
│   ├── .env.example
│   └── requirements.txt
├── frontend/                # React/Vite UI and 3D scene
│   ├── src/
│   ├── .env.example
│   └── package.json
├── infra/
│   └── litellm/
│       └── config.yaml      # LiteLLM model alias + gateway settings
├── docker-compose.yml       # frontend, backend, LiteLLM, persistent SQLite
├── .env.example             # LiteLLM master key template
├── .gitignore
├── README.md
└── run.ps1                  # Convenience launcher for local dev
```

## Prerequisites

- **Python** 3.10+ recommended
- **Node.js** 20+ recommended (Vite/frontend tooling)
- **Docker Desktop** with WSL 2 for the containerized stack
- **Ollama** installed and running locally on the Windows host
- The configured Ollama model available locally (default: `qwen2.5:3b`)

Pull the default model if needed:

```bash
ollama pull qwen2.5:3b
```

## Quick Start

### 1. Start Ollama

Make sure Ollama is running and accessible at `http://localhost:11434` (or update the gateway config).

### 2. LiteLLM gateway (local development)

The backend no longer calls Ollama directly. For non-Docker development, start the gateway on `http://localhost:4000` and set `AETHER_LLM_API_KEY` in `backend/.env` to the same value as `LITELLM_MASTER_KEY`:

```powershell
docker run --rm -p 4000:4000 --add-host host.docker.internal:host-gateway `
  -e LITELLM_MASTER_KEY=sk-local `
  -v "${PWD}\infra\litellm\config.yaml:/app/config.yaml:ro" `
  ghcr.io/berriai/litellm:main-stable `
  --config /app/config.yaml --host 0.0.0.0 --port 4000
```

Docker Compose starts this service automatically (without publishing the port) when you use the Compose workflow below.

### 3. Backend

```powershell
cd backend
python -m pip install -r requirements.txt
Copy-Item .env.example .env -ErrorAction SilentlyContinue
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Backend endpoints:
- API root: `http://127.0.0.1:8000/`
- Health: `http://127.0.0.1:8000/api/health`

### 4. Frontend

```powershell
cd frontend
npm install
Copy-Item .env.example .env -ErrorAction SilentlyContinue
npm run dev
```

Open `http://localhost:5173`. The Vite dev server proxies `/api` requests to the FastAPI backend during development.

### 5. Convenience Launcher (Windows)

From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

`run.ps1` starts both backend and frontend processes. Review/edit it first if your local Node/Python paths differ.

### 6. Docker Compose

With Docker Desktop running, Ollama available on the Windows host, and the model installed:

```powershell
Copy-Item .env.example .env -ErrorAction SilentlyContinue
docker compose up -d --build
```

Open `http://localhost:5173`. The Compose stack runs three containers:

- `frontend` — nginx serving the React build and proxying `/api` to the backend.
- `backend` — FastAPI simulation and agent logic.
- `litellm` — OpenAI-compatible LLM gateway, reachable only inside Docker.

The backend calls LiteLLM at `http://litellm:4000` using the `aether-qwen` alias. LiteLLM calls Ollama at `http://host.docker.internal:11434`. SQLite data lives in the `aether-data` Docker volume mounted at `/app/data`.

Useful commands:

```powershell
docker compose ps
docker compose logs -f litellm
docker compose logs -f backend
docker compose down          # stop containers, keep the SQLite volume
docker compose down -v       # stop containers and delete the SQLite volume
```

The gateway requires `LITELLM_MASTER_KEY` from the repository-root `.env`. The Compose setup uses a fresh named volume by default; an existing local `backend/data/aether.db` is not copied into it automatically. The model alias and provider model are defined in `infra/litellm/config.yaml`. The gateway image uses `main-stable`; its first start can take a few minutes on cold or slow container filesystems, so the health check allows a long warm-up.

## Configuration

### Backend (`backend/.env`)

Copy `backend/.env.example` to `backend/.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `AETHER_LLM_GATEWAY_URL` | `http://localhost:4000` | LiteLLM gateway base URL |
| `AETHER_LLM_MODEL` | `aether-qwen` | Gateway model alias |
| `AETHER_LLM_API_KEY` | empty | Gateway bearer key; Compose passes `LITELLM_MASTER_KEY` |
| `AETHER_LLM_REQUEST_TIMEOUT` | `180` | AI request timeout in seconds |
| `AETHER_LLM_HEALTH_TIMEOUT` | `12` | Gateway health probe timeout in seconds |
| `AETHER_LLM_THINK` | `false` | Reserved for models that support thinking mode |
| `AETHER_CORS_ORIGINS` | localhost dev origins | Allowed browser origins for API requests |
| `AETHER_PERSISTENCE_ENABLED` | `true` | Persist colony state to local SQLite |
| `AETHER_DB_PATH` | `data/aether.db` | SQLite file, relative to `backend/` unless absolute |
| `AETHER_ORCHESTRATION_ENABLED` | `true` | Route engine agent calls through LangGraph |
| `AETHER_ORCHESTRATION_MAX_ATTEMPTS` | `2` | Total inference attempts per agent (2 = one validation retry) |
| `AETHER_ORCHESTRATION_MAX_PARALLEL` | `3` | Maximum agents Aria may select in one coordination cycle |

The repository-root `.env` contains `LITELLM_MASTER_KEY`. Keep it private; it is shared by LiteLLM and the backend over the internal Docker network.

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
| `GET` | `/api/orchestration` | LangGraph topology, retry limits, and last run summary |
| `POST` | `/api/agents/message` | Send a message to a specific agent by `agent_id` (runs through the graph) |
| `POST` | `/api/aria/message` | Compatibility alias for messaging Commander Aria |
| `POST` | `/api/simulation/orchestrate` | Additive Aria-coordinated, parallel multi-agent cycle |

When LiteLLM, Ollama, or the configured model alias is unavailable, AI-dependent operations return a clear `503` error rather than a mock response.

## Agent Orchestration (LangGraph)

Aria is the central coordinator. Every engine path that asks an agent — operator messages, event responses, and background briefs — is executed by the compiled LangGraph state machine in `backend/app/orchestration/`.

### Orchestration flow

```text
START
  └─ assess (Aria)
       ├─ inspects the colony snapshot
       ├─ identifies problems and accountable owners
       ├─ chooses participants and writes per-agent directives
       └─ conditional fan-out (Send)
            ├─ agent node(s)  [parallel inference, no state writes]
            │    └─ one LLM call through OllamaService -> LiteLLM -> Ollama
            └─ validate (single merge point)
                 ├─ valid ────────────────► commit
                 ├─ invalid + retry left ─► agent (bounded retry)
                 └─ invalid + exhausted ──► commit (reject + sanitize)
                                                └─ END
```

- **Direct messages / event briefs:** Aria routes to the addressed agent or facility owner, preserving the existing `ChatResponse` contract.
- **Coordination cycle:** `POST /api/simulation/orchestrate` lets Aria select up to `AETHER_ORCHESTRATION_MAX_PARALLEL` owners of the highest-risk problems. Their inference runs in parallel graph branches.
- **Single writer:** Agent nodes may run in parallel because they only gather context and call the model. The commit node applies validated decisions in the canonical order `aria, marcus, elena, david, nova`, so colony state changes are serialized and deterministic.

### Graph state

`OrchestrationState` is a typed `TypedDict` (`backend/app/orchestration/state.py`):

| Field | Purpose |
| --- | --- |
| `mode`, `requested_agent`, `focus`, `operator_message` | Request routing inputs |
| `colony`, `problems`, `participants`, `directives`, `plan_reason` | Aria's plan and evidence |
| `candidates` | Append-only raw proposals; parallel agent nodes merge here |
| `attempts`, `finalized`, `retry_queue` | Validation bookkeeping and bounded retries |
| `committed` | Agents whose validated decisions reached the engine |

There is no persistent checkpoint database. The graph state lives only for one invocation, which keeps SQLite as the only durable store.

### Validation and retries

`validate_decision()` gates every proposal before the engine sees it:

1. Pydantic schema and non-empty message.
2. Action type must be on the agent's own allowlist.
3. Target must be in the engine's `VALID_ACTION_TARGETS` for that action.
4. Intensity must be within `1..100`.

Invalid proposals are retried up to `AETHER_ORCHESTRATION_MAX_ATTEMPTS` (default 2, hard-capped at 4) with concise feedback appended to the directive. When retries are exhausted:

- the unsafe action is replaced with `action.type = "none"`;
- the rejection is logged as a `Decision rejected` system event;
- the engine **never** applies the invalid action.

LLM transport/model failures surface as the existing `OllamaError` types (HTTP `503` at the API) and are not retried in a loop. The deterministic engine still re-checks permissions, targets and resource preconditions as a second safety layer.

### Endpoint example

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/simulation/orchestrate `
  -ContentType 'application/json' `
  -Body '{"message":"Stabilize the colony.","max_participants":3}'
```

The response adds `orchestration` (participants, problems, per-agent decisions, attempts, commit notes, duration) alongside the existing `snapshot`. `GET /api/orchestration` exposes the topology and the last run for diagnostics.

## Persistence

Colony state is saved to a local SQLite file (`backend/data/aether.db` by default) so restarts pick up where you left off. The database is created automatically on first run and is ignored by Git.

- **Saved state:** resources, habitat/morale, clock, active event, agent memory/status, and the recent event log.
- **Append-only logs:** every colony event and every AI decision (message, reasoning, action, outcome, latency) is recorded for analysis.
- **No extra dependencies:** uses Python's built-in `sqlite3` with WAL mode.
- **Opt out:** set `AETHER_PERSISTENCE_ENABLED=false` to run entirely in memory.
- **Start over:** `POST /api/simulation/reset` clears the save and logs and returns a fresh colony.

The simulation engine remains the single source of truth; persistence only snapshots it at checkpoints.

## AI & Simulation Behavior

- **Single gateway integration:** `OllamaService` is the only application module that talks to the LLM, and it calls LiteLLM rather than Ollama directly.
- **LangGraph coordination:** Aria plans and routes; parallel agent nodes only propose; one validation stage and one commit stage protect colony state.
- **Model abstraction:** FastAPI requests the `aether-qwen` alias; LiteLLM maps that alias to `ollama_chat/qwen2.5:3b`.
- **Structured decisions:** Agent responses are parsed/normalized into decisions, validated by the graph, then re-validated by the engine before being applied.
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

The suite covers the deterministic engine (16 regression tests), the LangGraph graph topology/state, Aria routing, parallel cycles, validation and bounded retries, LiteLLM failures, SQLite persistence, and API compatibility — 32 tests total.

### Gateway verification

```powershell
cd backend
python verify_ollama.py
```

The helper name is retained for compatibility, but it now exercises the LiteLLM gateway path.

### Live API check

With the backend running:

```powershell
cd backend
python check_api_live.py
```

To exercise the orchestration endpoint directly:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/simulation/orchestrate `
  -ContentType 'application/json' -Body '{"max_participants":3}'
```

### Rebuilding after dependency changes

LangGraph is installed by the backend image build. After changing `backend/requirements.txt` or orchestration code:

```powershell
docker compose build backend
docker compose up -d backend
```

Existing named volumes are preserved; do not use `docker compose down -v` unless you intend to delete SQLite history.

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

- **LiteLLM unavailable / model missing:** Check `docker compose logs litellm`, then start Ollama and ensure `qwen2.5:3b` is installed locally.
- **Gateway auth errors:** Ensure the repository-root `.env` contains `LITELLM_MASTER_KEY` and that the backend receives the same key.
- **CORS issues:** Confirm the frontend origin is included in `AETHER_CORS_ORIGINS`.
- **Frontend cannot reach backend:** Use the Vite proxy (`VITE_API_URL` empty) or set `VITE_API_URL` to the backend URL.
- **Slow AI responses:** Local model latency depends on hardware/model load; request timeouts are configurable in backend `.env`.
- **Port conflicts:** Backend defaults to `8000`, frontend dev server to `5173`; LiteLLM stays internal on port `4000`.

## License

No license file is currently included. Add a `LICENSE` file if you intend to distribute this project publicly.
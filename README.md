# AgentOS (Sprint 9) — Local, Dockerized Multi‑Agent Orchestration (Ollama)

This repo is a **working foundation** for your Phase 2 / portfolio-grade multi-agent web app:

- Web chat UI (React/Vite)
- FastAPI Control Plane (WS + REST)
- Dynamic project creation
- Dynamic agent spawning as **Docker worker containers**
- Redis Streams for task routing + agent-to-agent collaboration
- Persistent storage (SQLite by default; Postgres supported)
- RAG-ready vector store (Qdrant) with project/agent namespaces
- Local LLM via Ollama (chat + embeddings)

> Security note: backend can mount Docker socket to manage worker containers. That's powerful but privileged.
> Keep it for local dev; for cloud deploy, use a safer container runtime pattern.

---

## Quick Start (Local)

### 1) Prereqs
- Docker Desktop / Docker Engine
- (Recommended) `make`

### 2) Run infra (Ollama/Qdrant/Redis/Postgres)
```bash
docker compose up -d ollama qdrant redis postgres
```

### 3) Pull models into Ollama
```bash
./scripts/ollama_pull.sh
```

### 4) Start backend + frontend

> Default DB in docker-compose is **SQLite** to avoid Postgres startup timing issues.
> To use Postgres, change `DATABASE_URL` in `docker-compose.yml` and restart.
Option A) Docker (recommended for consistent env):
```bash
docker compose up -d backend frontend
```

Option B) Run backend locally (easiest Docker socket access):
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=sqlite:///./data/app.db
uvicorn app.main:app --reload --port 8000
```
Then:
```bash
cd frontend
npm install
npm run dev
```

### 5) Open
- Frontend: http://localhost:5173
- Backend:  http://localhost:8000/docs

---

## How it works (high level)

- **Control Plane (FastAPI)**:
  - Creates Projects
  - Spawns role-based Agent workers via Docker
  - Routes tasks through Redis Streams
  - Streams messages to the UI via WebSocket

- **Agent Worker**:
  - Runs in its own container
  - Reads assigned tasks from Redis Stream (per agent)
  - Uses Ollama for LLM responses
  - Writes results back to Redis Stream + persists message logs

- **Memory/RAG**:
  - Message history is persisted (DB).
  - Summaries can be stored (DB).
  - Embeddings can be stored in Qdrant (project/agent namespace).
  - On restart, worker is stateless; backend can rehydrate context from DB/Qdrant.

---

## Environment variables

Backend:
- `DATABASE_URL` (default: `sqlite:///./data/app.db`)
- `REDIS_URL` (default: `redis://redis:6379/0`)
- `OLLAMA_BASE_URL` (default: `http://ollama:11434`)
- `QDRANT_URL` (default: `http://qdrant:6333`)
- `AGENT_WORKER_IMAGE` (default: `agentos-agent-worker:dev`)
- `DOCKER_SOCKET` (default: `/var/run/docker.sock`)

---

## Next (Sprint 10 suggestions)
- Task lifecycle (RUNNING/BLOCKED/FAILED/COMPLETED) + retries/cancel
- Approval gates for high-risk tools (shell/docker/file writes)
- Richer agent collaboration (explicit "handoff" + "spec" artifacts)
- Observability timeline + replay UI


## UI flow
- Create Project
- Click **Plan & Spawn Agents** (dynamic prompts per project)
- Click **Auto Tasks** (orchestrator decomposes goal and dispatches to workers)

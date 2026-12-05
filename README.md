# Nexa AI — Personal AI Assistant

Nexa AI is a local-first personal assistant with a Jarvis-grade orchestration core: React 19 + TypeScript + Vite frontend, Python Flask backend, Ollama local models, and PostgreSQL persistence via SQLAlchemy 2.x.

---

## Table of Contents
- [Project Overview](#project-overview)
- [Current Features](#current-features)
- [System Architecture](#system-architecture)
- [API Endpoints](#api-endpoints)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [Environment Configuration](#environment-configuration)
- [Roadmap Status](#roadmap-status)
- [Documentation Index](#documentation-index)

---

## Project Overview

Nexa keeps conversations, profiles, preferences, model choices, and tool runs in PostgreSQL, and answers through locally running Ollama models. A Jarvis-style persona sets the tone; an agentic tool loop lets the model call native tools (date/time, weather, web/news search) on its own and returns a grounded final answer. All data routes are JWT-authenticated and strictly scoped to one user.

The tool registry (`server/tools/registry.py`) is the extension seam: future MCP-discovered capabilities register through `register_tool()` and become available to the model without changing the chat route.

---

## Current Features

- Authentication: email/password registration, bcrypt hashes, JWT bearer tokens, `/auth/me`.
- Strict user isolation: every conversation, message, profile, and preference query is scoped to the authenticated user; the old default-user fallback is gone.
- Agentic tool calling: Ollama native function calling with multiple tools per turn, structured arguments, invocation logging in `tool_invocations`, and graceful fallback to keyword routing/plain chat when a model cannot call tools.
- Jarvis persona: calm, concise, proactive, user-aware system prompt (`server/persona.py`).
- Local multi-model: `ollama.list()` discovery, `ai_models` catalog sync, `GET /models`, per-conversation model selection from the UI header.
- Device location: browser geolocation is reverse-geocoded with OpenStreetMap Nominatim on sign-in, saved to the user's profile and preferences, shown in the header, and re-detectable in Settings. The detected city feeds the persona and weather tool; weather requests that omit a city automatically use the saved one, in both the agentic and keyword paths.
- Voice wake word (KWS): hands-free is on by default. Wake detection can run in a small native listener (`server/services/native_wake.py`) instead of the browser, so the browser mic stays closed until the phrase is spotted; it then opens for the command and re-arms 2 seconds after the spoken reply. A Siri-style gradient orb appears during the session, and voice turns stay out of the written transcript. Requires an optional wake engine/model; the mic button is push-to-talk until one is configured.
- Conversation threading: create/list/open/rename/archive/delete, with persisted ordered messages and automatic titles from the first message.
- Profile/preferences modals, dark/light theme, and 401-driven re-authentication in the client.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Frontend["Frontend (React 19 + Vite)"]
        UI["Chat / Sidebar / Auth / Model picker"]
        API["Typed API client + bearer token"]
    end
    subgraph Backend["Backend (Flask + SQLAlchemy)"]
        Routes["JWT-gated REST routes"]
        Agent["Agent loop (persona + tools)"]
        Registry["Tool registry (MCP-ready)"]
        Models["Model registry (ollama.list)"]
    end
    subgraph External["Local & external"]
        Ollama[("Ollama models")]
        Weather["OpenWeatherMap"]
        DDG["DuckDuckGo News"]
    end
    DB[("PostgreSQL")]
    UI --> API --> Routes
    Routes --> Agent --> Ollama
    Agent --> Registry --> Weather & DDG
    Routes --> Models --> Ollama
    Routes --> DB
    Agent -.->|invocation log| DB
```

Request lifecycle for `POST /chat`: validate → authenticate → resolve model → persist user turn → load last 20 messages → agent loop (tools as needed) → persist assistant turn + tool invocation rows → return reply, model, and tool metadata.

---

## API Endpoints

Public:
- `GET /health` — service and database health.
- `POST /auth/register` — `{name,email,password,city?}` → `{token,user}`.
- `POST /auth/login` — `{email,password}` → `{token,user}`.

Authenticated (`Authorization: Bearer <token>`):
- `GET /auth/me`, `GET /models`, `GET /location`, `POST /location` (`{latitude, longitude}` → reverse-geocoded city, saves profile + preferences).
- `POST /chat` — `{message, conversation_id?, model?}` → `{reply, conversation_id, model, source, tool_calls, ...}`.
- `GET/POST /conversations`, `GET/PATCH/DELETE /conversations/<id>`, `POST /conversations/<id>/archive`.
- `GET/PUT /profile`, `GET/PUT /preferences`.

---

## Tech Stack

| Domain | Technologies |
|---|---|
| Frontend | React 19, TypeScript (strict), Vite 8, MUI icons, CSS variables |
| Backend | Python 3.10+, Flask 3, Flask-CORS, SQLAlchemy 2, psycopg 3 |
| AI | Ollama SDK, local models (default `qwen2.5:7b`), native function calling |
| Tools | OpenWeatherMap, DuckDuckGo News (ddgs), Python datetime |
| Auth | bcrypt, PyJWT (HS256) |
| Tests | `unittest` (backend), `tsc` (frontend) |

---

## Getting Started

1. Prerequisites: Node.js 18+, Python 3.10+, PostgreSQL 13+, Ollama with at least one model (`ollama run qwen2.5:7b`).
2. Create `.env` from `.env.example`; set `DATABASE_URL` (or DB_* vars), `WEATHER_API_KEY`, and a strong `JWT_SECRET`.
3. Apply the database schema and the identity migration:
   ```bash
   psql "$DATABASE_URL" -f dbms/03_schema.sql
   psql "$DATABASE_URL" -f dbms/04_auth_identity_migration.sql
   ```
4. Backend: `pip install -r requirements.txt && python server.py` (port 8000).
5. Frontend: `cd client && npm install && npm run dev` (port 5173).
6. Register an account in the UI, then start chatting. Pick a model from the header dropdown.

Verification commands used in this repository:
```bash
PYTHONPATH=server ./.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
cd client && npx tsc -b --pretty false
```

---

## Environment Configuration

```ini
OLLAMA_MODEL=qwen2.5:7b
PORT=8000
JWT_SECRET=replace-with-a-long-random-secret
WEATHER_API_KEY=your_openweathermap_api_key
DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/nexa_ai
```

---

## Roadmap Status

Implemented from FUTURE_ROADMAP.md:
- Pillar 1: registration/login/bcrypt/JWT (`dbms/04_auth_identity_migration.sql` supplies the missing columns).
- Pillar 2: user-scoped repositories and authenticated routes.
- Pillar 3: model discovery, catalog, and UI selector.
- Pillar 4: agentic tool loop with schema registry and invocation logging.

Next: MCP integration (register MCP tools into the same tool registry, then add voice, RAG, proactive automation, and device integrations). See [docs/JARVIS_CORE_IMPLEMENTATION.md](docs/JARVIS_CORE_IMPLEMENTATION.md).

---

## Documentation Index

- [CURRENT_SYSTEM_STATE.md](CURRENT_SYSTEM_STATE.md) — architecture and request lifecycle.
- [FUTURE_ROADMAP.md](FUTURE_ROADMAP.md) — original 4-pillar plan and long-term phases.
- [TECHNICAL_STACK_AUDIT.md](TECHNICAL_STACK_AUDIT.md) — stack audit.
- [NEXA_TECHNICAL_AUDIT.md](NEXA_TECHNICAL_AUDIT.md) — full repository audit.
- [docs/JARVIS_CORE_IMPLEMENTATION.md](docs/JARVIS_CORE_IMPLEMENTATION.md) — what the Jarvis core changed and where MCP plugs in.
- [docs/NEXA_IMPLEMENTATION_LOG.md](docs/NEXA_IMPLEMENTATION_LOG.md) — earlier persistence implementation log.

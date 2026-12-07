# Nexa AI: Technical Stack Audit

> **Post-audit update (2026-12):** This audit is preserved as a snapshot. Several findings have since been addressed: JWT authentication and user-scoped repositories, PostgreSQL runtime integration, native Ollama tool calling, multi-model discovery, and the local Silero VAD + faster-whisper "Hey Nexa" engine. See the Voice Engine Addendum (§9) and [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md); current state is in [`CURRENT_SYSTEM_STATE.md`](CURRENT_SYSTEM_STATE.md).

This document presents a comprehensive, objective technical audit of the entire Nexa AI application stack. It evaluates architectural health, libraries, performance characteristics, security vulnerabilities, and code quality across all layers.

---

## 1. Stack Health Scorecard

| Layer | Primary Technologies | Maturity | Health Rating |
|---|---|---|---|
| **Frontend UI** | React 19, TypeScript, Vite 8 | Modern SPA | 🟢 Excellent (Clean, Strict Types) |
| **API & Routing** | Flask 3.0, Flask-CORS | Production Microframework | 🟡 Good (Needs Auth & Rate Limiting) |
| **Data & Persistence** | PostgreSQL 13+, SQLAlchemy 2.0, psycopg 3 | Enterprise Relational | 🟢 Excellent (Repository Pattern, Pool) |
| **AI Orchestration** | Ollama Python SDK, Local Models | Prototype / Evolving | 🟠 Moderate (Keyword Routing $\rightarrow$ Native Tool Calling) |
| **Voice & Wake** | Silero VAD (`openwakeword`), faster-whisper, Web Speech API | Local STT + browser fallback | 🟡 Good (optional deps, CPU-only, bounded worker) |
| **Tools & Integration** | OpenWeatherMap, DDGS, Python datetime | Ad-hoc Python Modules | 🟡 Good (Needs Schema Standard) |
| **Security & Identity** | Local fallback user | Unhardened | 🔴 Critical Priority (Auth Needs Implementation) |
| **Testing & CI** | `unittest`, `pytest` | Basic Unit Tests | 🟡 Moderate (Contract Tests Pass, Needs Coverage) |

---

## 2. Frontend Layer Audit (`client/`)

### 2.1 Dependencies & Versions
- **Core Framework**: `react@^19.2.4`, `react-dom@^19.2.4`
- **Language & Compiler**: `typescript@~5.9.3` with strict mode enabled (`noImplicitAny`, `strictNullChecks`).
- **Build Tool**: `vite@^8.0.1` (`@vitejs/plugin-react`).
- **Icons & Styling**: `@mui/material@^7.3.8`, `@mui/icons-material@^7.3.8`, `@emotion/react@^11.14.0`, `@emotion/styled@^11.14.0`.

### 2.2 Architectural Strengths
- **Type Safety**: Strict TypeScript configuration across the entire component hierarchy and API responses ([client/src/types/api.ts](file:///Users/poorvanshtonk/Nexa%20AI/client/src/types/api.ts)).
- **Component Decomposition**: Clean separation between application state ([App.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/App.tsx)), presentation ([ChatWindow.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/ChatWindow.tsx), [ChatMessage.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/ChatMessage.tsx)), navigation ([Sidebar.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/Sidebar.tsx)), and modals ([ProfileModal.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/ProfileModal.tsx), [SettingsModal.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/SettingsModal.tsx)).
- **Encapsulated API Communication**: All network requests pass through [api.ts](file:///Users/poorvanshtonk/Nexa%20AI/client/src/api.ts), providing uniform error unwrapping and typed DTO returns.
- **Theme Support**: Persistent dark/light theming leveraging native CSS variables in [ModernUI.css](file:///Users/poorvanshtonk/Nexa%20AI/client/src/ModernUI.css).

### 2.3 Weaknesses & Improvement Areas
- **Lack of Auth State**: The client currently assumes a single implicit session; it needs an authentication provider or state context once JWT auth is added.
- **No Request Cancellation**: Fetch requests lack `AbortController` cancellation for rapid user inputs.
- **Icon Dependency Weight**: MUI icons are imported, but MUI component library is not used for core layout. Consider lighter SVG icons (e.g. `lucide-react`) in future bundle optimization.

---

## 3. Backend Service Layer Audit (`server/`)

### 3.1 Dependencies & Versions
- **Server Framework**: `Flask>=3.0.0`
- **CORS Middleware**: `flask-cors>=4.0.0`
- **Configuration**: `python-dotenv>=1.0.0`
- **AI SDK**: `ollama>=0.3.0`
- **HTTP & Search**: `requests>=2.31.0`, `ddgs>=9.0.0`
- **Database ORM & Driver**: `SQLAlchemy>=2.0.0`, `psycopg[binary]>=3.1.0`
- **Voice Wake (optional)**: `sounddevice>=0.4.0`, `faster-whisper>=1.0.0`, `openwakeword>=0.6.0` (bundled Silero VAD), `onnxruntime>=1.16.0`, `numpy>=1.24.0`

### 3.2 Architectural Strengths
- **Repository Pattern**: Strict isolation between business route handlers in [server.py](file:///Users/poorvanshtonk/Nexa%20AI/server/server.py) and data persistence in [repositories/](file:///Users/poorvanshtonk/Nexa%20AI/server/repositories/).
- **Transaction Safety**: Context-managed database sessions via `session_scope()` with automatic rollback on errors and connection pre-pinging.
- **Clean Validation Layer**: Centralized payload, string, and UUID validation in [server/utils/validators.py](file:///Users/poorvanshtonk/Nexa%20AI/server/utils/validators.py).
- **Diagnostics**: Built-in `/health` endpoint validating both HTTP readiness and live database connectivity.

### 3.3 Weaknesses & Improvement Areas
- **Authentication Absence**: Routes currently resolve user identity through `UserRepository.get_or_create_default_user()`.
- **Keyword Tool Routing**: [server/router.py](file:///Users/poorvanshtonk/Nexa%20AI/server/router.py) relies on static substring checks (`if "weather" in message: ...`) rather than model-driven function calling.
- **Synchronous Execution**: Route handling is synchronous WSGI. Voice wake inference runs off-request on a bounded background worker thread, so `/voice/wake` polling stays responsive; chat token streaming would still benefit from ASGI (e.g. FastAPI or Quart) or Flask Server-Sent Events (SSE).

---

## 4. Database & Persistence Layer Audit

### 4.1 Technology
- **Engine**: PostgreSQL 13+
- **ORM**: SQLAlchemy 2.0 with type-annotated mapped columns (`Mapped[...]`, `mapped_column(...)`).
- **Driver**: `psycopg` (Version 3), configured with connection pooling (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`, `pool_pre_ping=True`).

### 4.2 Data Model Quality
- **UUID Primary Keys**: All entities use UUID keys generated via database `gen_random_uuid()` defaults.
- **Foreign Key Constraints & Cascades**:
  - `conversations.user_id` cascades on user delete.
  - `messages.conversation_id` cascades on conversation delete.
  - `conversations.model_id` uses `ON DELETE SET NULL`.
- **Integrity Constraints**:
  - Unique constraint on `messages(conversation_id, message_order)` ensures chronological consistency.
  - Unique constraint on `ai_models(provider, model_name, model_version)` prevents catalog duplicates.
  - Check constraints enforce non-empty names and valid message roles (`user`, `assistant`, `system`, `tool`).

---

## 5. AI Engine & Tools Audit

### 5.1 Ollama Integration
- **Default Model**: `qwen2.5:7b` (configured in [server/config.py](file:///Users/poorvanshtonk/Nexa%20AI/server/config.py)).
- **Prompt Strategy**: Injects a concise system persona (`You are Nexa AI... Friendly, Personal assistant`) followed by up to 20 normalized history turns from the database.
- **Reliability**: Catches Ollama connection errors and returns a 502 `ollama_error` envelope rather than crashing the process.

### 5.2 Tool Implementations
- **Weather Tool ([server/tools/weather_tool.py](file:///Users/poorvanshtonk/Nexa%20AI/server/tools/weather_tool.py))**:
  - Connects to OpenWeatherMap REST API.
  - Input parsing extracts target city after the preposition "in".
  - Error handling: Gracefully handles missing cities, invalid API keys, and network timeouts.
- **DateTime Tool ([server/tools/datetime_tool.py](file:///Users/poorvanshtonk/Nexa%20AI/server/tools/datetime_tool.py))**:
  - Zero external dependencies; formats current host time and date.
- **Search Tool ([server/tools/search_tool.py](file:///Users/poorvanshtonk/Nexa%20AI/server/tools/search_tool.py))**:
  - Uses `ddgs.DDGS.news` to retrieve live news snippets.
  - Queries are rewritten with a heuristic suffix (`news 2026`).

---

## 6. Security & Vulnerability Assessment

### 6.1 Findings & Remediation Matrix

| Category | Current State | Risk Level | Recommended Remediation |
|---|---|---|---|
| **Authentication** | Default local user, no login gate | 🔴 High | Implement bcrypt password hashing + JWT Bearer authentication. |
| **Authorization** | All conversations visible to default user | 🔴 High | Scope all queries strictly to `g.current_user.user_id`. |
| **CORS Policy** | `CORS(app)` without origin limits | 🟡 Medium | Restrict allowed origins to frontend URL (`http://localhost:5173` in dev). |
| **Secret Management** | `.env` read via `python-dotenv`, excluded from git | 🟢 Low / Good | Maintain strict `.gitignore` rules; never commit `.env`. |
| **SQL Injection** | SQLAlchemy ORM parameterized queries | 🟢 Low / Protected | Maintain ORM abstraction; avoid raw unsanitized SQL string formatting. |
| **Input Validation** | String length limits & UUID checking | 🟢 Low / Protected | Validators in `server/utils/validators.py` protect all inputs. |

---

## 7. Testing & Quality Assurance Audit

### 7.1 Existing Tests
- **[tests/test_validators.py](file:///Users/poorvanshtonk/Nexa%20AI/tests/test_validators.py)**: Tests string trimming, max-length enforcement, UUID formatting, and error throwing.
- **[tests/test_api_chat_contract.py](file:///Users/poorvanshtonk/Nexa%20AI/tests/test_api_chat_contract.py)**: Mocks database sessions and validates `/chat` request validation, error responses, and tool response envelopes.
- **[tests/test_voice_wake.py](file:///Users/poorvanshtonk/Nexa%20AI/tests/test_voice_wake.py)**: Wake phrase/command extraction, engine status/transitions, `/voice/wake` auth and stop routes, fake int16 audio-device capture, and a VAD-gated worker wake simulation.

### 7.2 Execution Verification
Running the test suite:
```bash
./.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
# Output: Ran 8 tests in 0.006s -> OK
```

---

## 8. Strategic Tech Stack Recommendations

1. **Adopt Native Function Calling**:
   - Retire the keyword parsing in `router.py`. Provide formal tool JSON schemas to `ollama.chat()` so models like `qwen2.5:7b` invoke tools autonomously.
2. **Implement JWT Authentication**:
   - Install `bcrypt` and `PyJWT`. Create `server/utils/auth.py` and enforce `@require_auth` on all data routes.
3. **Multi-Model Registry**:
   - Utilize `ollama.list()` to automatically discover local models and expose a dynamic model-selection layer in the UI header.
4. **Enable Token Streaming (SSE)**:
   - For long responses, implement Server-Sent Events (`text/event-stream`) in Flask so the React UI renders tokens with zero initial latency.

---

## 9. Voice Engine Addendum (2026-12)

The audit above predates the voice implementation. Current state:

- **Backend listener** — `server/services/native_wake.py` captures 16 kHz int16 audio with `sounddevice`, gates it with Silero VAD (`openwakeword.vad`), and transcribes candidate utterances with `faster-whisper` (`tiny.en`, CPU `int8`). Whisper/ONNX inference runs on a dedicated worker thread; the audio callback only enqueues bounded frames. The mic opens lazily on the first authenticated poll and is released on command delivery, cancel, explicit stop, idle timeout, logout, or tab close.
- **HTTP surface** — `GET /voice/wake` (poll + one-shot wake/command/cancel signals) and `POST /voice/wake/stop` (idempotent mic release). Both require JWT auth. `GET /voice/wake?active=false` reports status without opening the mic.
- **Client** — `PollingWakeDetector` consumes server wake/command events; `VoiceSession` prefers the local engine for "Hey Nexa"/"Nexa" and automatically falls back to `WebSpeechWakeWordDetector` when the engine is disabled or fails to load. Browser-only phrases ("Hey Jarvis", "Computer") always use browser recognition.
- **Privacy** — Audio is processed in memory and never persisted; only the transcribed command leaves the backend, and it is sent through the existing `POST /chat` pipeline.
- **Dependencies** — Optional, so the base server stays lightweight. See `requirements.txt`, `.env.example`, and [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md).
- **Trade-offs** — CPU `tiny.en` favours latency over accuracy; English-only matching; one shared microphone session per backend process; model download is required on first run unless `WHISPER_WAKE_MODEL` points at a cached path.

Verification:

```bash
.venv/bin/python -m pytest tests/test_voice_wake.py -q
cd client && npx tsc -b --pretty false
```

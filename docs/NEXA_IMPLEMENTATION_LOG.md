# NEXA Implementation Log (Persistent AI Core)

Date: 2026-11-18  
Scope: Evolve existing NEXA AI prototype into a PostgreSQL-backed, persistent application (Phase: core persistence, profile/preferences, frontend integration). No voice, RAG, multi-agent, or advanced automation implemented.

## CP5 — Local VAD + Whisper "Hey Nexa" engine (2026-12-08)

Scope: replace the interim openWakeWord `hey_jarvis` model with a local Silero VAD + faster-whisper engine for "Hey Nexa", including server-side command capture and updated client polling/fallback. Full reference: [`NATIVE_WAKE_ENGINE.md`](NATIVE_WAKE_ENGINE.md).

### Backend
- `server/services/native_wake.py` now:
  - opens a 16 kHz mono int16 `sounddevice` input stream only while an authenticated client polls;
  - gates frames with Silero VAD (`openwakeword.vad`, bundled `silero_vad.onnx`);
  - transcribes candidate utterances with `faster-whisper` (`tiny.en`, CPU `int8`);
  - matches "Hey Nexa" variants and extracts a trailing command from the same utterance;
  - keeps listening after a bare wake and returns the command on a later poll (7.5 s wait, 1.08 s trailing silence);
  - exposes `enabled`/`available`/`starting`/`detected`/`capturing_command`/`command`/`cancelled`/`engine`/`model` in status;
  - releases the mic on command, cancel, explicit stop, idle watchdog (`WAKE_IDLE_TIMEOUT`), and model-load failure;
  - serializes start/stop with a lock so overlapping polls cannot open two streams;
  - ships a live CLI smoke test (`python server/services/native_wake.py`).
- `server/server.py`: `GET /voice/wake` supports `?active=false` probing; `POST /voice/wake/stop` releases the mic; the eager startup call was removed (lazy start on first poll).
- Optional dependencies documented in `requirements.txt` (`sounddevice`, `faster-whisper`, `openwakeword`, `onnxruntime`, `numpy`).

### Frontend
- `client/src/voice/pollingWakeDetector.ts`: consumes server wake/command/cancel events, guards against overlapping polls, and reports unavailable engines so the session can fall back.
- `client/src/voice/voiceSession.ts`: prefers the native engine for "Hey Nexa"/"Nexa"; automatically falls back to `WebSpeechWakeWordDetector` when the engine is disabled or fails to load; keeps push-to-talk working when hands-free is off; releases the server mic on disable/logout/tab close.
- `client/src/voice/wakeWordDetector.ts` + `useVoiceAssistant.ts`: in-session wake+command capture for the browser fallback, Safari gesture arming, and stale-error clearing.
- `App.tsx`, `SettingsModal.tsx`, `VoiceControl.tsx`: voice toggle/phrase options now describe local-engine vs. browser phrases; transient errors auto-dismiss; `pagehide`/`beforeunload` stop the server mic.

### Configuration migration
- `VOICE_WAKE_ENABLED=true` enables the engine.
- New: `WHISPER_WAKE_MODEL` (default `tiny.en`), `WAKE_VAD_THRESHOLD` (default `0.42`), `WAKE_IDLE_TIMEOUT` (default `6`). `WAKE_WORD_COOLDOWN` is retained.
- Obsolete: `WAKE_WORD_MODEL` and `WAKE_WORD_THRESHOLD` from the openWakeWord implementation. They are ignored; remove or leave them, but do not expect them to change behavior.

### Tests added
- `tests/test_voice_wake.py`: wake variants and command extraction; status and `consume_status` transitions; endpoint auth/`active=false`/stop; fake int16 stream capture; VAD-gated worker wake simulation.

### Verification
```bash
.venv/bin/python -m pytest tests/test_voice_wake.py -q
cd client && npx tsc -b --pretty false
VOICE_WAKE_ENABLED=true .venv/bin/python server/services/native_wake.py   # live mic smoke test
```

Execution status at authoring time: **not run**. The tool harness rejected command execution with `deepseek-v4.1-flash is temporarily unavailable` (safety classifier outage), so this entry records implementation and the verification commands, not passing results. Real-speech recognition still needs validation on a machine with a microphone.

## CP4 — Query timings and plans (2026-11-22)

- Added `dbms/05_query_timings.md` documenting the active-conversation list and ordered-message history query shapes, their supporting indexes, plan checks, and reproducibility procedure.
- Added `dbms/plans/` with a rollback-only synthetic fixture for 10,000 conversations / 250,000 messages and `EXPLAIN (ANALYZE, BUFFERS, VERBOSE, SETTINGS)` statements for both queries.
- No execution-time numbers or actual plans are claimed: localhost PostgreSQL was unavailable, and a temporary server could not start because shared-memory creation was denied. The report records this limitation and how to produce measured results on a disposable PostgreSQL database.
- Identified redundant indexing: `uq_messages_conversation_order` already creates a unique B-tree on `(conversation_id, message_order)`, duplicating `idx_messages_conversation_order`. No schema change was made as part of this documentation/performance review.

## 1. Pre-Implementation Inspection Summary

### Sources inspected
- `NEXA_TECHNICAL_AUDIT.md`
- `dbms/01_normalization.md`
- `dbms/02_er_diagram.mmd`
- `dbms/03_schema.sql`
- Backend: `server/server.py`, `server/config.py`, `server/router.py`, `server/services/ollama_service.py`, `server/memory/*`, `server/tools/*`
- Frontend: `client/src/App.tsx`, components, styles, types, package config
- Root docs/config: `README.md`, `.env.example` (names only), `requirements.txt` state

### Existing DB schema (confirmed from `dbms/03_schema.sql`)
- Uses existing PostgreSQL schema (no recreation). Key tables:
  - `users`, `ai_models`, `conversations`, `messages`, `user_preferences`, `user_devices`, `tool_integrations`, `tool_invocations`
- Notable constraints/features:
  - UUID PKs with `gen_random_uuid()` defaults
  - FKs and cascades (e.g. conversations/messages cascade from parent ownership chain; `conversations.model_id` `ON DELETE SET NULL`; `tool_invocations.tool_id` `ON DELETE RESTRICT`)
  - `uq_messages_conversation_order (conversation_id, message_order)`
  - `uq_ai_models_identity (provider, model_name, model_version)`
  - `updated_at` triggers on mutable tables (users/ai_models/conversations/user_preferences/user_devices/tool_integrations)

### Important implementation constraint observed
- Schema assumes `gen_random_uuid()` availability (commonly requires `pgcrypto` extension depending on PostgreSQL setup). This implementation does **not** alter schema or create extensions; any missing extension is a manual DB prerequisite.

## 2. Architecture Changes Implemented

### Backend
- Added PostgreSQL connection/config layer (SQLAlchemy 2.x + psycopg-compatible URL handling):
  - `server/database/db.py` (engine/session factory, transactional scope, connection health check)
  - `server/database/base.py` (Declarative base)
- Added ORM models mapped to existing schema tables:
  - `server/models/user.py`, `conversation.py`, `message.py`, `preferences.py`, `device.py`, `ai_model.py`, `tool_integration.py`, `tool_invocation.py`, `__init__.py`
- Added repository layer for persistence operations:
  - `server/repositories/user_repository.py`
  - `server/repositories/conversation_repository.py`
  - `server/repositories/message_repository.py`
- Added API/validation utilities:
  - `server/utils/api.py` (consistent JSON success/error responses, backward-compatible keys)
  - `server/utils/validators.py` (UUID, string, payload validation)
- Refactored Flask app (`server/server.py`) to provide:
  - Conversation CRUD/archive APIs
  - Profile/preferences APIs
  - Upgraded `/chat` endpoint with PostgreSQL persistence and backward-compatible response fields
  - Safer error handling/logging and `/health` endpoint

### AI/tooling behavior preserved and adjusted
- Preserved keyword-based tool routing (`server/router.py`) and existing tools:
  - weather (`server/tools/weather_tool.py`)
  - date/time (`server/tools/datetime_tool.py`)
  - news search (`server/tools/search_tool.py`)
  - current model info shortcut in router
- Updated Ollama service (`server/services/ollama_service.py`) to accept explicit conversation history items (DB-backed), while retaining legacy JSON fallback for compatibility if no history is provided.
- `POST /chat` now persists **both user and assistant/tool responses** in PostgreSQL (when DB available), fixing prior inconsistency where tool-routed user messages were not stored.
- No duplicate JSON+PostgreSQL write path introduced in `/chat`.

### Frontend
- Replaced local-only chat history state with backend-backed conversation/message flow:
  - `client/src/App.tsx` now loads conversations/messages from APIs, creates/selects/deletes/renames/archives conversations, and sends chat with `conversation_id`
- Added typed API client and DTO/types:
  - `client/src/api.ts`
  - `client/src/types/api.ts`
  - `client/src/utils/chat.ts`
  - updated `client/src/types/message.ts`
- Updated UI components:
  - `client/src/components/Sidebar.tsx` (persistent conversation list/search/rename/archive/delete)
  - `client/src/components/ChatWindow.tsx` (loading state, persisted messages)
  - `client/src/components/ChatInput.tsx` (removed debug logs, preserves behavior)
  - `client/src/components/ChatMessage.tsx` (removed debug logs)
  - `client/src/components/Header.tsx` (shows selected conversation title)
  - `client/src/components/ProfileModal.tsx` (loads/saves profile via backend APIs)
  - `client/src/components/SettingsModal.tsx` (persists theme/language preferences; clearly marks unsupported items)

## 3. PostgreSQL Integration Details

### Configuration
- `server/config.py` now supports:
  - `DATABASE_URL` (preferred), with normalization for `postgres://` and `postgresql://` to SQLAlchemy `postgresql+psycopg://`
  - fallback discrete vars: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
  - SQLAlchemy pool/logging settings

### Connection/session management
- Centralized engine/session in `server/database/db.py`
- `pool_pre_ping=True` enabled
- Transaction helper `session_scope()` with commit/rollback/close
- Connection health check (`check_database_connection`) and `/health` endpoint
- Graceful error responses for DB failures in API routes (503 where appropriate)

### Schema usage (no destructive changes)
- Uses existing tables/constraints as-is
- No table recreation, drops, truncations, or schema modifications performed
- No migration SQL file created because no schema change was required for this phase

## 4. Implemented API Endpoints

### Health
- `GET /health` — returns service status and DB connectivity state

### Chat
- `POST /chat`
  - Accepts legacy `{ "message": "..." }` and new `{ "message": "...", "conversation_id": "<uuid>" }`
  - Creates conversation if not supplied
  - Persists user message and assistant/tool response
  - Sends recent conversation history to Ollama path
  - Returns `reply`, `conversation_id`, conversation summary, saved message objects, and `source` (`tool`/`ollama`)

### Conversations
- `POST /conversations`
- `GET /conversations` (`?include_archived=true|false`)
- `GET /conversations/<conversation_id>` (includes chronologically ordered messages)
- `PATCH /conversations/<conversation_id>` (rename/archive)
- `DELETE /conversations/<conversation_id>` (respects existing FK cascades)
- `POST /conversations/<conversation_id>/archive`

### Profile & Preferences
- `GET /profile`
- `PUT /profile`
- `GET /preferences`
- `PUT /preferences`

## 5. Frontend Integration Notes

- Sidebar now reflects persistent backend conversations and supports search/select/create/rename/archive/delete.
- Chat window restores selected conversation messages from backend after refresh (when backend/DB available).
- Profile modal loads/saves `name` and `city` through backend APIs and shows success/failure feedback.
- Settings modal persists `theme` and `language` preferences; unsupported controls (font size, docs/feedback/upgrade actions) are explicitly marked not implemented.
- Backward compatibility retained in `/chat` response (`reply` field still present) while adding richer metadata.

## 6. Validation, Error Handling, and Logging

- Request validation added for JSON payload shape, non-empty strings, UUIDs, booleans, and preference payloads.
- Consistent JSON error/success helpers (`server/utils/api.py`) with safe user-facing messages.
- Database exceptions handled and logged server-side; internal traces/credentials not returned to frontend.
- Ollama failures in chat path return 502-style safe error (`ollama_error`) without leaking internals.
- Weather tool debug logging sanitized to avoid exposing API key/response payloads.

## 7. Dependencies and Configuration Updates

- Updated `.env.example` with PostgreSQL and server options (variable names/placeholders only)
- Added root `requirements.txt` with backend/runtime deps including SQLAlchemy and psycopg
- Updated `README.md` with current architecture, setup, endpoints, and notes
- **Did not modify real `.env`**

## 8. Testing Results (Executed)

### Static/compile checks
- Backend syntax/compile check:
  - Command: `PYTHONPATH=server ./.venv/bin/python -m py_compile server/config.py server/server.py server/database/db.py server/database/base.py server/models/*.py server/repositories/*.py server/services/ollama_service.py server/router.py server/tools/*.py server/utils/*.py`
  - Result: **PASS**
- Frontend TypeScript build check:
  - Command: `cd client && npx tsc -b --pretty false`
  - Result: **PASS**

### Automated tests
- Added tests:
  - `tests/test_validators.py`
  - `tests/test_api_chat_contract.py`
- Initial run failed due missing SQLAlchemy/psycopg in `.venv` test environment.
- Installed missing deps into project `.venv`:
  - `./.venv/bin/python -m pip install sqlalchemy "psycopg[binary]"`
  - Result: **Installed successfully**
- Unit/API contract tests:
  - Command: `PYTHONPATH=server ./.venv/bin/python -m unittest discover -s tests -p 'test_*.py'`
  - Result: **PASS** (8 tests; 0 failures, 0 errors)

### Environment/runtime verification attempts
- PostgreSQL connectivity check (current env/config):
  - Result: **FAIL (environment not configured/reachable in this session)** — `DATABASE_URL`/DB vars not set in active environment; local connection attempt failed with connection refused.
- Flask app startup/import verification (process-level):
  - `server/server.py` compiles and app imports; full runtime server start with live DB not verified in this session because PostgreSQL is unavailable/unconfigured.
- Ollama generation end-to-end:
  - **Not executed/passed in this session** (depends on running Ollama service/model and DB-backed chat flow with live persistence).
- Frontend runtime integration against live backend/DB:
  - **Not executed end-to-end in this session** (requires running backend + DB + frontend dev servers).

### Requirement checklist status
1. PostgreSQL connection succeeds: **NOT VERIFIED in current environment** (DB not reachable/configured)
2. Flask starts successfully: **PARTIALLY VERIFIED** (compile/import OK; live run not completed)
3. Conversation can be created: **Code implemented + API contract tested with mocked DB session**; live DB test not executed
4. Message can be stored: **Implemented; covered by mocked chat flow test logic, not live DB**
5. Ollama generates response: **Not executed live**
6. Assistant response stored: **Implemented; not live-verified**
7. Conversation history retrievable: **Implemented; not live-verified**
8. Refresh preserves conversations: **Frontend integration implemented; not live-verified**
9. Rename/archive conversations: **Implemented; not live-verified end-to-end**
10. Profile/preferences update: **Implemented; not live-verified end-to-end**
11. Existing tools still work: **Tool modules preserved/routed; unit-level live runtime not fully revalidated here**
12. Invalid requests return appropriate errors: **PARTIALLY VERIFIED** (validator tests + chat endpoint validation tests pass)

## 9. Known Issues / Limitations

- No authentication/authorization; default-user model only (not multi-user secure).
- `gen_random_uuid()` dependency in existing schema may require `pgcrypto` extension in some PostgreSQL environments (no schema changes made).
- Full DB-backed E2E verification could not be completed here due unavailable PostgreSQL/Ollama runtime services.
- Some settings UI actions remain intentionally unimplemented (font size, docs/feedback/upgrade).
- Search tool still uses a fixed `news 2026` query suffix (pre-existing behavior retained).

## 10. Manual Steps Required (if needed)

1. Ensure PostgreSQL is running and accessible with credentials matching `.env` / `DATABASE_URL`.
2. Confirm `dbms/03_schema.sql` has been applied (already stated as done) and `gen_random_uuid()` is available.
3. Set `DATABASE_URL` (recommended) or DB_* vars in `.env`.
4. Ensure Ollama is running and the configured model is available.
5. Start backend and frontend as documented in `README.md`.

## 11. Architectural Decisions

- **Preserve existing schema:** ORM models align to current `dbms/03_schema.sql` instead of creating migrations or altering tables.
- **Repository pattern:** Added repositories to isolate persistence logic and enable future user-isolation/auth integration.
- **Backward-compatible API evolution:** `/chat` keeps `reply` while adding structured metadata (`conversation_id`, saved messages, source).
- **No duplicate persistence:** `/chat` no longer writes to JSON conversation history; DB is the primary persistence path.
- **Safe-by-default UI claims:** Unsupported settings actions are labeled/disabled instead of pretending to work.

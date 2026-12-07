# Jarvis Core Implementation — Handover

This record describes the 4-pillar "Identity + Intelligent Orchestration" phase implemented from `FUTURE_ROADMAP.md`, plus the seam reserved for MCP integration.

## What changed

Backend:
- `server/persona.py` — Jarvis-style system prompt; user name/city context when known.
- `server/tools/registry.py` — tool definition registry with Ollama-compatible JSON schemas, structured execution, and `register_tool()` as the extension point. Built-ins: `get_datetime`, `get_weather`, `search_web`.
- `server/tools/{datetime_tool,weather_tool,search_tool}.py` — structured handlers added for the agent; legacy `get_*_response(message)` keyword functions retained as fallback.
- `server/services/agent_service.py` — native function-calling loop: model chooses tools, results are appended as `role=tool` messages, bounded by `max_tool_rounds`, with fallback to keyword routing/plain chat if the model or SDK cannot call tools.
- `server/services/model_registry.py` — `ollama.list()` discovery, catalog sync into `ai_models`, `GET /models`, per-request model resolution with fallback.
- `server/tools/location_tool.py` + `GET/POST /location` — browser geolocation is reverse-geocoded via Nominatim (no API key), stored in `users.city` and `location_*` preferences, and included in the persona prompt so weather and local questions work without naming a city. Denied/unavailable geolocation leaves the profile city untouched.
- `server/repositories/{model_repository,tool_repository}.py` — catalog upserts and tool-integration/invocation persistence.
- `server/server.py` — every data route now requires `@require_auth` and resolves the user from the JWT; the default-user fallback and `X-Nexa-User-Id` header were removed. `/chat` runs the agent, records tool invocations in a savepoint, and returns `model`, `source`, and `tool_calls`. `PATCH /conversations/<id>` and `POST /chat` accept `model`.
- `server/utils/auth.py` + `server/config.py` — JWT secret is configurable via `JWT_SECRET`.
- `server/services/native_wake.py` — lazy Silero VAD + faster-whisper listener for "Hey Nexa"; captures the command server-side and releases the mic on command/cancel/stop/idle. See [`NATIVE_WAKE_ENGINE.md`](NATIVE_WAKE_ENGINE.md).
- `dbms/04_auth_identity_migration.sql` — adds `users.email` and `users.password_hash` (the ORM already mapped them, but `03_schema.sql` predated auth).

Frontend:
- `App.tsx` — auth gate with `/auth/me`, 401 event handling, model state, sign out, per-conversation model restore.
- `api.ts` — bearer token on every call, token clearing and `nexa:unauthorized` event on 401, `/models`, `model` argument on chat/conversation calls.
- `Header.tsx` — model picker; `Sidebar.tsx` — signed-in user and sign out; `AuthModal.tsx` — non-dismissible when authentication is required.
- `client/src/voice/` — `VoiceSession` wake/listen/think/speak state machine, `PollingWakeDetector` for the local engine, `WebSpeechWakeWordDetector` fallback, and `useVoiceAssistant`; `VoiceControl` (header mic) and `VoiceOverlay` (gradient orb) render the voice states.

## MCP integration seam

`server/tools/registry.py` is the single place capabilities enter the agent:

```python
from tools.registry import ToolDefinition, register_tool

register_tool(ToolDefinition(
    name="read_file",
    display_name="Read File",
    category="external",
    description="Read a local file exposed by an MCP server.",
    parameters={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
    handler=lambda path: mcp_client.call("read_file", {"path": path}),
))
```

An MCP adapter can enumerate MCP server tools at startup, translate each tool's schema into `ToolDefinition`, and register it. The chat route, invocation logging, UI tool metadata, and fallback path need no changes.

## Verification performed

- `PYTHONPATH=server ./.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` — 32 tests pass (auth, chat contract, agent loop, tool registry, model registry, validators).
- `cd client && npx tsc -b --pretty false` — passes.
- Live stack: temporary PostgreSQL 18 + Ollama `qwen2.5:7b` and `llama3:latest`.
  - Register/login, `/models` discovery, `/health` all returned 200.
  - `POST /chat` produced a real `get_datetime` tool call, logged in `tool_invocations`, and a JARVIS-style grounded answer.
  - A two-tool request called `get_datetime` + `get_weather` in one turn.
  - Switching to `llama3:latest` worked and persisted `conversations.model_id`.
  - A second user saw no conversations and got 404 accessing the first user's conversation ID.
  - Browser flow: auth gate → login → model picker → send message → sign out.
- Device location (2026-11 follow-up): `POST /location` with Mumbai coordinates reverse-geocoded live through Nominatim to "Mumbai, Maharashtra, India"; profile `city` and `location_*` preferences persisted; browser auto-detection with a simulated GPS fix showed "Near Mumbai, Maharashtra, India" in the header and the resolved city in Settings; a follow-up "What's the weather like right now?" made the agent call `get_weather` with `{"city": "Mumbai"}` without the city being typed. 39 backend tests pass and `tsc -b` is clean.
- Voice engine (2026-12, pending execution): `tests/test_voice_wake.py` and the frontend typecheck were prepared, but command execution was blocked in the authoring environment by a tool-harness classifier outage. Run `.venv/bin/python -m pytest tests/test_voice_wake.py -q` and `cd client && npx tsc -b --pretty false`, then validate live recognition with `VOICE_WAKE_ENABLED=true python server/services/native_wake.py`.

Known limits: RAG, proactive scheduler, and device/IoT integrations remain unimplemented (long-term roadmap phases). Voice uses a local Silero VAD + faster-whisper wake engine for "Hey Nexa" when enabled, with browser speech recognition as a fallback. Tool metadata is returned by the API but not rendered as a separate UI chip.

Location follow-up (2026-11): weather's `city` argument is now optional; `execute_tool()` passes user context to handlers that declare it, so `get_weather` falls back to `users.city`. The persona instructs the model not to ask which city for local questions, and the keyword fallback uses the same saved city. `detectLocationInBrowser()` lets an older backend (without `/location`) still detect location by resolving via Nominatim in the browser and persisting through `PUT /profile` and `PUT /preferences`.

Voice/KWS (2026-12): `client/src/voice/` adds `WakeWordDetector` (Ollama-independent), `WebSpeechWakeWordDetector` (continuous browser recognition + phrase matching), `PollingWakeDetector` (server wake engine over HTTP), `VoiceSession` (wake → listen → think → speak state machine with barge-in), and `useVoiceAssistant`. `VoiceControl` is a single header mic button (dim while sleeping, pulsing while active); Settings → Voice keeps an off switch and wake-phrase choices. Commands go through the existing `POST /chat`, and replies are spoken with `SpeechSynthesis`. `VoiceOverlay` renders a Siri-style gradient orb only while listening/thinking/speaking. Voice turns are tagged in `localStorage` (persists across reloads/tabs) and filtered out of the written transcript, so the conversation stays voice-only; typed chats are unaffected.

Local wake engine (2026-12): `server/services/native_wake.py` opens the system microphone only while an authenticated client polls `GET /voice/wake`, captures 16 kHz int16 frames on the audio callback, gates them with Silero VAD (bundled with `openwakeword`), and transcribes candidate utterances with `faster-whisper`. It hears "Hey Nexa" (plus common mishearings such as "Nexa"/"nexus"/"next a") and, when the command is spoken in the same breath, returns wake + command in one poll; otherwise it keeps listening for the command and returns it on a later poll. The client consumes that command directly, so no browser microphone is involved and Safari needs no post-wake gesture. `POST /voice/wake/stop`, the idle watchdog (`WAKE_IDLE_TIMEOUT`), logout, and tab close all release the system mic. Enable it by installing the optional deps in `requirements.txt` and setting `VOICE_WAKE_ENABLED=true` (optional `WHISPER_WAKE_MODEL=tiny.en`, `WAKE_VAD_THRESHOLD`, `WAKE_WORD_COOLDOWN`). If the engine is disabled or its models cannot load, the client automatically falls back to `WebSpeechWakeWordDetector`; phrases such as "Computer" and "Hey Jarvis" always use the browser. On Safari, fallback browser listening requires one tap to arm, surfaced as a dismissible prompt. `tests/test_voice_wake.py` covers wake phrase/command extraction, engine state transitions, endpoint auth/stop behavior, fake int16 mic capture, and a VAD-gated worker wake simulation; live recognition accuracy still requires a real microphone. See [`NATIVE_WAKE_ENGINE.md`](NATIVE_WAKE_ENGINE.md) for configuration, API fields, and troubleshooting. Narrow screens now start with the sidebar closed so the conversation is visible.

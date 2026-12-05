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
- `dbms/04_auth_identity_migration.sql` — adds `users.email` and `users.password_hash` (the ORM already mapped them, but `03_schema.sql` predated auth).

Frontend:
- `App.tsx` — auth gate with `/auth/me`, 401 event handling, model state, sign out, per-conversation model restore.
- `api.ts` — bearer token on every call, token clearing and `nexa:unauthorized` event on 401, `/models`, `model` argument on chat/conversation calls.
- `Header.tsx` — model picker; `Sidebar.tsx` — signed-in user and sign out; `AuthModal.tsx` — non-dismissible when authentication is required.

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

Known limits: RAG, proactive scheduler, and device/IoT integrations remain unimplemented (long-term roadmap phases). Voice today uses browser speech recognition (internet + Chrome/Edge recommended), not a fully local wake-word model. Tool metadata is returned by the API but not rendered as a separate UI chip.

Location follow-up (2026-11): weather's `city` argument is now optional; `execute_tool()` passes user context to handlers that declare it, so `get_weather` falls back to `users.city`. The persona instructs the model not to ask which city for local questions, and the keyword fallback uses the same saved city. `detectLocationInBrowser()` lets an older backend (without `/location`) still detect location by resolving via Nominatim in the browser and persisting through `PUT /profile` and `PUT /preferences`.

Voice/KWS (2026-11): `client/src/voice/` adds `WakeWordDetector` (Ollama-independent), `WebSpeechWakeWordDetector` (continuous browser recognition + phrase matching), `VoiceSession` (wake → listen → think → speak state machine with barge-in), and `useVoiceAssistant`. `VoiceControl` is a single header mic button (dim while sleeping, pulsing while active); Settings → Voice keeps an off switch and wake-phrase choices. Commands go through the existing `POST /chat`, and replies are spoken with `SpeechSynthesis`. `VoiceOverlay` renders a Siri-style gradient orb only while listening/thinking/speaking. Voice turns are tagged in `localStorage` (persists across reloads/tabs) and filtered out of the written transcript, so the conversation stays voice-only; typed chats are unaffected. The browser mic is closed at idle: wake detection moved to `server/services/native_wake.py`, which polls via `GET /voice/wake`. Enable it by installing the optional deps in `requirements.txt`, setting `VOICE_WAKE_ENABLED=true` and `WAKE_WORD_MODEL=/path/to/model.onnx`; the browser mic then opens only after a wake signal and the listener re-arms 2s after the reply. Until a model is configured, the mic button remains the working push-to-talk path. Hands-free defaults on when no `voice_enabled` preference exists. Current provider needs browser speech recognition (Chrome/Edge, internet) for the spoken command; an on-device model can implement the same interface later. Native wake detection currently uses the bundled `hey_jarvis` model as an interim wake phrase because openWakeWord has no "hey nexa" model; "Hey Nexa" needs a custom `.onnx` model. The command mic is released on the first final transcript, on errors, and by a 15s watchdog, so it cannot stay open indefinitely. On Safari, which requires a user gesture for SpeechRecognition, a wake signal shows "Tap to speak" and the mic opens only after that tap. Verified with a simulated recognizer: wake phrase started command capture, the spoken command produced a real chat reply, and the reply was passed to TTS. Narrow screens now start with the sidebar closed so the conversation is visible.

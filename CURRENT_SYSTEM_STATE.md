# Nexa AI: Current System State & Architecture

This document provides a comprehensive technical overview of Nexa AI as it exists today. It covers the system architecture, frontend and backend implementation, API contracts, data models, and runtime flows.

---

## 1. System Overview

Nexa AI is a full-stack, local-first personal AI assistant with:
- A responsive **React 19 + TypeScript + Vite** Single Page Application (SPA).
- A **Python Flask** REST API service.
- **PostgreSQL persistence** via **SQLAlchemy 2.x** and **psycopg**.
- **Ollama integration** executing local LLMs (default `qwen2.5:7b`).
- Integrated utility tools for weather, local time, and DuckDuckGo news search.

---

## 2. Architecture Diagram

```mermaid
flowchart TD
    subgraph Client["Client (React 19 SPA)"]
        App["App.tsx (Root State)"]
        Header["Header.tsx"]
        Sidebar["Sidebar.tsx (Conversations)"]
        ChatWindow["ChatWindow.tsx"]
        ChatInput["ChatInput.tsx"]
        Modals["ProfileModal / SettingsModal / AuthModal"]
        Voice["VoiceSession / VoiceControl / VoiceOverlay"]
        APIClient["api.ts (Typed HTTP Client)"]
    end

    subgraph Backend["Backend Service (Flask)"]
        Server["server.py (Route Controller)"]
        Validators["utils/validators.py"]
        RepoU["UserRepository"]
        RepoC["ConversationRepository"]
        RepoM["MessageRepository"]
        Agent["services/agent_service.py (Tool Loop)"]
        Models["services/model_registry.py"]
        OllamaSvc["services/ollama_service.py"]
        Wake["services/native_wake.py (Silero VAD + Whisper)"]
    end

    subgraph External["AI & Data Providers"]
        OllamaDaemon["Ollama Daemon (qwen2.5:7b)"]
        WeatherAPI["OpenWeatherMap"]
        DuckDuckGo["DuckDuckGo News (ddgs)"]
        Mic["Host microphone (16 kHz int16)"]
    end

    subgraph DB["PostgreSQL Database"]
        T_Users["users"]
        T_Conversations["conversations"]
        T_Messages["messages"]
        T_Preferences["user_preferences"]
        T_Models["ai_models"]
        T_Tools["tool_integrations / tool_invocations"]
    end

    App --> Sidebar & Header & ChatWindow & ChatInput & Modals
    App --> Voice
    App --> APIClient
    Sidebar & Modals --> APIClient
    APIClient -->|HTTP / JSON + Bearer JWT| Server
    Voice -->|poll GET /voice/wake| Server

    Server --> Validators
    Server --> RepoU & RepoC & RepoM
    Server --> Wake
    Wake --> Mic
    RepoU --> T_Users & T_Preferences
    RepoC --> T_Conversations
    RepoM --> T_Messages

    Server --> Agent
    Agent --> OllamaDaemon
    Agent --> WeatherAPI
    Agent --> DuckDuckGo
    Agent -.->|invocation log| T_Tools
    Server --> Models
    Models --> OllamaDaemon
    Models --> T_Models
```

---

## 3. Frontend Architecture (`client/src/`)

### 3.1 Technology Stack
- **React 19 (`react@^19.2.4`)**: Component tree, hooks (`useState`, `useEffect`, `useCallback`, `useMemo`, `useRef`).
- **TypeScript (`~5.9.3`)**: Strict mode typing, DTO models, and component prop contracts.
- **Vite 8 (`vite@^8.0.1`)**: Build tooling and rapid development server.
- **Material UI Icons (`@mui/icons-material`)**: UI iconography.
- **Styling**: Modular CSS files combined with a modern variable-driven theme system ([ModernUI.css](file:///Users/poorvanshtonk/Nexa%20AI/client/src/ModernUI.css)).

### 3.2 Key Components & Responsibilities
- **[App.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/App.tsx)**:
  - Central orchestrator: loads conversation list, manages active `currentConversationId`, handles message streaming/state, controls sidebar and modal open states.
  - Theme state management (`dark` vs `light`), synced with `localStorage` and persisted to backend preferences.
  - Authentication gate: verifies stored JWT via `/auth/me`, shows `AuthModal`, handles 401 events, sign out.
  - Model state: loads `GET /models`, applies model per conversation, sends selected model with `/chat`.
- **[Header.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/Header.tsx)**:
  - Displays conversation title, status indicator (`Responding` / `Ready`), total message count, mobile sidebar hamburger toggle, and the model picker dropdown.
- **[Sidebar.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/Sidebar.tsx)**:
  - Renders list of conversation threads with active indicator, search filter, inline rename input, archive actions, and delete actions.
  - Links to open Profile and Settings modals; shows signed-in user and sign out.
- **[ChatWindow.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/ChatWindow.tsx)**:
  - Renders message transcript with auto-scrolling to bottom on new messages.
  - Displays empty-state hero greeting when no messages exist in thread.
  - Displays [TypingIndicator.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/TypingIndicator.tsx) when awaiting response.
- **[ChatMessage.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/ChatMessage.tsx)**:
  - Renders individual user and assistant bubbles, timestamps, and avatars.
- **[ChatInput.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/ChatInput.tsx)**:
  - Multi-line textarea message composer with `Enter` (send) vs `Shift+Enter` (newline) support.
- **[VoiceControl.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/VoiceControl.tsx) / [VoiceOverlay.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/VoiceOverlay.tsx)**:
  - Header mic status and a premium voice-session panel shown while listening/thinking/speaking.
- **Voice runtime ([client/src/voice/](file:///Users/poorvanshtonk/Nexa%20AI/client/src/voice/))**:
  - `useVoiceAssistant` owns a `VoiceSession` (wake → listen → think → speak → follow-up). `PollingWakeDetector` polls the server's Silero VAD + Whisper engine; `WebSpeechWakeWordDetector` is the browser fallback and handles Safari's gesture requirement. The local engine supports "Hey Nexa" and "Hey Alexa" and captures the spoken command without opening a browser mic.
- **[AuthModal.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/AuthModal.tsx)**:
  - Login/registration form; non-dismissible when authentication is required.
- **[ProfileModal.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/ProfileModal.tsx)**:
  - Form to view and update user `name` and `city`, communicating directly with `GET /profile` and `PUT /profile`.
- **[SettingsModal.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/SettingsModal.tsx)**:
  - Manages theme toggle, language selection, and the voice section (hands-free switch + wake phrase). "Hey Nexa"/"Nexa" and "Hey Alexa"/"Alexa" prefer the local engine; "Hey Jarvis"/"Computer" use browser speech recognition.

### 3.3 API Client Layer ([client/src/api.ts](file:///Users/poorvanshtonk/Nexa%20AI/client/src/api.ts))
- Standardizes all HTTP requests through a typed `request<T>` wrapper.
- Attaches `Authorization: Bearer <token>` from `localStorage`.
- Automatic envelope unwrapping: unwraps `{ success: true, data: T }` into `T`.
- On HTTP 401 for data routes, clears the token and dispatches `nexa:unauthorized`; `App.tsx` transitions to the login view.

---

## 4. Backend Architecture (`server/`)

### 4.1 Framework & Core Dependencies
- **Flask 3.x**: Microframework handling routing, error handlers, and HTTP serialization.
- **Flask-CORS**: Enables cross-origin requests from the Vite development server.
- **SQLAlchemy 2.x**: Object Relational Mapper for transactional database management.
- **psycopg (v3 binary)**: High-performance PostgreSQL driver.
- **Ollama Python SDK**: Communicates with the local Ollama daemon; supports native function calling.

### 4.2 Module Inventory

| Module | File | Purpose |
|---|---|---|
| **Entrypoint** | `server/server.py` | Flask application instance, route registrations, global error handlers. |
| **Configuration** | `server/config.py` | Loads `.env`, parses port, models, JWT secret, and sets up PostgreSQL connection strings. |
| **Database Pool** | `server/database/db.py` | Engine initialization, sessionmaker, `session_scope()` context manager, health check. |
| **Base Model** | `server/database/base.py` | SQLAlchemy `DeclarativeBase` subclass. |
| **Models** | `server/models/` | Mapped tables: `user.py`, `conversation.py`, `message.py`, `preferences.py`, `device.py`, `ai_model.py`, `tool_integration.py`, `tool_invocation.py`. |
| **Repositories** | `server/repositories/` | Data access layer: `user_repository.py`, `conversation_repository.py`, `message_repository.py`, `model_repository.py`, `tool_repository.py`. |
| **Agent Core** | `server/services/agent_service.py` | Native tool-calling loop with fallback to keyword routing / plain chat. |
| **Tool Registry** | `server/tools/registry.py` | JSON schemas, structured execution, and `register_tool()` extension point for MCP. |
| **Model Registry** | `server/services/model_registry.py` | `ollama.list()` discovery, catalog sync, model resolution. |
| **Ollama Service** | `server/services/ollama_service.py` | Assembles system prompt + historical turns; used by the fallback plain-chat path. |
| **Native Wake Engine** | `server/services/native_wake.py` | Lazy Silero VAD + faster-whisper microphone listener for "Hey Nexa"/"Hey Alexa"; command and follow-up capture, idle watchdog, start/stop control. See [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md). |
| **Router** | `server/router.py` | Legacy keyword heuristics, now fallback only. |
| **Tools** | `server/tools/` | External tool implementations: `weather_tool.py`, `datetime_tool.py`, `search_tool.py`. |
| **Persona** | `server/persona.py` | Jarvis-style system prompt with user context. |
| **Validation** | `server/utils/validators.py` | Validates UUIDs, non-empty strings, max lengths, and payload shapes. |
| **Auth** | `server/utils/auth.py` | bcrypt hashing, JWT creation/validation, `@require_auth`. |
| **API Helpers** | `server/utils/api.py` | Standard success and error response constructors. |

---

## 5. Endpoints & API Contract Reference

### 5.1 System Health
- **`GET /health`**
  - **Status**: 200 OK (DB connected) or 503 Service Unavailable (DB disconnected).
  - **Response**:
    ```json
    {
      "success": true,
      "data": {
        "service": "nexa-ai-server",
        "database": { "connected": true }
      }
    }
    ```

### 5.2 Authentication
- **`POST /auth/register`**: `{ "name": "...", "email": "...", "password": "...", "city"?: "..." }` → `{ "token", "user" }` (201). Requires `dbms/04_auth_identity_migration.sql`.
- **`POST /auth/login`**: `{ "email", "password" }` → `{ "token", "user" }`.
- **`GET /auth/me`**: authenticated profile of the token's user.

### 5.3 Models
- **`GET /models`**: `{ "models": [...], "default": "qwen2.5:7b", "ollama_reachable": true }` from `ollama.list()` and the `ai_models` catalog.

### 5.4 Chat
- **`POST /chat`**
  - **Body**:
    ```json
    {
      "message": "What's the weather in London and what time is it?",
      "conversation_id": "optional-uuid",
      "model": "optional:model-name"
    }
    ```
  - **Flow**:
    1. Validates payload; `@require_auth` resolves `g.user_id`.
    2. Resolves the requested model (falls back to `OLLAMA_MODEL`).
    3. Opens transactional session; resolves/creates the user's conversation.
    4. Persists the user turn with sequential `message_order`.
    5. Loads up to 20 history items and runs `run_agent()`: Ollama receives the Jarvis system prompt, history, tool schemas, and the user message; tool calls are executed through the registry and fed back until a final answer.
    6. Persists the assistant turn and logs each tool run to `tool_invocations` via a savepoint.
    7. Updates conversation `updated_at` and sets `model_id` when a model is chosen.
  - **Response (200 OK)**:
    ```json
    {
      "success": true,
      "reply": "...",
      "conversation_id": "uuid-string",
      "conversation": { ... },
      "user_message": { ... },
      "assistant_message": { ... },
      "source": "agent",
      "model": "qwen2.5:7b",
      "tool_calls": [ { "name": "get_weather", "arguments": {...}, "output": "...", "status": "succeeded" } ],
      "model_fallback": false,
      "created_conversation": false
    }
    ```

### 5.5 Conversations
- **`POST /conversations`**: Creates a new thread (optional `title`, `model`).
- **`GET /conversations?include_archived=true`**: Lists all threads for the authenticated user ordered by `updated_at DESC`.
- **`GET /conversations/<conversation_id>`**: Returns thread summary and full chronological message list; 404 if the thread belongs to another user.
- **`PATCH /conversations/<conversation_id>`**: Renames thread, toggles archive, or changes `model`.
- **`DELETE /conversations/<conversation_id>`**: Deletes thread and cascades to messages.
- **`POST /conversations/<conversation_id>/archive`**: Archive convenience endpoint.

### 5.6 Profile & Preferences
- **`GET /profile`**: Returns `{ "user_id", "name", "city", "preferences" }` for the authenticated user.
- **`PUT /profile`**: Accepts `{ "name": string, "city": string }`.
- **`GET /preferences`**: Returns `{ "user_id", "preferences": { ... } }`.
- **`PUT /preferences`**: Upserts key-value preferences (e.g. `{ "preferences": { "theme": "dark" } }`).

### 5.7 Voice Wake (local engine)
Both routes require authentication. Full details: [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md).

- **`GET /voice/wake`**
  - Polls the native listener and lazily opens the backend microphone. `?active=false` reports status without starting the mic.
  - One-shot fields `detected`, `command`, and `cancelled` are consumed by the response that returns them.
  - **Response (200 OK)**:
    ```json
    {
      "success": true,
      "data": {
        "enabled": true,
        "available": true,
        "starting": false,
        "detected": false,
        "capturing_command": true,
        "command": null,
        "cancelled": false,
        "last_error": null,
        "engine": "vad_whisper",
        "model": "whisper:base.en"
      }
    }
    ```
- **`POST /voice/wake/stop`**: Immediately stops the listener, closes the system mic, clears pending wake/command state, and returns the status shape. Used on voice-off, logout, and tab close.

The client (`PollingWakeDetector`) consumes `command` directly and sends it through the normal `POST /chat` path with `{ voice: true }`. If the engine is disabled or fails to load, `VoiceSession` falls back to `WebSpeechWakeWordDetector` when the browser supports it.

---

## 6. Persistence & Database Model Schema

The backend maps to the following core entities:

1. **`users`** ([server/models/user.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/user.py)):
   - `user_id` (UUID PK), `name`, `email`, `password_hash`, `city`, `created_at`, `updated_at`.
   - `email` and `password_hash` are added by [dbms/04_auth_identity_migration.sql](file:///Users/poorvanshtonk/Nexa%20AI/dbms/04_auth_identity_migration.sql).
2. **`conversations`** ([server/models/conversation.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/conversation.py)):
   - `conversation_id` (UUID PK), `user_id` (FK to `users`), `model_id` (FK to `ai_models`), `title`, `is_archived`, `created_at`, `updated_at`.
3. **`messages`** ([server/models/message.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/message.py)):
   - `message_id` (UUID PK), `conversation_id` (FK to `conversations`), `message_order` (Integer, 1-indexed), `role` (`user`|`assistant`|`system`|`tool`), `content`, `created_at`.
   - Unique constraint: `(conversation_id, message_order)`.
4. **`user_preferences`** ([server/models/preferences.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/preferences.py)):
   - Composite PK `(user_id, preference_key)`, `preference_value`, `created_at`, `updated_at`.
5. **`ai_models`** ([server/models/ai_model.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/ai_model.py)):
   - `model_id` (UUID PK), `provider`, `model_name`, `model_version`, `configuration` (JSONB), timestamps.
6. **`tool_invocations`** ([server/models/tool_invocation.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/tool_invocation.py)):
   - `invocation_id` (UUID PK), `message_id` (FK), `tool_id` (FK to `tool_integrations`), `status`, `input_payload` (JSONB), `output_text`, `started_at`, `completed_at`.

---

## 7. Current Operational Realities & Limitations

1. **User Identity**:
   - All data routes require a JWT bearer token (`@require_auth`); the token's `sub` claim is the user id.
   - The old default-user fallback and `X-Nexa-User-Id` header were removed. Every repository query is scoped to the authenticated user.
   - `dbms/04_auth_identity_migration.sql` must be applied before registration works (it adds `users.email` and `users.password_hash` to the original schema).
2. **Tool Routing Mechanism**:
   - Primary path: native Ollama function calling through `server/tools/registry.py` and `server/services/agent_service.py`, which can call several tools in one turn and logs runs to `tool_invocations`.
   - `server/router.py` keyword checks remain only as a fallback for models that cannot call tools.
   - The registry's `register_tool()` is the seam for future MCP-discovered tools.
3. **Ollama Execution**:
   - `OLLAMA_MODEL` is the default, but `ollama.list()` discovers installed models into `ai_models`; `GET /models`, `POST /chat` (`model`), and `PATCH /conversations/<id>` (`model`) support per-conversation selection.
4. **Voice**:
   - Shipped: local Silero VAD + faster-whisper wake/command engine ("Hey Nexa"/"Hey Alexa"), two-second follow-up window after spoken replies, browser `SpeechRecognition` fallback for other phrases, `SpeechSynthesis` replies, hands-free switch and wake-phrase selection in Settings, and mic release on stop/logout/tab close.
   - Remaining: true always-on wake without HTTP polling, custom server TTS (ElevenLabs/Coqui), and barge-in/recognition-accuracy tuning.
5. **Still Planned**:
   - Document RAG, proactive scheduler, device/IoT integrations.
   - Tool metadata is returned by `/chat` but is not yet rendered as a distinct UI element.

---

## 8. Voice Pipeline (2026-12)

1. **Wake** — `VoiceSession` prefers the local engine for "Hey Nexa"/"Nexa" and "Hey Alexa"/"Alexa" and creates a `PollingWakeDetector`. It polls `GET /voice/wake` every 400 ms while hands-free is enabled.
2. **Capture** — On the first poll, `server/services/native_wake.py` opens the backend mic (16 kHz, mono, int16, 60 ms blocks). Silero VAD drops silence; candidate utterances are transcribed by faster-whisper `base.en` without wake-word prompting.
3. **Command** — "Hey Nexa/Alexa, <command>" returns wake + command together. A bare wake phrase returns `detected` first; the server listens for a command for two seconds and returns it on a later poll. The client skips the browser mic entirely on this path.
4. **Think** — The transcribed command is sent through the existing `POST /chat` request with `voice: true`. Voice-tagged turns are filtered from the written transcript via `localStorage` IDs.
5. **Speak / follow-up** — The reply is spoken with `SpeechSynthesis`. After speech finishes, a command-only follow-up listener opens; two seconds of silence closes the conversation and returns to wake-word standby.
6. **Fallback** — If the engine is disabled/missing deps, or the phrase is browser-only, `WebSpeechWakeWordDetector` handles wake + command in the same browser recognition session. Safari surfaces a one-tap "activate wake listening" prompt when the browser requires a gesture.

See [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md) for configuration, state machine, API fields, testing, and troubleshooting.

See `docs/JARVIS_CORE_IMPLEMENTATION.md` for the full implementation record.

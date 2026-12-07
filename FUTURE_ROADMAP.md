# Nexa AI: Future Plans & Implementation Roadmap

> Status (2026-12): The four pillars below (auth, user isolation, multi-model, agentic tool calling) are implemented, and Phase 7 voice has shipped its core: a local Silero VAD + faster-whisper "Hey Nexa" engine with browser speech-recognition fallback and browser TTS. See `docs/JARVIS_CORE_IMPLEMENTATION.md` and `docs/NATIVE_WAKE_ENGINE.md` for what shipped and where MCP tools plug in. Remaining: custom/local TTS, always-on wake without polling, RAG, automation, and device integrations.

This document outlines the architectural vision and concrete development roadmap for transforming Nexa AI into an advanced, Jarvis-like personal AI assistant. 

---

## 1. Vision: The Jarvis-Grade Assistant

The objective of future development is to advance Nexa AI from a reactive single-user chat interface into an **autonomous, proactive, and personalized intelligence partner**:

```mermaid
flowchart TD
    subgraph User["User Touchpoints"]
        Web["Web Interface (React 19)"]
        Voice["Voice Interface (STT / TTS)"]
        Mobile["Mobile / Device Companion"]
    end

    subgraph Auth["Identity & Access"]
        JWT["Stateless JWT Authentication"]
        Isolation["Multi-Tenant Data Isolation"]
    end

    subgraph Orchestration["Intelligent Core (Jarvis Engine)"]
        ModelRouter["Dynamic Model Selector (Ollama)"]
        AgentLoop["Agentic Function Calling Loop"]
        Memory["Long-Term Context & Semantic Memory"]
    end

    subgraph Capabilities["Capability Plugins"]
        Tools["Real-Time Tools (Weather, Web, Finance)"]
        Docs["Document Understanding & RAG"]
        Automation["Proactive Scheduler & Tasks"]
        Devices["IoT & Device Integration"]
    end

    User --> Auth
    Auth --> Orchestration
    Orchestration --> Capabilities
```

---

## 2. Immediate Next Phase: Identity + Intelligent Orchestration

The immediate next phase focuses on four interconnected pillars:
1. **User Registration, Login, and Password Security**
2. **User-Isolated Conversations and Settings**
3. **Local Multi-Model Support & Dynamic Selection**
4. **Native AI Tool-Calling Engine (Agentic Loop)**

---

## 3. Pillar-by-Pillar Technical Specifications

### Pillar 1: User Registration, Login & Secure Authentication

#### 1.1 Goals
- Allow users to create accounts, log in, and receive secure authentication tokens.
- Securely store credentials using salted hashes.
- Protect all data routes behind an authentication guard.

#### 1.2 Database Changes
Extend the `users` table with authentication credentials:
```sql
ALTER TABLE users 
ADD COLUMN email TEXT UNIQUE,
ADD COLUMN password_hash TEXT,
ADD CONSTRAINT chk_email_valid CHECK (length(btrim(email)) >= 5 AND email LIKE '%@%');
```

Update [server/models/user.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/user.py):
```python
email: Mapped[Optional[str]] = mapped_column(Text, unique=True, nullable=True)
password_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
```

#### 1.3 New Dependencies
Add to `requirements.txt`:
```txt
bcrypt>=4.2.0
PyJWT>=2.9.0
```

#### 1.4 Authentication Module (`server/utils/auth.py`)
- `hash_password(password: str) -> str`: Uses `bcrypt.hashpw()` with salt.
- `verify_password(password: str, hashed: str) -> bool`: Uses `bcrypt.checkpw()`.
- `create_token(user_id: uuid.UUID, expires_hours: int = 72) -> str`: Generates JWT containing `sub`, `iat`, `exp`.
- `decode_token(token: str) -> Optional[uuid.UUID]`: Validates signature and expiration.
- `@require_auth` decorator:
  - Inspects `Authorization: Bearer <token>`.
  - Verifies token and loads `User` into `flask.g.current_user`.
  - Rejects unauthenticated requests with HTTP 401.

#### 1.5 Endpoints to Introduce
- `POST /auth/register`: `{ "email", "password", "name", "city"?: string }` $\rightarrow$ creates user, returns `{ "token", "user" }`.
- `POST /auth/login`: `{ "email", "password" }` $\rightarrow$ validates password, returns `{ "token", "user" }`.
- `GET /auth/me`: Returns the authenticated user profile.

---

### Pillar 2: Strict Multi-User Scoping & Isolation

#### 2.1 Goals
- Remove all fallback logic to a default global user.
- Ensure all database queries strictly enforce `user_id == g.current_user.user_id`.

#### 2.2 Implementation Blueprint
1. In [server/server.py](file:///Users/poorvanshtonk/Nexa%20AI/server/server.py):
   - Protect `/chat`, `/conversations`, `/profile`, `/preferences` with `@require_auth`.
   - Replace all `_load_default_user()` invocations with `g.current_user`.
2. In [server/repositories/conversation_repository.py](file:///Users/poorvanshtonk/Nexa%20AI/server/repositories/conversation_repository.py):
   - Ensure `get_for_user(conversation_id, user_id)` is always used; prevent IDOR (Insecure Direct Object Reference).
3. In [client/src/api.ts](file:///Users/poorvanshtonk/Nexa%20AI/client/src/api.ts):
   - Attach `Authorization: Bearer ${token}` header from `localStorage`.
   - On HTTP 401, clear stored token and transition UI to login view.

---

### Pillar 3: Multi-Model Local AI Engine

#### 3.1 Goals
- Allow users to use any model installed in their local Ollama environment (e.g. `qwen2.5:7b`, `llama3.1:8b`, `mistral:7b`, `deepseek-r1:8b`).
- Allow selecting the active model per conversation or per user.

#### 3.2 Model Discovery Service (`server/services/model_registry.py`)
- Call `ollama.list()` to detect all locally downloaded models.
- Upsert discovered models into the `ai_models` database table with version, size, and parameter details.
- Provide a `GET /models` endpoint returning available models.

#### 3.3 Dynamic Execution in `ollama_service.py`
Update `generate_reply` to accept an explicit `model_name`:
```python
def generate_reply(
    message: str,
    model_name: Optional[str] = None,
    history_items: Optional[Iterable[dict]] = None
) -> str:
    chosen_model = model_name or OLLAMA_MODEL
    response = ollama.chat(model=chosen_model, messages=messages)
    return response["message"]["content"]
```

#### 3.4 UI Model Selector
- Add a model dropdown component in [Header.tsx](file:///Users/poorvanshtonk/Nexa%20AI/client/src/components/Header.tsx).
- Store preferred model in user preferences or bind it directly to `conversations.model_id`.

---

### Pillar 4: Intelligent Agentic Tool-Calling Engine

#### 4.1 Goals
- Replace static keyword matching in [server/router.py](file:///Users/poorvanshtonk/Nexa%20AI/server/router.py) with **native JSON function calling** supported by Ollama.
- Allow the LLM to autonomously decide when and how to invoke tools with structured arguments.

#### 4.2 Tool Schema Registry (`server/tools/registry.py`)
Define JSON schemas for each tool following the OpenAI / Ollama tool specification:
```python
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get current weather conditions for a city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "City name"}
                },
                "required": ["city"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_datetime",
            "description": "Get current date, day, or time.",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": "Search DuckDuckGo for recent news or live facts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query terms"}
                },
                "required": ["query"]
            }
        }
    }
]
```

#### 4.3 Agentic Loop (`server/services/agent_service.py`)
```mermaid
sequenceDiagram
    autonumber
    actor User as User (Client)
    participant Server as Flask /chat
    participant Ollama as Ollama Model
    participant Engine as Tool Engine
    participant DB as tool_invocations

    User->>Server: "What's the weather in Tokyo and what time is it there?"
    Server->>Ollama: ollama.chat(messages, tools=TOOL_SCHEMAS)
    Ollama-->>Server: tool_calls: [get_weather("Tokyo"), get_datetime()]
    loop For each tool call
        Server->>Engine: Execute Python tool function
        Engine-->>Server: Tool execution result
        Server->>DB: Log invocation to tool_invocations
    end
    Server->>Ollama: ollama.chat(messages + tool_results)
    Ollama-->>Server: Final synthesized Jarvis-style response
    Server-->>User: Response + Tool execution metadata
```

---

## 4. Long-Term Jarvis Roadmap (Phases 7–10)

| Phase | Milestone | Capabilities Delivered |
|---|---|---|
| **Phase 7** | **Voice Interface (STT/TTS)** | **Shipped:** hands-free "Hey Nexa" wake + command capture with local Silero VAD + faster-whisper (`server/services/native_wake.py`), browser speech-recognition fallback, and `SpeechSynthesis` replies. **Remaining:** custom/ElevenLabs or Coqui TTS, always-on wake without polling, richer barge-in. See [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md). |
| **Phase 8** | **Document Intelligence & RAG** | PDF/document file uploads, vector embeddings (ChromaDB/pgvector), semantic search, grounded document citations. |
| **Phase 9** | **Proactive Automation** | Background cron task runner, morning briefing generator, scheduled reminders, notification system. |
| **Phase 10** | **Device & IoT Integration** | Local device pairing, status monitoring, smart home control through standardized tool plugins. |

---

## 5. Developer Action Sequence (Self-Implementation Order)

> Steps 1–7 below were the original build order and are now complete. Phase 7 (voice) has since shipped its core; the next implementation work is Phase 8 (RAG) and the voice follow-ups listed above.

Follow this precise sequence to build the next phase:

1. **Database Migration**: Run the SQL `ALTER TABLE users` script and update [user.py](file:///Users/poorvanshtonk/Nexa%20AI/server/models/user.py).
2. **Auth Service**: Create `server/utils/auth.py` with bcrypt hashing and JWT encoding/decoding.
3. **Auth Endpoints**: Add `/auth/register`, `/auth/login`, and `/auth/me` to [server.py](file:///Users/poorvanshtonk/Nexa%20AI/server/server.py).
4. **Scope Repositories**: Update [conversation_repository.py](file:///Users/poorvanshtonk/Nexa%20AI/server/repositories/conversation_repository.py) to scope every query to `g.current_user.user_id`.
5. **Model Registry**: Build `server/services/model_registry.py` calling `ollama.list()` and expose `GET /models`.
6. **Agent Tool Loop**: Write `server/services/agent_service.py` with `TOOL_SCHEMAS` and connect it into `POST /chat`.
7. **Frontend Auth & Model UI**: Build `AuthModal.tsx` in React, update `api.ts` with bearer tokens, and place the model dropdown in `Header.tsx`.

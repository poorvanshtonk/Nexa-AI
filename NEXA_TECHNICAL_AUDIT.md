# NEXA_TECHNICAL_AUDIT.md

> **Post-audit update (2026-12-08):** This file is a 2026-11 read-only snapshot and is intentionally preserved for historical context. Several findings below have since been addressed: JWT auth/user isolation, PostgreSQL runtime integration, native tool calling, multi-model discovery, and the local Silero VAD + faster-whisper "Hey Nexa" voice engine. Voice entries are annotated as implemented. Current behavior lives in [`CURRENT_SYSTEM_STATE.md`](CURRENT_SYSTEM_STATE.md), [`docs/JARVIS_CORE_IMPLEMENTATION.md`](docs/JARVIS_CORE_IMPLEMENTATION.md), and [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md).

## 1. Executive Summary

- **Audit type:** Read-only technical audit (no application source/config changes, no installs, no destructive DB operations).
- **Inspection basis:** Actual source files inspected (`client/`, `server/`, `dbms/`, root docs/config). Dependency/vendor directories (`node_modules/`, `venv/`, `.venv/`, `__pycache__/`, `.git/`) were not treated as application source.
- **Current state:** Early prototype. Frontend is a React 19 + TypeScript + Vite SPA with local in-memory chat UI and static profile/settings modals. Backend is a minimal Flask API (`POST /chat`) with keyword-based tool routing and Ollama chat generation. Persistence is JSON-file based (`server/memory/history.json`, `server/memory/user_profile.json`) and global/single-user.
- **PostgreSQL status:** Comprehensive normalized schema/design artifacts exist in `dbms/` (`01_normalization.md:1-167`, `02_er_diagram.mmd:1-95`, `03_schema.sql:1-141`), but **no runtime PostgreSQL integration exists in backend code** (no DB driver, connection, ORM, or SQL execution found in `server/`). Schema presence/execution in pgAdmin cannot be inferred as app integration.
- **Architecture style:** Monolithic client + monolithic single-file Flask endpoint + ad-hoc tools + JSON memory. No auth, no multi-user isolation, no conversation entities in backend, no RAG/document/voice/device subsystems.
- **Maturity:** UI and basic tool demos are partially working placeholders/prototypes; core production concerns (security, validation, persistence model, testing, observability, deployment hardening) are largely missing.

## 2. Complete Project Structure

### 2.1 Root Directory Structure

| Path | Type | Purpose / Contents |
|---|---|---|
| `.env` | file | Local environment variables (names only reported; values redacted). Present. `.gitignore:15-19` ignores `.env*`. |
| `.env.example` | file | Environment variable template. `.env.example:1-10`. |
| `.gitignore` | file | Ignores deps/build/env/OS/logs/Python/IDE artifacts. `.gitignore:1-34`. |
| `README.md` | file | Project overview, setup, planned features; partially outdated vs actual code. `README.md:1-261`. |
| `client/` | dir | React + TypeScript + Vite frontend app. |
| `server/` | dir | Flask backend, routing, Ollama service, tools, JSON memory. |
| `dbms/` | dir | PostgreSQL normalization, ER diagram, schema SQL (design artifacts). |
| `public/` | dir | Root-level static SVG assets (`favicon.svg`, `icons.svg`) not referenced by current Vite client. |
| `.git/` | dir | Git metadata (not app source). |
| `.venv/` | dir | Local Python virtual environment artifacts (not app source). |
| `venv/` | dir | Another local Python virtual environment artifacts (not app source). |

### 2.2 Frontend Directory Structure (`client/`)

| Path | Purpose / Contents |
|---|---|
| `client/package.json` | Frontend package manifest, scripts, dependencies. |
| `client/package-lock.json` | npm lockfile. |
| `client/index.html` | SPA HTML entry/mount point. |
| `client/vite.config.ts` | Vite config (React plugin only). |
| `client/tsconfig.json`, `client/tsconfig.app.json`, `client/tsconfig.node.json` | TypeScript project configs (strict). |
| `client/eslint.config.js` | ESLint flat config (JS/TS/React hooks/refresh). |
| `client/.gitignore` | Client-specific ignores. |
| `client/src/main.tsx` | React bootstrap entry. |
| `client/src/App.tsx` | Top-level app state/orchestration and API call. |
| `client/src/components/*.tsx` | UI components (chat, sidebar, header, modals, typing indicator). |
| `client/src/types/message.ts` | Message type definition. |
| `client/src/styles/*.css` | Component/page styles. |
| `client/src/ModernUI.css`, `client/src/index.css`, `client/src/App.css` | Global/layout/legacy-ish styles. |
| `client/src/assets/*` | Static assets (hero/react/vite SVG/PNG). |
| `client/node_modules/` | Installed frontend dependencies (not app source). |
| `client/dist/` (if present later) | Build output target (ignored by git/client ignore patterns). |

### 2.3 Backend Directory Structure (`server/`)

| Path | Purpose / Contents |
|---|---|
| `server/server.py` | Flask app, CORS, `/chat` POST endpoint, request flow. |
| `server/config.py` | Env loading and runtime config/constants. |
| `server/router.py` | Keyword-based tool routing and model-name response shortcut. |
| `server/services/ollama_service.py` | Ollama chat invocation and prompt assembly. |
| `server/memory/conversation.py` | JSON chat history load/append/read-last-20. |
| `server/memory/profile_memory.py` | JSON profile load/save-name helpers (not integrated). |
| `server/memory/history.json` | Persisted global chat history data file. |
| `server/memory/user_profile.json` | Persisted profile data file. |
| `server/models/message.py` | Empty placeholder module. |
| `server/tools/datetime_tool.py` | Time/date keyword tool. |
| `server/tools/weather_tool.py` | OpenWeatherMap API tool with debug logging. |
| `server/tools/search_tool.py` | DuckDuckGo news search tool (`ddgs`). |
| `server/tools/system_tool.py` | Empty placeholder module. |
| `server/__pycache__/`, `server/**/__pycache__/` | Bytecode caches (not app source). |

### 2.4 DBMS Directory Structure (`dbms/`)

| Path | Purpose / Contents |
|---|---|
| `dbms/01_normalization.md` | Proposed normalization narrative (UNF→3NF), assumptions, scope/limitations. |
| `dbms/02_er_diagram.mmd` | Mermaid ER diagram for proposed PostgreSQL schema. |
| `dbms/03_schema.sql` | PostgreSQL DDL (tables, constraints, indexes, trigger function/triggers, comments). |

### 2.5 Configuration Files

| File | Purpose | Key observations |
|---|---|---|
| `.gitignore` | Repo ignore rules | Ignores env files, venvs, node_modules, build outputs, pycache, IDE/OS files. `.gitignore:1-34`. |
| `client/.gitignore` | Client ignore rules | Logs, node_modules, dist, editor files. `client/.gitignore:1-25`. |
| `client/vite.config.ts` | Vite build/dev config | Minimal config with React plugin only; no proxy/server base config. `client/vite.config.ts:1-6`. |
| `client/tsconfig*.json` | TypeScript compiler settings | Strict mode, bundler resolution, React JSX, no emit. `client/tsconfig.app.json:2-25`. |
| `client/eslint.config.js` | Linting config | Recommended JS/TS/React hooks/refresh rules, ignores `dist`. `client/eslint.config.js:1-23`. |
| `client/package.json` | Frontend deps/scripts | Scripts: `dev/build/lint/preview`; React/MUI deps present. `client/package.json:1-32`. |
| `.env.example` | Env template | Declares `OLLAMA_MODEL`, `PORT`, `WEATHER_API_KEY`. `.env.example:4-10`. |
| `dbms/03_schema.sql` | DB schema as code | Transactional DDL for future DB-backed version. `dbms/03_schema.sql:5,141`. |

### 2.6 Environment Files (Variable Names Only, No Values)

| File | Status | Variable names observed |
|---|---|---|
| `.env.example` | Present (template) | `OLLAMA_MODEL`, `PORT`, `WEATHER_API_KEY` (`.env.example:4-10`) |
| `.env` | Present (local file) | `OLLAMA_MODEL`, `PORT`, `WEATHER_API_KEY` (values intentionally not reported) |
| `client` env usage in code | Referenced | `VITE_API_URL` used in frontend with fallback (`client/src/App.tsx:12`) but no `client/.env*` file inspected/present in source tree |

### 2.7 Dependencies and Package Managers

#### Frontend (`client/package.json`)
- **Package manager:** npm (evidenced by `client/package-lock.json`).
- **Runtime deps:** `react`, `react-dom`, `@mui/material`, `@mui/icons-material`, `@emotion/react`, `@emotion/styled` (`client/package.json:12-18`).
- **Dev deps:** `vite`, `@vitejs/plugin-react`, `typescript`, `typescript-eslint`, `eslint`, React lint plugins, type packages (`client/package.json:20-31`).
- **Scripts:** `dev`, `build` (`tsc -b && vite build`), `lint`, `preview` (`client/package.json:6-10`).

#### Backend (Python)
- **No dependency manifest found** in repo source (`requirements.txt`, `pyproject.toml`, `Pipfile`, `setup.cfg/py` not found outside ignored env dirs).
- **Imports observed in source:** `flask`, `flask_cors`, `python-dotenv` (`dotenv`), `ollama`, `requests`, `ddgs` (`server/server.py:1-2`, `server/config.py:3`, `server/services/ollama_service.py:1`, `server/tools/weather_tool.py:1`, `server/tools/search_tool.py:1`).
- **Standard library used:** `os`, `pathlib`, `json`, `datetime` (`server/config.py:1-2`, `server/memory/conversation.py:1-3`, `server/tools/datetime_tool.py:1`).
- **Not found in backend source:** PostgreSQL drivers/ORMs (e.g. `psycopg`, `asyncpg`, `SQLAlchemy`) — no DB integration evidence.

#### Database
- **DB engine target:** PostgreSQL 13+ per schema header (`dbms/03_schema.sql:2`).
- **No migration/tooling config found** (Alembic/Flyway/etc. absent).

### 2.8 Important Assets and Documentation

| File | Purpose |
|---|---|
| `README.md` | High-level project description/setup/plans; some claims outdated (see audit notes). |
| `client/index.html` | Browser entry document (`title: ai-chatbot`). |
| `client/src/assets/*` | UI/static images/icons. |
| `public/favicon.svg`, `public/icons.svg` | Additional root-level SVG assets (current client references `/favicon.svg` in `client/index.html:5`; root `public/` usage by Vite app not established). |
| `dbms/01_normalization.md`, `dbms/02_er_diagram.mmd`, `dbms/03_schema.sql` | Core DB design documentation and DDL for future integration. |

## 3. Important File-by-File Explanations

> Focus on important application/config/docs files. Vendor dirs (`node_modules`, `venv`, `.venv`, `__pycache__`) omitted from per-file inventory.

| File | Purpose | Major contents (functions/classes/components) | Key dependencies / dependents |
|---|---|---|---|
| `.env.example` (`.env.example:1-10`) | Env var template | Names: `OLLAMA_MODEL`, `PORT`, `WEATHER_API_KEY` | Used as setup reference; `server/config.py:7-11,28` reads same names from `.env` |
| `.env` | Local env config | Same variable names as example (values redacted) | Loaded by `server/config.py:7-8` |
| `.gitignore` (`.gitignore:1-34`) | Repo ignore policy | Ignores deps/build/env/logs/pycache/IDE | Protects secrets/artifacts from commit |
| `README.md` (`README.md:1-261`) | Project docs/setup/vision | Feature list, stack, run instructions, endpoints, plans | Some outdated/inaccurate statements vs code (e.g. endpoint behavior, deps) |
| `client/package.json` (`client/package.json:1-32`) | Frontend manifest | Scripts (`dev/build/lint/preview`), deps/devDeps | Used by npm/Vite/TS/ESLint tooling |
| `client/index.html` (`client/index.html:1-13`) | SPA shell | Root `#root`, module script to `/src/main.tsx` | Loaded by Vite; mounts React app |
| `client/vite.config.ts` (`client/vite.config.ts:1-6`) | Vite config | `defineConfig` with `react()` plugin | Used by Vite dev/build/preview |
| `client/tsconfig.json` (`client/tsconfig.json:1`) | TS project refs | References app/node configs | TS tooling entry |
| `client/tsconfig.app.json` (`client/tsconfig.app.json:1-28`) | App TS config | Strict compiler options, React JSX, includes `src` | `tsc -b` / editor |
| `client/tsconfig.node.json` (`client/tsconfig.node.json:1-26`) | Node/Vite TS config | Includes `vite.config.ts` | `tsc -b` / editor |
| `client/eslint.config.js` (`client/eslint.config.js:1-23`) | ESLint config | Flat config with TS/React hooks/refresh presets | `npm run lint` |
| `client/src/main.tsx` (`client/src/main.tsx:1-10`) | Frontend bootstrap | Renders `<App />` in `StrictMode` into `#root` | Imports `App.tsx`, `index.css`; depends on DOM root in `index.html:9` |
| `client/src/App.tsx` (`client/src/App.tsx:1-142`) | Main UI orchestration/state | `App` component, state (`messages`, typing, error, sidebar, modals, theme, chat history), `appendMessage`, `sendMessage`, effects for chat-history sync | Imports components/types/styles; calls backend `POST ${API_BASE_URL}/chat` (`:12,75-79`) |
| `client/src/types/message.ts` (`client/src/types/message.ts:1-6`) | Shared message type | `Message { id, sender: "user"|"nexa", text, timestamp }` | Used by `App.tsx`, `ChatWindow.tsx`, `Sidebar.tsx`, `ChatMessage` props contract |
| `client/src/components/ChatWindow.tsx` (`client/src/components/ChatWindow.tsx:1-73`) | Chat transcript rendering | `ChatWindow` component, auto-scroll `useEffect`, empty state, message list, typing indicator | Uses `ChatMessage`, `TypingIndicator`, `Message`; rendered by `App.tsx` |
| `client/src/components/ChatInput.tsx` (`client/src/components/ChatInput.tsx:1-85`) | Message composer | `ChatInput` component, local input state, submit and Enter handling | Calls `onSend` prop from `App.tsx`; renders send button |
| `client/src/components/ChatMessage.tsx` (`client/src/components/ChatMessage.tsx:1-55`) | Single message UI | `ChatMessage` component with avatar/body/timestamp; debug console logs | Used by `ChatWindow.tsx` |
| `client/src/components/TypingIndicator.tsx` (`client/src/components/TypingIndicator.tsx:1-17`) | Typing state UI | Stateless indicator component | Used by `ChatWindow.tsx` when `isTyping` |
| `client/src/components/Header.tsx` (`client/src/components/Header.tsx:1-39`) | Top header/status | `Header` component (menu button, title, ready/responding, count) | Rendered by `App.tsx`; controls sidebar toggle callback |
| `client/src/components/Sidebar.tsx` (`client/src/components/Sidebar.tsx:1-196`) | Navigation/chat history UI | `Sidebar` component, search/filter, chat selection/delete menu, profile/settings/new-chat actions | Receives callbacks/state from `App.tsx`; local menu state/effects |
| `client/src/components/ProfileModal.tsx` (`client/src/components/ProfileModal.tsx:1-83`) | Profile modal UI | Local editable profile state, form submit saves to local component state only | Opened from `App.tsx`; no backend/profile_memory integration |
| `client/src/components/SettingsModal.tsx` (`client/src/components/SettingsModal.tsx:1-86`) | Settings modal UI | Theme toggle button, static selects/buttons, upgrade card | Theme toggle wired to `App.tsx`; other controls not functionally wired |
| `client/src/styles/*.css`, `client/src/ModernUI.css`, `client/src/index.css`, `client/src/App.css` | Styling | Layout/theme/component styles and some legacy panel/composer styles (`App.css`) | Imported by components/app; some selectors may be unused in current component tree |
| `client/src/assets/*` | Static assets | Images/SVGs (`hero.png`, `react.svg`, `vite.svg`) | Not referenced by inspected components except potential external/manual use |
| `server/config.py` (`server/config.py:1-28`) | Backend config/env loading | Loads root `.env`, exports `OLLAMA_MODEL`, `PORT`, `SYSTEM_PROMPT`, `WEATHER_API_KEY` | Imported by `server.py`, `router.py`, `ollama_service.py`, `weather_tool.py` |
| `server/server.py` (`server/server.py:1-67`) | Flask API entrypoint | `Flask` app, CORS, `POST /chat` handler, `app.run` | Imports config/router/service/memory; primary backend runtime entry |
| `server/router.py` (`server/router.py:1-32`) | Tool/intent routing | `route_message(message)` keyword dispatch order: weather → datetime → search → model-name fallback | Uses tools and `OLLAMA_MODEL`; called by `server.py:29` |
| `server/services/ollama_service.py` (`server/services/ollama_service.py:1-38`) | LLM reply generation | Local `SYSTEM_PROMPT`, `generate_reply(message)` builds message list with history and calls `ollama.chat` | Uses `config.OLLAMA_MODEL`, `memory.conversation.get_history`; called by `server.py:47` |
| `server/memory/conversation.py` (`server/memory/conversation.py:1-33`) | Global JSON chat persistence | `load_history`, module-level `messages`, `add_message`, `get_history` (last 20) | Reads/writes `history.json`; used by `server.py`, `ollama_service.py` |
| `server/memory/profile_memory.py` (`server/memory/profile_memory.py:1-29`) | Profile JSON helpers | `load_profile`, `save_name` | Reads/writes `user_profile.json`; **not imported/used by current backend flow** |
| `server/memory/history.json` | Persisted chat data | Array of `{role, content}` entries (global history) | Mutated/read by `conversation.py`; evidence of prior tool/error/user exchanges |
| `server/memory/user_profile.json` | Persisted profile data | Default empty profile fields (`name`, `city`, `preferences`, `devices`) | Intended for `profile_memory.py`; not wired to API/UI |
| `server/models/message.py` | Placeholder | Empty file | No runtime role found |
| `server/tools/datetime_tool.py` (`server/tools/datetime_tool.py:1-41`) | Date/time tool | `get_datetime_response(message)` keyword match + formatted `datetime.now()` strings | Called by `router.py:15` |
| `server/tools/weather_tool.py` (`server/tools/weather_tool.py:1-91`) | Weather tool | `get_weather_response(message)` keyword/city parsing, OpenWeatherMap request, debug prints, error handling | Uses `requests`, `WEATHER_API_KEY`; called by `router.py:10` |
| `server/tools/search_tool.py` (`server/tools/search_tool.py:1-76`) | News/search tool | `get_search_response(message)` trigger match, query rewrite, DDGS news query, result formatting | Uses `ddgs.DDGS`; called by `router.py:20` |
| `server/tools/system_tool.py` | Placeholder | Empty file | Not imported by router/server |
| `dbms/01_normalization.md` (`dbms/01_normalization.md:1-167`) | DB design rationale | Entities, FDs, UNF→3NF progression, final logical schema, anomalies/scope | Aligns with `03_schema.sql` and `02_er_diagram.mmd` (proposed only) |
| `dbms/02_er_diagram.mmd` (`dbms/02_er_diagram.mmd:1-95`) | ER diagram (Mermaid) | Entities/relationships/attributes for proposed schema | Design artifact; not consumed by app code |
| `dbms/03_schema.sql` (`dbms/03_schema.sql:1-141`) | PostgreSQL DDL | Tables, FKs, checks, uniques, indexes, trigger function/triggers, comments | Proposed DB backend schema; not executed/connected by current backend |
| `public/favicon.svg`, `public/icons.svg` | Root static SVG assets | Icon/symbol definitions | May be legacy/template assets; current client HTML lives in `client/index.html` |

## 4. Frontend Audit (`client/`)

### 4.1 Stack, Entry Points, and Configuration

- **React version:** `react@^19.2.4`, `react-dom@^19.2.4` (`client/package.json:16-17`).
- **TypeScript version:** `~5.9.3` (`client/package.json:30`), strict mode enabled (`client/tsconfig.app.json:20`).
- **Vite version/config:** `vite@^8.0.1`, React plugin only (`client/package.json:31`, `client/vite.config.ts:1-6`). No dev proxy configured; frontend calls backend via absolute URL.
- **UI libraries:** MUI core/icons and Emotion are installed (`client/package.json:12-15`) and MUI icons are used in UI components (`client/src/components/Header.tsx:2`, `client/src/components/Sidebar.tsx:2-10`, `client/src/components/ChatInput.tsx:3`). No MUI theme/provider/custom component system evident.
- **Main entry points:** `client/index.html:9-11` mounts `#root` and loads `/src/main.tsx`; `client/src/main.tsx:1-10` renders `App` in `StrictMode`.

### 4.2 Components, Pages, Modals, Layouts, Routing

| Item | File(s) | Responsibility | Status |
|---|---|---|---|
| App shell / orchestration | `client/src/App.tsx:14-138` | Global UI state, chat send flow, modal/sidebar toggles, theme toggle, chat history state sync | **PARTIALLY WORKING** (UI logic present; backend-dependent behavior and persistence incomplete) |
| Header | `client/src/components/Header.tsx:12-38` | Title/subtitle, menu toggle, typing/ready status, message count | **WORKING** (UI/state display) |
| Sidebar | `client/src/components/Sidebar.tsx:26-195` | New chat, search/filter, chat history list/select/delete, open settings/profile | **PARTIALLY WORKING** (local-only history/actions; share/archive no-op) |
| ChatWindow | `client/src/components/ChatWindow.tsx:12-72` | Empty hero state, render messages, auto-scroll, typing indicator | **WORKING** (render/scroll behavior implemented) |
| ChatMessage | `client/src/components/ChatMessage.tsx:11-54` | Render single message bubble/avatar/timestamp | **WORKING** (render) |
| ChatInput | `client/src/components/ChatInput.tsx:12-84` | Controlled textarea, submit/Enter send, disabled state, hint | **WORKING** (input/send UX) |
| TypingIndicator | `client/src/components/TypingIndicator.tsx:4-16` | "Nexa is typing..." indicator | **WORKING** (UI) |
| ProfileModal | `client/src/components/ProfileModal.tsx:7-82` | Local profile view/edit form and save to local component state | **PLACEHOLDER / PARTIALLY WORKING** (no API/storage integration) |
| SettingsModal | `client/src/components/SettingsModal.tsx:9-85` | Theme toggle + static personalization/help/upgrade controls | **PLACEHOLDER / PARTIALLY WORKING** (theme works; others static/no-op) |
| Pages/routing | N/A | No router dependency/config/routes found | **NOT IMPLEMENTED** |

### 4.3 State Management, API Communication, Chat/History/Profile/Settings/Theme

- **State management:** Local React `useState`/`useEffect`/`useRef` only (`client/src/App.tsx:1,15-24,35-55`, `client/src/components/Sidebar.tsx:1,35-71`). No Redux/Zustand/Context store.
- **API communication:** `fetch` POST to `${API_BASE_URL}/chat` with JSON `{ message }` and expects `{ reply }` (`client/src/App.tsx:12,75-83`). No request timeout/abort, no retries, no auth headers, no centralized API client.
- **Chat functionality:** User message appended optimistically, typing flag set, backend reply appended as `nexa` message or fallback error message (`client/src/App.tsx:57-91`). **Status:** PARTIALLY WORKING (depends on backend availability/model/tools).
- **Conversation history handling (frontend):** Sidebar chat history stored in React state and updated from current `messages`; selecting/deleting chats manipulates local state only (`client/src/App.tsx:20-23,35-49,101-120`). **Not persisted across reloads** and not synced with backend history format. **Status:** PARTIALLY WORKING / PLACEHOLDER.
- **Profile functionality:** Profile modal uses hardcoded initial values and local form state; `handleSave` only exits edit mode (`client/src/components/ProfileModal.tsx:8-19`). No API calls to backend/profile memory. **Status:** PLACEHOLDER.
- **Settings functionality:** Theme toggle functional; font size/language/docs/feedback/upgrade controls are static UI elements without handlers/persistence (`client/src/components/SettingsModal.tsx:40-83`). **Status:** PARTIALLY WORKING (theme) / PLACEHOLDER (others).
- **Theme management:** `theme` state toggles `dark`/`light` and applies class on root (`client/src/App.tsx:25-27,94`, `client/src/ModernUI.css:1-39,42-49`).
- **Error handling:** Catches fetch/response errors, sets toast and appends fallback assistant message (`client/src/App.tsx:82-88,133`). No granular error types/retry UX.
- **Responsive design:** Media queries for layout/sidebar/header/chat/input present (`client/src/ModernUI.css:142-156`, `client/src/styles/Sidebar.css:280-304`, `client/src/styles/Header.css:92-112`, `client/src/styles/ChatWindow.css:76-81`, `client/src/styles/ChatInput.css:95-103`). **Status:** PARTIALLY WORKING (implemented in CSS; not runtime-tested in this audit).

### 4.4 Frontend Feature Classification

| Feature | Classification | Evidence / Notes |
|---|---|---|
| React SPA bootstrap and shell | WORKING | `client/index.html:9-11`, `client/src/main.tsx:6-10`, `client/src/App.tsx:94-138` |
| Chat message send/receive loop | PARTIALLY WORKING | Implemented UI+fetch path (`client/src/App.tsx:71-91`), but depends on backend and lacks robust error/timeout handling |
| Chat transcript rendering + auto-scroll | WORKING | `client/src/components/ChatWindow.tsx:18-71` |
| Typing indicator/status | WORKING | `client/src/App.tsx:73,89,129`, `client/src/components/Header.tsx:31-34`, `client/src/components/TypingIndicator.tsx:4-16` |
| Multi-chat sidebar history (session-local) | PARTIALLY WORKING | Local state management/select/delete/search (`client/src/App.tsx:20-23,35-49,101-120`, `client/src/components/Sidebar.tsx:35-71,90-136`) |
| Conversation persistence (reload/backend sync) | NOT IMPLEMENTED | No localStorage/API sync; backend history not fetched into UI |
| Profile view/edit persistence | PLACEHOLDER | Local-only modal state (`client/src/components/ProfileModal.tsx:8-19,35-76`) |
| Settings personalization controls (font/language/docs/feedback/upgrade) | PLACEHOLDER | UI present but no functional wiring/persistence (`client/src/components/SettingsModal.tsx:40-83`) |
| Theme toggle | WORKING | State/class toggle and themed CSS vars (`client/src/App.tsx:25-27,94`, `client/src/ModernUI.css:22-39`) |
| Routing/navigation pages | NOT IMPLEMENTED | No router library/config/routes |
| API client abstraction | NOT IMPLEMENTED | Inline `fetch` in `App.tsx` only (`client/src/App.tsx:75-79`) |
| Frontend auth/user identity | NOT IMPLEMENTED | No login/session/token handling |
| Accessibility/error resilience polish | PARTIALLY WORKING | Some aria labels/roles exist (`client/src/App.tsx:128,133`, components), but incomplete validation/feedback semantics |

### 4.5 Frontend Bugs and Architectural Weaknesses

- **Debug logging in production UI paths:** Multiple `console.log` statements in chat components/input (`client/src/components/ChatWindow.tsx:20`, `client/src/components/ChatMessage.tsx:17-21,39,47`, `client/src/components/ChatInput.tsx:22,35,69`).
- **Potential message ID collisions:** IDs generated with `Date.now()` in app and chat-history entries (`client/src/App.tsx:39,59,107`), which can collide in fast sequences/multiple tabs.
- **Chat history sync effect can create duplicate/ambiguous behavior:** New chat creation occurs in effect when `currentChatId === null` and `messages.length > 0` (`client/src/App.tsx:35-44`), tightly coupling state transitions to render timing.
- **No fetch timeout/cancellation:** `sendMessage` awaits fetch indefinitely and has no `AbortController` (`client/src/App.tsx:75-91`).
- **Backend contract assumptions not validated:** Assumes JSON body and `reply` field shape; non-JSON/error payload handling may be brittle (`client/src/App.tsx:80-83`).
- **No persistence/hydration:** Sidebar history and active conversation lost on refresh; backend JSON history is not surfaced.
- **Profile/settings mostly non-functional:** UI implies capabilities (edit profile, font/language/docs/feedback/upgrade) without data flow or persistence (`client/src/components/ProfileModal.tsx:17-19`, `client/src/components/SettingsModal.tsx:40-83`).
- **Hardcoded backend URL fallback:** Defaults to `http://localhost:8000` (`client/src/App.tsx:12`), which may break non-local deployments/CORS contexts.
- **Asset/style duplication/possible dead code:** `client/src/App.css` contains alternate chat/composer styles not used by current component class structure; `client/src/ModernUI.css` and component CSS overlap responsibilities.

## 5. Backend Audit (`server/`)

### 5.1 Flask Initialization, Endpoints, Request/Response, Validation, CORS, Env Handling

- **Flask initialization:** `Flask(__name__)` at `server/server.py:13`; app started via `app.run(host="0.0.0.0", port=PORT, debug=True)` at `server/server.py:61-67`.
- **CORS:** `CORS(app)` with default permissive settings (no origin/method/header restrictions) at `server/server.py:14`.
- **Environment variable handling:** `server/config.py:7-11,28` loads root `.env` via explicit path and reads `OLLAMA_MODEL`, `PORT`, `WEATHER_API_KEY` with defaults/fallbacks. `server/server.py` uses `PORT`; `router.py` and `ollama_service.py` use `OLLAMA_MODEL`; `weather_tool.py` uses `WEATHER_API_KEY`.
- **API endpoints:**
  - `POST /chat` (`server/server.py:17-58`): only defined route.
  - **Request format:** JSON body, expects `message` string (`server/server.py:20-22`).
  - **Validation:** Empty/whitespace-only message rejected with HTTP 400 and `{ "reply": "Message cannot be empty." }` (`server/server.py:24-27`). No type checking, length limits, schema validation, or malformed JSON handling.
  - **Response format:** JSON `{ "reply": <string> }` for both tool and LLM paths (`server/server.py:38-40,56-58`).
  - **Error handling:** No try/except around routing, memory writes, or Ollama call; exceptions will bubble to Flask (debug mode enabled).
- **Missing documented endpoints:** `GET /` and `GET /chat` mentioned in `README.md` are **not implemented** in `server/server.py`.

### 5.2 Ollama Integration, Prompting, History, Tool Routing, Memory

- **Ollama integration:** `server/services/ollama_service.py:1,33-36` imports `ollama` and calls `ollama.chat(model=OLLAMA_MODEL, messages=messages)`, returning `response["message"]["content"]` (`:38`).
- **System prompt/model config:** `OLLAMA_MODEL` from env/default in `server/config.py:10`; `SYSTEM_PROMPT` defined in both `server/config.py:13-26` and `server/services/ollama_service.py:7-12` (duplicate, service uses its own local prompt at `:20`).
- **Conversation history passed to model:** `generate_reply` prepends system prompt, extends with `get_history()` (last 20 from JSON memory), appends current user message (`server/services/ollama_service.py:17-31`, `server/memory/conversation.py:31-33`).
- **Tool routing/execution:** Keyword-based, synchronous, first-match short-circuit in `server/router.py:8-31` (weather → datetime → search → "current model" text match → `None` for LLM). Not LLM tool-calling/function-calling.
- **Conversation memory:** Global JSON list append/load in `server/memory/conversation.py:6,17-28`; last 20 returned (`:33`). No user/session/conversation IDs.
- **Profile memory:** Helpers exist in `server/memory/profile_memory.py:8-29` for `user_profile.json` load and `save_name`, but **not used** by routes/router/services/tools.

### 5.3 Backend Models, Services, Utilities, Module Dependencies

| Module | Major functions/classes | Purpose | Dependencies | Dependents / status |
|---|---|---|---|---|
| `server/server.py` | `chat()` route, app bootstrap (`server/server.py:17-58,61-67`) | HTTP entrypoint and orchestration | `flask`, `flask_cors`, `config.PORT`, `router.route_message`, `services.ollama_service.generate_reply`, `memory.conversation.add_message` | Runtime entrypoint |
| `server/config.py` | module-level config/constants (`:10-28`) | Env loading and config values | `os`, `pathlib`, `dotenv` | Used by server/router/ollama_service/weather_tool |
| `server/router.py` | `route_message(message)` (`:8-32`) | Deterministic keyword routing | datetime/weather/search tools, `config.OLLAMA_MODEL` | Used by `server.py` |
| `server/services/ollama_service.py` | `generate_reply(message)` (`:15-38`) | LLM response generation | `ollama`, config, conversation memory | Used by `server.py` |
| `server/memory/conversation.py` | `load_history`, `add_message`, `get_history` (`:8-33`) | JSON conversation persistence (global) | `json`, `os`, `pathlib` | Used by server and ollama service |
| `server/memory/profile_memory.py` | `load_profile`, `save_name` (`:8-29`) | Profile JSON persistence helpers | `json`, `os`, `pathlib` | **Unused** in current backend flow |
| `server/models/message.py` | (none) | Placeholder for future message model | None | **Unused** |
| `server/tools/datetime_tool.py` | `get_datetime_response(message)` (`:3-41`) | Local time/date responses | `datetime` | Used by router |
| `server/tools/weather_tool.py` | `get_weather_response(message)` (`:5-91`) | OpenWeatherMap lookup/formatting | `requests`, `config.WEATHER_API_KEY` | Used by router |
| `server/tools/search_tool.py` | `get_search_response(message)` (`:4-76`) | DDGS news search/formatting | `ddgs.DDGS` | Used by router |
| `server/tools/system_tool.py` | (none) | Placeholder | None | **Unused** |

### 5.4 Complete Request Lifecycle (Actual Current Flow)

`React → Flask → Router → AI Model / Tool → Response → React`

1. **React UI submit:** `ChatInput` invokes `onSend` (`client/src/components/ChatInput.tsx:18-27,31-39`) → `App.sendMessage` appends user message and sets typing (`client/src/App.tsx:71-74`).
2. **HTTP request:** Frontend `fetch` `POST ${API_BASE_URL}/chat` with JSON `{message}` (`client/src/App.tsx:12,75-79`).
3. **Flask receive/validate:** `server/server.py:17-27` parses JSON, strips message, rejects empty with 400.
4. **Router/tool attempt:** `route_message(message)` called (`server/server.py:29`, `server/router.py:8-31`) in order: weather, datetime, search, "current model" string match.
5. **Tool path (if matched):** Tool returns string → server appends **assistant-only** message to JSON history and returns `{reply: tool_response}` (`server/server.py:31-40`, `server/memory/conversation.py:20-28`). **User message is not persisted on this path.**
6. **LLM path (if no tool match):** Server appends user message, calls `generate_reply`, appends assistant reply, returns `{reply}` (`server/server.py:42-58`).
7. **Ollama generation:** Service builds `[system] + last 20 history + current user` and calls `ollama.chat` (`server/services/ollama_service.py:17-38`).
8. **React render:** Frontend parses response, appends Nexa message or fallback error message, clears typing (`client/src/App.tsx:80-90`).

### 5.5 Backend Bugs, Gaps, and Improvement Opportunities

- **Tool-path history inconsistency:** User input is not stored when a tool response is returned (`server/server.py:29-40`), but user is stored in LLM path (`:42-45`). This skews conversation memory/context.
- **No `GET /` or `GET /chat` endpoints:** README documents them (`README.md:178-213`) but code does not implement them.
- **Global shared memory:** Single `history.json` and in-memory list shared across all callers/process state (`server/memory/conversation.py:17,22,33`) — no per-user/session separation.
- **No robust request/error handling:** `request.get_json()` may be `None`/invalid type (`server/server.py:20-22`), and tool/LLM/memory exceptions are uncaught.
- **`debug=True` and `0.0.0.0` bind in entrypoint:** Development-unsafe defaults if used as-is (`server/server.py:64-66`).
- **Permissive CORS defaults:** `CORS(app)` without restrictions (`server/server.py:14`).
- **Duplicate/unused config:** `SYSTEM_PROMPT` duplicated in config and service; service ignores config prompt (`server/config.py:13-26`, `server/services/ollama_service.py:7-12,20`).
- **Unused modules/data paths:** `server/models/message.py`, `server/tools/system_tool.py`, `server/memory/profile_memory.py`, `server/memory/user_profile.json` not integrated into runtime API flow.
- **Missing dependency manifest:** Backend imports third-party packages but repo lacks `requirements.txt`/`pyproject.toml` for reproducible setup.
- **No auth, rate limiting, logging framework, or schema validation.**

## 6. AI Engine and Tools

### 6.1 Ollama Integration (Actual Implementation)

- **Configured model:** `OLLAMA_MODEL` from env, default `qwen2.5:7b` (`server/config.py:10`); `.env.example` also shows `qwen2.5:7b` (`.env.example:5`).
- **How prompts are constructed:** `server/services/ollama_service.py:17-31` creates `messages` with one system message (`"You are Nexa AI... Friendly..."` at `:7-12`), appends prior history entries from `get_history()` (`:24-26`), then appends current user message (`:28-31`).
- **How conversation history is passed:** Last 20 stored messages from `server/memory/conversation.py:33` are injected into every LLM call. History is global and role/content-only.
- **Tool calling implementation:** **Keyword-based routing only** in `server/router.py:8-31`; no Ollama tool/function calling API usage, no tool schemas, no model-driven tool selection.
- **Context maintenance between requests:** Partial. JSON history persists on disk and is reused (`server/memory/conversation.py:17-33`), but (a) tool-path user turns are omitted (`server/server.py:31-40`), (b) only last 20 messages sent to model, (c) no conversation IDs/users/sessions, (d) frontend chat threads are separate local UI state not aligned with backend.
- **Current limitations:** No streaming, no token/context budgeting beyond last-20 slice, no retrieval augmentation, no citations/tool traces, no safety/guardrail orchestration, no fallback if Ollama unavailable except unhandled exception.

### 6.2 Tool Audit (Per Tool)

| Tool | Filename | Purpose | Trigger conditions | Input requirements | External APIs/packages | Output format | Error handling | Current operational status |
|---|---|---|---|---|---|---|---|---|
| Weather | `server/tools/weather_tool.py` | Fetch and format current weather for a city via OpenWeatherMap | Any message containing `weather`, `temperature`, or `forecast` (`:16-23`) | Needs city parsed after word `in` (`:28-42`); `WEATHER_API_KEY` required for API success | `requests`, OpenWeatherMap endpoint `https://api.openweathermap.org/data/2.5/weather` (`:46-55`) | String: "Please specify a city." / weather summary / error message | Handles missing city, non-200 API response, connection/timeout/generic exceptions (`:41-42,63-66,81-91`); prints debug info including partial key and full API response (`:10-12,53,57,61,65,72,82,86,90`) | **PARTIALLY WORKING** (code path implemented; depends on valid API key/network; debug logging/security concerns) |
| Date/Time | `server/tools/datetime_tool.py` | Return current local time or date/day | Time keywords: `time`, `current time`, `what time`; Date keywords: `date`, `today date`, `what day is it`, `today`, `current date` (`:7-39`) | Free-text message; uses server local clock | `datetime` stdlib only | String: `Current time: ...` or `Today is ...` | No explicit exception handling; no timezone awareness/config | **WORKING (basic/local behavior)** based on implementation |
| Search/News | `server/tools/search_tool.py` | Fetch recent news snippets via DuckDuckGo search wrapper | Any message containing `latest`, `news`, `recent`, `current`, `update` (`:8-20`) | Free-text query; code rewrites query and appends `news 2026` (`:22-30`) | `ddgs` package (`DDGS`, `ddgs.news`) | String: formatted top results / "No recent news found." / `Search failed: ...` | Catches generic exceptions and returns error string (`:74-76`); no timeout/retry/result schema validation | **PARTIALLY WORKING** (implementation present; depends on third-party package/service behavior and trigger/query quality) |
| System info | `server/tools/system_tool.py` | Placeholder for system information tool | Not routed (module empty) | N/A | N/A | N/A | N/A | **NOT IMPLEMENTED** |

### 6.3 Tool Routing Behavior Notes

- **Priority/order matters:** Weather can preempt other intents because it is checked first (`server/router.py:10-13`).
- **Broad trigger collisions:** Date tool matches `"today"` in date queries (`server/tools/datetime_tool.py:17`) and search tool matches generic words like `"current"`/`"update"` (`server/tools/search_tool.py:12-13`), which can misroute requests depending on order/content.
- **No tool telemetry/persistence:** `TOOL_INVOCATIONS` is modeled in DB docs but not implemented; tool inputs/outputs are not stored as structured records.

## 7. PostgreSQL Database Audit (Most Important)

### 7.1 Database Configuration and Assumptions

- **Target DB:** PostgreSQL 13+ (`dbms/03_schema.sql:2`).
- **Execution model:** SQL script wrapped in transaction (`BEGIN; ... COMMIT;` at `dbms/03_schema.sql:5,141`).
- **UUID generation:** Uses `gen_random_uuid()` defaults in multiple tables (`dbms/03_schema.sql:8,19,33,47,74,84,101`), implying `pgcrypto` (or PostgreSQL-native function availability depending on version/config) must be available; extension creation is **not** included in schema.
- **Scope/assumptions (design, not implemented):** Future DB-backed version, one owner per conversation, ordered messages per conversation, scalar user preferences, one owner per device, shared model/tool catalogues, auth out of scope (`dbms/01_normalization.md:9-10,165-167`, `dbms/03_schema.sql:3-4`).

### 7.2 Complete Table/Column Inventory (from `dbms/03_schema.sql`)

| Table | Column | Data type | Nullable? | Default | PK | FK | Unique | Check / other constraints |
|---|---|---|---|---|---|---|---|---|
| `users` (`:7-13`) | `user_id` | `UUID` | NOT NULL | `gen_random_uuid()` | Yes | No | Implicit (PK) | — |
|  | `name` | `TEXT` | NOT NULL | — | No | No | No | `CHECK (length(btrim(name)) > 0)` (`:9`) |
|  | `city` | `TEXT` | NULL | — | No | No | No | — |
|  | `created_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | — |
|  | `updated_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | Auto-updated by trigger (`:126`) |
| `ai_models` (`:17-29`) | `model_id` | `UUID` | NOT NULL | `gen_random_uuid()` | Yes | No | Implicit (PK) | — |
|  | `provider` | `TEXT` | NOT NULL | — | No | No | Composite (`uq_ai_models_identity`) | `CHECK (length(btrim(provider)) > 0)` (`:20`) |
|  | `model_name` | `TEXT` | NOT NULL | — | No | No | Composite (`uq_ai_models_identity`) | `CHECK (length(btrim(model_name)) > 0)` (`:21`) |
|  | `model_version` | `TEXT` | NOT NULL | `''` | No | No | Composite (`uq_ai_models_identity`) | — |
|  | `configuration` | `JSONB` | NOT NULL | `'{}'::jsonb` | No | No | No | `CHECK (jsonb_typeof(configuration) = 'object')` (`:24`) |
|  | `created_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | — |
|  | `updated_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | Auto-updated by trigger (`:128`) |
| `conversations` (`:31-40`) | `conversation_id` | `UUID` | NOT NULL | `gen_random_uuid()` | Yes | No | Implicit (PK) | — |
|  | `user_id` | `UUID` | NOT NULL | — | No | Yes → `users(user_id)` ON DELETE CASCADE (`:33`) | No | — |
|  | `model_id` | `UUID` | NULL | — | No | Yes → `ai_models(model_id)` ON DELETE SET NULL (`:34`) | No | — |
|  | `title` | `TEXT` | NOT NULL | `'New conversation'` | No | No | No | `CHECK (length(btrim(title)) > 0)` (`:39`) |
|  | `is_archived` | `BOOLEAN` | NOT NULL | `FALSE` | No | No | No | — |
|  | `created_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | — |
|  | `updated_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | Auto-updated by trigger (`:130`) |
| `messages` (`:42-50`) | `message_id` | `UUID` | NOT NULL | `gen_random_uuid()` | Yes | No | Implicit (PK) | — |
|  | `conversation_id` | `UUID` | NOT NULL | — | No | Yes → `conversations(conversation_id)` ON DELETE CASCADE (`:44`) | Composite (`uq_messages_conversation_order`) | — |
|  | `message_order` | `INTEGER` | NOT NULL | — | No | No | Composite (`uq_messages_conversation_order`) | `CHECK (message_order > 0)` (`:45`) |
|  | `role` | `TEXT` | NOT NULL | — | No | No | No | `CHECK (role IN ('user','assistant','system','tool'))` (`:46`) |
|  | `content` | `TEXT` | NOT NULL | — | No | No | No | — |
|  | `created_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | No `updated_at`/trigger (event-like record) |
| `user_preferences` (`:52-59`) | `user_id` | `UUID` | NOT NULL | — | Composite PK (with `preference_key`) | Yes → `users(user_id)` ON DELETE CASCADE (`:53`) | Implicit via PK | — |
|  | `preference_key` | `TEXT` | NOT NULL | — | Composite PK (with `user_id`) | No | Implicit via PK | `CHECK (length(btrim(preference_key)) > 0)` (`:54`) |
|  | `preference_value` | `TEXT` | NOT NULL | — | No | No | No | — |
|  | `created_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | — |
|  | `updated_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | Auto-updated by trigger (`:132`) |
| `user_devices` (`:61-70`) | `device_id` | `UUID` | NOT NULL | `gen_random_uuid()` | Yes | No | Implicit (PK) | — |
|  | `user_id` | `UUID` | NOT NULL | — | No | Yes → `users(user_id)` ON DELETE CASCADE (`:63`) | No | — |
|  | `device_name` | `TEXT` | NOT NULL | — | No | No | No | `CHECK (length(btrim(device_name)) > 0)` (`:64`) |
|  | `device_type` | `TEXT` | NOT NULL | — | No | No | No | `CHECK (length(btrim(device_type)) > 0)` (`:65`) |
|  | `status` | `TEXT` | NOT NULL | `'pending'` | No | No | No | `CHECK (status IN ('pending','connected','disconnected','revoked'))` (`:66-67`) |
|  | `created_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | — |
|  | `updated_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | Auto-updated by trigger (`:134`) |
| `tool_integrations` (`:72-80`) | `tool_id` | `UUID` | NOT NULL | `gen_random_uuid()` | Yes | No | Implicit (PK) | — |
|  | `tool_code` | `TEXT` | NOT NULL | — | No | No | Yes (`UNIQUE`) | `CHECK (length(btrim(tool_code)) > 0)` (`:74`) |
|  | `display_name` | `TEXT` | NOT NULL | — | No | No | No | `CHECK (length(btrim(display_name)) > 0)` (`:75`) |
|  | `category` | `TEXT` | NOT NULL | — | No | No | No | `CHECK (length(btrim(category)) > 0)` (`:76`) |
|  | `is_enabled` | `BOOLEAN` | NOT NULL | `TRUE` | No | No | No | — |
|  | `created_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | — |
|  | `updated_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | Auto-updated by trigger (`:136`) |
| `tool_invocations` (`:84-97`) | `invocation_id` | `UUID` | NOT NULL | `gen_random_uuid()` | Yes | No | Implicit (PK) | — |
|  | `message_id` | `UUID` | NOT NULL | — | No | Yes → `messages(message_id)` ON DELETE CASCADE (`:86`) | No | — |
|  | `tool_id` | `UUID` | NOT NULL | — | No | Yes → `tool_integrations(tool_id)` ON DELETE RESTRICT (`:87`) | No | — |
|  | `status` | `TEXT` | NOT NULL | `'pending'` | No | No | No | `CHECK (status IN ('pending','succeeded','failed','cancelled'))` (`:88-89`) |
|  | `input_payload` | `JSONB` | NOT NULL | `'{}'::jsonb` | No | No | No | `CHECK (jsonb_typeof(input_payload) = 'object')` (`:90-91`) |
|  | `output_text` | `TEXT` | NULL | — | No | No | No | — |
|  | `started_at` | `TIMESTAMPTZ` | NOT NULL | `CURRENT_TIMESTAMP` | No | No | No | — |
|  | `completed_at` | `TIMESTAMPTZ` | NULL | — | No | No | No | `CHECK (completed_at IS NULL OR completed_at >= started_at)` (`:95-96`) |

### 7.3 Relationships and Cardinalities

| Relationship | Cardinality | Evidence |
|---|---|---|
| `users` → `conversations` | 1 user to 0..* conversations | `conversations.user_id` FK to `users` (`03_schema.sql:33`), ER `USERS ||--o{ CONVERSATIONS` (`02_er_diagram.mmd:2`) |
| `users` → `user_preferences` | 1 user to 0..* preference rows | PK/FK `(user_id, preference_key)` (`03_schema.sql:53,58`), ER (`02_er_diagram.mmd:3`) |
| `users` → `user_devices` | 1 user to 0..* devices | `user_devices.user_id` FK (`03_schema.sql:63`), ER (`02_er_diagram.mmd:4`) |
| `ai_models` → `conversations` | 0..1 model to 0..* conversations (optional default) | Nullable `conversations.model_id` FK with `ON DELETE SET NULL` (`03_schema.sql:34`), ER `AI_MODELS o|--o{ CONVERSATIONS` (`02_er_diagram.mmd:5`) |
| `conversations` → `messages` | 1 conversation to 0..* messages | `messages.conversation_id` FK (`03_schema.sql:44`), ER (`02_er_diagram.mmd:6`) |
| `messages` → `tool_invocations` | 1 message to 0..* invocations | `tool_invocations.message_id` FK (`03_schema.sql:86`), ER (`02_er_diagram.mmd:7`) |
| `tool_integrations` → `tool_invocations` | 1 tool integration to 0..* invocations | `tool_invocations.tool_id` FK (`03_schema.sql:87`), ER (`02_er_diagram.mmd:8`) |

### 7.4 Indexes and Purposes

| Index | Table/Columns | Purpose (as designed) | Evidence |
|---|---|---|---|
| `idx_conversations_user_created` | `conversations (user_id, created_at DESC)` | List a user's chats by creation recency | `dbms/03_schema.sql:101-102` |
| `idx_conversations_user_active` | `conversations (user_id, updated_at DESC) WHERE is_archived = FALSE` | List active (non-archived) chats by recent activity | `dbms/03_schema.sql:103-104` |
| `idx_messages_conversation_order` | `messages (conversation_id, message_order)` | Retrieve messages in display order per conversation | `dbms/03_schema.sql:105-106` |
| `idx_user_devices_user` | `user_devices (user_id)` | Query devices for a user | `dbms/03_schema.sql:107-108` |
| `idx_tool_invocations_message` | `tool_invocations (message_id)` | Find tool runs associated with a message | `dbms/03_schema.sql:109-110` |
| `idx_tool_invocations_tool_started` | `tool_invocations (tool_id, started_at DESC)` | Recent runs for a particular tool | `dbms/03_schema.sql:111-112` |

> Note: Primary keys and unique constraints also create implicit indexes in PostgreSQL.

### 7.5 Triggers and Functions

| Object | Definition / Scope | Purpose | Evidence |
|---|---|---|---|
| `set_updated_at()` function | PL/pgSQL trigger function sets `NEW.updated_at = CURRENT_TIMESTAMP` | Standardize automatic `updated_at` maintenance | `dbms/03_schema.sql:115-122` |
| `trg_users_updated_at` | BEFORE UPDATE on `users` | Auto-update `users.updated_at` | `dbms/03_schema.sql:124-125` |
| `trg_ai_models_updated_at` | BEFORE UPDATE on `ai_models` | Auto-update `ai_models.updated_at` | `dbms/03_schema.sql:126-127` |
| `trg_conversations_updated_at` | BEFORE UPDATE on `conversations` | Auto-update `conversations.updated_at` | `dbms/03_schema.sql:128-129` |
| `trg_user_preferences_updated_at` | BEFORE UPDATE on `user_preferences` | Auto-update `user_preferences.updated_at` | `dbms/03_schema.sql:130-131` |
| `trg_user_devices_updated_at` | BEFORE UPDATE on `user_devices` | Auto-update `user_devices.updated_at` | `dbms/03_schema.sql:132-133` |
| `trg_tool_integrations_updated_at` | BEFORE UPDATE on `tool_integrations` | Auto-update `tool_integrations.updated_at` | `dbms/03_schema.sql:134-135` |

### 7.6 Cascading Delete/Update Behavior

| FK / Relation | ON DELETE | ON UPDATE | Evidence |
|---|---|---|---|
| `conversations.user_id -> users.user_id` | `CASCADE` | Not specified (PostgreSQL default `NO ACTION`) | `dbms/03_schema.sql:33` |
| `conversations.model_id -> ai_models.model_id` | `SET NULL` | Not specified | `dbms/03_schema.sql:34` |
| `messages.conversation_id -> conversations.conversation_id` | `CASCADE` | Not specified | `dbms/03_schema.sql:44` |
| `user_preferences.user_id -> users.user_id` | `CASCADE` | Not specified | `dbms/03_schema.sql:53` |
| `user_devices.user_id -> users.user_id` | `CASCADE` | Not specified | `dbms/03_schema.sql:63` |
| `tool_invocations.message_id -> messages.message_id` | `CASCADE` | Not specified | `dbms/03_schema.sql:86` |
| `tool_invocations.tool_id -> tool_integrations.tool_id` | `RESTRICT` | Not specified | `dbms/03_schema.sql:87` |

### 7.7 Normalization Status and Functional Dependencies (as documented/proposed)

- **Documented status:** Proposed schema normalized through 3NF in design docs (`dbms/01_normalization.md:41-49,68-86,88-109,111-143`).
- **Key functional dependencies (proposed):** e.g. `user_id → ...`, `(provider, model_name, model_version) → ...`, `conversation_id → ...`, `(conversation_id, message_order) → ...`, `(user_id, preference_key) → ...`, `tool_code → ...`, `invocation_id → ...` (`dbms/01_normalization.md:35-45`).
- **3NF rationale:** Repeating groups removed (1NF), partial dependencies removed (2NF), transitive dependencies removed via separate model/tool catalogue tables (3NF) (`dbms/01_normalization.md:51-66,68-86,88-95`).
- **Important caveat:** This is a **proposed** schema for future migration; current runtime persistence remains JSON files (`dbms/01_normalization.md:9,165`, backend code in `server/memory/*`).

### 7.8 Consistency Between Normalization Doc, ER Diagram, and SQL

| Area | Status | Evidence / Notes |
|---|---|---|
| Table set and core relationships | **Consistent** | Same 8 entities/tables and relationships across docs (`01_normalization.md:111-133`, `02_er_diagram.mmd:1-95`, `03_schema.sql:7-97`) |
| Keys and uniqueness | **Consistent** | `uq_ai_models_identity`, composite PK for `user_preferences`, unique `(conversation_id,message_order)`, unique `tool_code` (`03_schema.sql:28,49,58,74`, ER note `02_er_diagram.mmd:10-12`) |
| `conversations.model_id` optionality and delete behavior | **Consistent** | Nullable + `ON DELETE SET NULL` in SQL and described in normalization/ER (`03_schema.sql:34`, `01_normalization.md:138`, `02_er_diagram.mmd:5,49`) |
| `messages.role` domain | **Mostly consistent (minor doc omission)** | SQL/ER include `'tool'` role (`03_schema.sql:46`, `02_er_diagram.mmd:58`); normalization text explicitly lists `user, assistant, system` in 2NF sample (`01_normalization.md:80`) but later emphasizes schema alignment and SQL as physical definition |
| Event tables without `updated_at` | **Consistent** | `messages` and `tool_invocations` omit `updated_at`; triggers not defined for them (`03_schema.sql:42-50,84-97,124-135`, rationale in `01_normalization.md:140`) |
| Scope statement (future/proposed) | **Consistent** | All DBMS artifacts state current app is JSON-backed and schema is planned (`01_normalization.md:9,165`, `03_schema.sql:3-4`) |

### 7.9 PostgreSQL Compatibility Requirements

- **Version:** PostgreSQL 13+ stated (`dbms/03_schema.sql:2`).
- **Required features used:** `UUID`, `TEXT`, `BOOLEAN`, `INTEGER`, `JSONB`, `TIMESTAMPTZ`, `CHECK`, FKs, partial index, PL/pgSQL trigger function, `jsonb_typeof`, `btrim`, `gen_random_uuid()` (`03_schema.sql` throughout).
- **Potential setup prerequisite:** Ensure `gen_random_uuid()` is available in target PostgreSQL environment; script does not `CREATE EXTENSION` (commonly `pgcrypto` in older setups).
- **Execution:** Single transaction script; reruns on non-empty DB will fail unless objects dropped/migrated (no idempotent guards).

### 7.10 Potential Design Problems and Missing Constraints (Proposed Schema)

- **Missing explicit extension bootstrap for UUID generation:** `gen_random_uuid()` used without extension creation (`dbms/03_schema.sql:8,19,33,47,74,84,101`).
- **No uniqueness constraints for some likely business rules:** e.g. no unique `(user_id, device_name, device_type)` or device identifier field; duplicate device registrations possible by design/current constraints.
- **`users.name` uniqueness not enforced (and likely not desired globally):** acceptable per assumptions, but means identity resolution requires other identifiers/auth layer later.
- **No case-insensitive uniqueness/canonicalization:** `tool_code`, `provider`, `model_name`, `preference_key` use text checks but no normalized/citext constraints; `"Weather"` vs `"weather"` could coexist where undesired.
- **`tool_integrations.category` unconstrained domain:** free text; future query/report consistency may suffer.
- **No conversation/message ownership integrity shortcut constraints:** integrity relies on FK chain (correct), but app-level invariants (e.g. message user vs conversation owner semantics) are future concerns.
- **No partitioning/retention/archival strategy:** acceptable for prototype scope but relevant for growth (messages/tool invocations).
- **`ON UPDATE` actions unspecified:** defaults likely fine, but explicitness may help future migrations.

### 7.11 Backend ↔ PostgreSQL Integration Status (Critical)

- **Conclusion:** **No PostgreSQL integration in current Flask backend.**
- **Evidence (absence in runtime code):** No imports/usages of DB drivers/ORM/query clients in `server/*.py`; no connection strings/DSN/env vars like `DATABASE_URL`/`PG*` in code or `.env.example` (`.env.example:4-10`, `server/config.py:10-11,28`).
- **Actual persistence mechanisms:** JSON files only (`server/memory/conversation.py:6,13-14,27-28`, `server/memory/profile_memory.py:6,14-15,24-25`).
- **DBMS artifacts status:** Design/documentation/schema SQL only; not evidence of live application integration.

## 8. Data Flow and Architecture

### 8.1 Current Architecture (Mermaid)

```mermaid
flowchart LR
    subgraph FE[Frontend - React/Vite SPA (client/src)]
        UI[Chat UI Components\nApp.tsx, ChatWindow/Input/Sidebar]
        FEState[Local React State\nmessages, chatHistory, theme, modals]
    end

    subgraph BE[Backend - Flask (server/)]
        API[POST /chat\nserver.py:17-58]
        Router[Keyword Router\nrouter.py:8-31]
        OllamaSvc[Ollama Service\ngenerate_reply\nollama_service.py:15-38]
        DT[datetime_tool.py]
        WX[weather_tool.py]
        SRCH[search_tool.py]
    end

    subgraph MEM[JSON Memory (current persistence)]
        Hist[(history.json\nconversation.py)]
        Prof[(user_profile.json\nprofile_memory.py - unused)]
    end

    subgraph EXT[External Services]
        Ollama[(Ollama Local LLM API)]
        OWM[(OpenWeatherMap API)]
        DDG[(DuckDuckGo News via ddgs)]
    end

    subgraph PG[PostgreSQL (proposed only, not connected)]
        Schema[(dbms/03_schema.sql\n01_normalization.md\n02_er_diagram.mmd)]
    end

    UI <--> FEState
    UI -->|POST /chat {message}| API
    API --> Router
    Router -->|weather/temperature/forecast| WX
    Router -->|time/date keywords| DT
    Router -->|latest/news/recent/current/update| SRCH
    Router -->|no tool match| OllamaSvc
    WX -->|HTTP| OWM
    SRCH -->|library call| DDG
    OllamaSvc -->|chat()| Ollama
    OllamaSvc <--> |get_history last 20| Hist
    API -->|add_message (tool assistant or user+assistant in LLM path)| Hist
    API -->|JSON {reply}| UI

    %% Planned/not implemented connections
    BE -. planned .-> PG
    FE -. planned .-> PG
```

### 8.2 Existing vs Planned Connections

| Connection | Status | Evidence |
|---|---|---|
| Frontend → Flask `POST /chat` | **Existing** | `client/src/App.tsx:75-79`, `server/server.py:17` |
| Flask → Router | **Existing** | `server/server.py:29`, `server/router.py:8` |
| Router → datetime/weather/search tools | **Existing** | `server/router.py:1-5,10-25` |
| Router/server → Ollama (LLM fallback) | **Existing** | `server/server.py:47`, `server/services/ollama_service.py:33-36` |
| Backend ↔ JSON memory (`history.json`) | **Existing** | `server/memory/conversation.py:6,17-33`, used by server/service |
| Backend ↔ `user_profile.json` via profile memory module | **Code exists but not wired into runtime flow** | `server/memory/profile_memory.py:6-29`, no imports/usages in `server.py/router.py/services` |
| Weather tool → OpenWeatherMap | **Existing (external dependency/API-key dependent)** | `server/tools/weather_tool.py:46-55` |
| Search tool → DDGS/DuckDuckGo news | **Existing (external dependency dependent)** | `server/tools/search_tool.py:34-41` |
| Backend ↔ PostgreSQL | **Planned / Not implemented** | `dbms/03_schema.sql:3-4` states future DB-backed version; no DB code in `server/` |
| Frontend/backend auth, multi-conversation backend APIs, RAG, devices | **Planned / Not implemented** | No routes/modules/integration in inspected source |
| Voice wake + spoken commands | **Implemented post-audit (2026-12)** | `server/services/native_wake.py`, `client/src/voice/*`, `GET /voice/wake`, `POST /voice/wake/stop`; see [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md) |

### 8.3 Where Data Currently Enters, Is Stored, and Moves

- **Entry points:** User text enters in `ChatInput` (`client/src/components/ChatInput.tsx:18-39`) and is submitted to `App.sendMessage` (`client/src/App.tsx:71-79`); backend receives JSON at `POST /chat` (`server/server.py:17-22`).
- **In-memory (frontend):** Current messages, local chat history list, modal/theme/sidebar states in React component state (`client/src/App.tsx:15-24`).
- **Persistent storage (current):** Backend appends chat turns to `server/memory/history.json` via `memory.conversation.add_message` (`server/memory/conversation.py:20-28`, `server/server.py:33-36,42-54`). `server/memory/user_profile.json` exists but is not updated by runtime API flow.
- **LLM context assembly:** Service loads last 20 history records from JSON memory and appends current user prompt (`server/services/ollama_service.py:24-31`).
- **External data fetches:** Weather and search tools fetch external data at request time and return formatted strings into the same chat response path (`server/tools/weather_tool.py:55-79`, `server/tools/search_tool.py:34-72`, `server/router.py:10-25`).
- **Database storage/movement:** **None in runtime**. PostgreSQL schema defines intended future tables/flows only.

## 9. Security and Code Quality Audit

### 9.1 Findings (No Secret Values Exposed)

| Area | Status | Findings / Evidence |
|---|---|---|
| Authentication and authorization | **Not implemented** | No auth middleware, tokens/sessions, user identity checks, or protected routes in frontend/backend (`client/src/App.tsx`, `server/server.py`) |
| User isolation | **Not implemented / unsafe by design** | Global shared chat history in backend memory file and process-level list (`server/memory/conversation.py:17,22,33`); frontend local chats not linked to users |
| Input validation | **Weak** | Only empty-string check for message (`server/server.py:24-27`); no JSON schema/type/length validation; no sanitization/rate limiting |
| API security | **Weak** | Single open POST endpoint, permissive CORS (`server/server.py:14,17`), `debug=True` and public bind in code (`server/server.py:64-66`), no CSRF/auth/rate limits |
| Secret management | **Partial / risky in logs** | Env loading from `.env` is correct pattern (`server/config.py:7-11`); `.env` ignored (`.gitignore:15-19`). **Risk:** weather tool prints partial API key and full API response to stdout (`server/tools/weather_tool.py:10-12,61`) |
| SQL injection risks | **Not applicable now / future concern** | No SQL/database queries in runtime backend code. DB schema is static DDL only |
| CORS | **Overly permissive** | `CORS(app)` default allows broad cross-origin access (`server/server.py:14`) |
| Error handling | **Weak** | Uncaught exceptions around JSON parsing/tool execution/Ollama calls in backend (`server/server.py:20,29,47`); frontend catch is generic (`client/src/App.tsx:82-88`) |
| Logging | **Ad hoc / unsafe** | `print` debug statements in weather tool may leak sensitive/request data (`server/tools/weather_tool.py:10-12,53,57,61,65,72,82,86,90`); frontend `console.log` debug traces in UI components (`client/src/components/*`) |
| Dependency management | **Weak** | Frontend managed via npm manifests/lockfile; backend has no dependency manifest and relies on implicit environment packages |
| Code duplication | **Present** | Duplicate `SYSTEM_PROMPT` definitions (`server/config.py:13-26`, `server/services/ollama_service.py:7-12`); overlapping CSS/layout definitions (`client/src/App.css` vs component styles) |
| Unused modules/placeholders | **Present** | `server/models/message.py`, `server/tools/system_tool.py`, `server/memory/profile_memory.py` not integrated; `server/memory/user_profile.json` not used by runtime flow |
| Potential crashes / reliability issues | **Present** | `request.get_json()` may be `None` causing attribute error (`server/server.py:20-22`); Ollama/tool/network failures can raise uncaught exceptions; frontend assumes valid JSON response shape |

### 9.2 Code Quality Observations

- **Separation of concerns:** Partial (router/service/tool/memory modules exist) but orchestration and persistence semantics leak across layers (`server/server.py` decides memory writes differently per path).
- **Consistency/documentation drift:** README endpoint/dependency descriptions do not fully match implementation (`README.md:136-145,178-213` vs `server/server.py`, `server/tools/search_tool.py`).
- **Test coverage/tooling evidence:** No tests, CI config, or backend lint/typecheck config found in inspected source.
- **Operational readiness:** Prototype-level (debug server, no observability/metrics/structured logs, no deployment configs).

## 10. Existing Features vs Future Vision (Feature Matrix)

| Feature | Classification | Evidence |
|---|---|---|
| Chat (single-turn request/response UI + backend endpoint) | **IMPLEMENTED BUT INCOMPLETE** | Frontend send/render flow (`client/src/App.tsx:71-91`, `client/src/components/ChatWindow.tsx`), backend `POST /chat` (`server/server.py:17-58`); limited validation/error handling/context semantics |
| Conversation persistence | **IMPLEMENTED BUT INCOMPLETE** | Backend JSON append/load (`server/memory/conversation.py:17-33`); global single history, tool-path user omission (`server/server.py:31-40`), frontend does not load persisted history |
| Multiple conversations | **IMPLEMENTED BUT INCOMPLETE** (frontend-local only) | Sidebar/local chat history in React state (`client/src/App.tsx:20-23,35-49,101-120`); no backend conversation entities/APIs/persistence |
| PostgreSQL integration | **NOT IMPLEMENTED** | DB schema/docs exist (`dbms/03_schema.sql`, `dbms/01_normalization.md`), but no backend DB connection/query code or env/driver usage |
| User profiles | **IMPLEMENTED BUT INCOMPLETE** | Frontend modal local edit (`client/src/components/ProfileModal.tsx:8-76`), backend `profile_memory.py` + `user_profile.json` exist but not wired (`server/memory/profile_memory.py:8-29`) |
| Authentication | **NOT IMPLEMENTED** | No auth routes, credentials, sessions/tokens, or access control in frontend/backend |
| Preferences | **NOT IMPLEMENTED** (beyond placeholders/design) | Settings modal has static controls (`client/src/components/SettingsModal.tsx:40-57`); `user_profile.json` has `preferences` field but unused; DB table proposed only |
| Weather | **IMPLEMENTED BUT INCOMPLETE** | Keyword tool + OpenWeatherMap call/formatting (`server/tools/weather_tool.py:5-79`, routed in `server/router.py:10-13`); depends on env key/network, parsing simplistic, debug logging concerns |
| Date/time | **IMPLEMENTED AND WORKING** (basic implementation) | Local keyword tool returns current time/date strings (`server/tools/datetime_tool.py:3-41`, routed in `server/router.py:15-18`) |
| Web search | **IMPLEMENTED BUT INCOMPLETE** | DDGS news search tool (`server/tools/search_tool.py:4-76`) with trigger-based routing (`server/router.py:20-25`); query heuristics hardcode `2026`, depends on external service/package |
| System information | **NOT IMPLEMENTED** | Placeholder empty file (`server/tools/system_tool.py`) and no router integration |
| Tool calling | **IMPLEMENTED BUT INCOMPLETE** (keyword routing, not LLM tool-calling) | Deterministic router and tool functions exist (`server/router.py:8-31`); no structured tool schema/function-calling protocol |
| Voice interaction | **IMPLEMENTED (2026-12, post-audit)** | Local Silero VAD + faster-whisper wake/command engine (`server/services/native_wake.py`), polling/WebSpeech detectors and `VoiceSession` in `client/src/voice/`, `SpeechSynthesis` replies, mic lifecycle endpoints. See [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md). |
| Document understanding | **NOT IMPLEMENTED** | No upload/parsing/document processing modules or endpoints found |
| RAG | **NOT IMPLEMENTED** | No embeddings/vector store/retrieval pipeline found |
| Automation | **NOT IMPLEMENTED** | No schedulers/workflows/task runners/automation modules found |
| Multi-device ecosystem | **NOT IMPLEMENTED** | Only proposed DB `user_devices` schema (`dbms/03_schema.sql:61-70`) and placeholder profile field; no device APIs/integration |
| Family ecosystem | **FUTURE PLANNED** | Mentioned in future vision context only; no data model/routes/UI implementation in code |

## 11. Known Bugs and Limitations

1. **Tool responses do not persist the triggering user message** in backend history (`server/server.py:31-40`), causing inconsistent conversation context.
2. **Global, single-user backend history** (`server/memory/conversation.py:17-33`, `server/memory/history.json`) mixes all interactions and has no conversation/session isolation.
3. **Frontend conversation history is not persisted or backend-synced**; reload loses sidebar chats and active thread state (`client/src/App.tsx:20-23,35-49`).
4. **No PostgreSQL runtime integration** despite DBMS schema artifacts (`dbms/*` vs `server/*`).
5. **README/API docs drift:** documented `GET /` and `GET /chat` endpoints and some dependency claims do not match implementation (`README.md:136-145,178-213`, `server/server.py:17-58`).
6. **Weather tool debug logging leaks sensitive/request details** to stdout (partial API key, full API response) (`server/tools/weather_tool.py:10-12,61`).
7. **Weak backend validation/error handling:** no robust JSON/type validation and uncaught exceptions can break requests (`server/server.py:20,29,47`).
8. **Tool routing is brittle keyword matching** with potential intent collisions and simplistic parsing (e.g. weather city extraction, search query rewrite/hardcoded year) (`server/router.py:8-31`, `server/tools/weather_tool.py:28-42`, `server/tools/search_tool.py:22-30`).
9. **Unused/placeholder modules and data paths** (`server/models/message.py`, `server/tools/system_tool.py`, `server/memory/profile_memory.py`) increase maintenance confusion.
10. **Security hardening absent:** no auth, no rate limiting, permissive CORS, debug server mode in code path (`server/server.py:14,64-66`).

## 12. Recommended Development Roadmap (Based on Actual Repository)

> No implementation performed. This roadmap is based on current files and gaps.

### Phase 1 — PostgreSQL Connection and Backend Integration
- **Goal:** Introduce real DB connectivity and schema migration path without breaking existing JSON prototype.
- **Files to create/modify:**
  - Create: `server/db/` package (connection/session management, health checks), migration tooling config (e.g. Alembic) and/or SQL bootstrap docs.
  - Modify: `server/config.py` (add DB env vars), `server/server.py` (startup/shutdown wiring), `.env.example` (document DB variable names), backend dependency manifest (create if missing).
  - Reference/use: `dbms/03_schema.sql`, `dbms/01_normalization.md`, `dbms/02_er_diagram.mmd`.
- **Existing dependencies:** `dbms` schema artifacts, current Flask app structure (`server/server.py`), config loader (`server/config.py`).
- **Implementation requirements:** DB driver/ORM selection, connection pooling, migration execution strategy, environment validation, transactional writes, error handling/logging.
- **Dependencies on previous phases:** None (foundation phase).
- **Potential risks:** Schema/runtime mismatch, `gen_random_uuid()` extension prerequisites, migration drift, breaking local dev setup.

### Phase 2 — Persistent Conversation Management
- **Goal:** Replace global JSON history semantics with conversation/message persistence (DB-backed) and compatible API.
- **Files to create/modify:**
  - Create: conversation/message repository/service modules, new API routes/controllers (e.g. list/create/get conversation, fetch messages).
  - Modify: `server/server.py`, `server/memory/conversation.py` (adapter/deprecation path), `server/services/ollama_service.py` (history retrieval by conversation), `client/src/App.tsx`, `client/src/components/Sidebar.tsx` (load/sync conversations).
  - Reuse model intent from: `server/models/message.py` (currently empty).
- **Existing dependencies:** Phase 1 DB integration, current chat endpoint and UI components.
- **Implementation requirements:** Conversation IDs, message ordering/timestamps, user-association hooks (even temporary), consistent persistence for tool and LLM turns, pagination/history APIs.
- **Dependencies on previous phases:** Phase 1.
- **Potential risks:** Data migration from `history.json`, dual-write inconsistencies during transition, frontend/backend contract changes.

### Phase 3 — User Profiles and Preferences
- **Goal:** Persist and expose profile/preferences data end-to-end.
- **Files to create/modify:**
  - Create: profile/preferences API endpoints and persistence layer.
  - Modify: `server/memory/profile_memory.py` (integrate or replace), `server/memory/user_profile.json` migration path, `client/src/components/ProfileModal.tsx`, `client/src/components/SettingsModal.tsx`, `client/src/App.tsx`.
  - Align with: DB tables `users`, `user_preferences` in `dbms/03_schema.sql`.
- **Existing dependencies:** Phase 1 DB layer, Phase 2 entity model conventions (recommended).
- **Implementation requirements:** Validation, defaulting, preference schema/versioning, UI state hydration/save flows.
- **Dependencies on previous phases:** Phase 1 (and ideally Phase 2 for user context linkage).
- **Potential risks:** Inconsistent profile source of truth, UX regressions if local-only placeholders removed abruptly.

### Phase 4 — Authentication and User-Specific Data
- **Goal:** Add identity, authorization, and strict data isolation.
- **Files to create/modify:**
  - Create: auth modules/routes (signup/login/session/token), middleware/guards, user scoping utilities.
  - Modify: `server/server.py` and future route modules, frontend API client/auth state, DB schema/migrations if credential tables needed (beyond current scope).
  - Review: CORS/session/cookie settings, environment variable names/docs.
- **Existing dependencies:** Phases 1-3 (persistent entities to protect), current permissive CORS baseline.
- **Implementation requirements:** Password/token security, session lifecycle, per-user query scoping, CSRF/cookie policies (if applicable), audit logging.
- **Dependencies on previous phases:** Phases 1-3 strongly recommended.
- **Potential risks:** Security flaws if partially implemented, migration complexity for anonymous-to-authenticated data.

### Phase 5 — Intelligent AI Orchestration
- **Goal:** Evolve from keyword router to structured tool orchestration and safer prompt/context management.
- **Files to create/modify:**
  - Create: orchestration/service layer for tool selection, tool registry/schemas, telemetry (`tool_invocations`) integration.
  - Modify: `server/router.py`, `server/services/ollama_service.py`, `server/tools/*.py`, `server/server.py`.
  - Align with: `tool_integrations`/`tool_invocations` tables in `dbms/03_schema.sql`.
- **Existing dependencies:** Current tool implementations and Ollama service; Phase 1/2 for persistence/telemetry.
- **Implementation requirements:** Deterministic tool interfaces, structured inputs/outputs, timeout/retry policies, prompt templates/versioning, optional LLM tool-calling if supported.
- **Dependencies on previous phases:** Phases 1-2 (recommended), Phase 4 for per-user policies.
- **Potential risks:** Regressions in existing keyword behaviors, increased latency/cost, orchestration complexity.

### Phase 6 — Advanced Memory
- **Goal:** Improve long-term/contextual memory beyond last-20 JSON/DB message slice.
- **Files to create/modify:**
  - Create: memory summarization/retrieval services, memory tables/indexing strategy (if added).
  - Modify: `server/services/ollama_service.py`, conversation persistence modules, frontend context controls/UI (optional).
- **Existing dependencies:** Phases 1-2 conversation persistence; Phase 5 orchestration hooks useful.
- **Implementation requirements:** Relevance selection, summarization quality controls, privacy boundaries, retention policies.
- **Dependencies on previous phases:** Phases 1-2; Phase 4 for user isolation.
- **Potential risks:** Hallucinated memories, privacy leakage across users, storage growth/performance issues.

### Phase 7 — Document Intelligence and RAG
- **Goal:** Add document ingestion, parsing, embedding/retrieval, and grounded responses.
- **Files to create/modify:**
  - Create: upload endpoints, document parsers, chunking/embedding pipeline, vector store integration, retrieval services.
  - Modify: backend orchestration/service layers, frontend upload/document UI, env/config/docs.
- **Existing dependencies:** Phases 1-2 persistence; Phase 5 orchestration; Phase 4 for access control.
- **Implementation requirements:** File validation/security scanning, parsing libraries, embedding model/provider, citation/provenance handling.
- **Dependencies on previous phases:** Phases 1,2,4,5 recommended.
- **Potential risks:** Large dependency footprint, untrusted document content risks, retrieval quality/latency tuning.

### Phase 8 — Voice Interaction
**Status: core shipped 2026-12.** Implemented as the local Silero VAD + faster-whisper "Hey Nexa" engine plus browser speech-recognition fallback and `SpeechSynthesis` playback; see [`docs/NATIVE_WAKE_ENGINE.md`](docs/NATIVE_WAKE_ENGINE.md). Remaining: custom/ElevenLabs or Coqui TTS, always-on wake without HTTP polling, and accuracy/barge-in tuning.
- **Goal:** Add speech-to-text and/or text-to-speech interaction modes.
- **Files to create/modify:**
  - Create: audio capture/playback UI components, voice API integrations/services.
  - Modify: `client/src/components/ChatInput.tsx`/chat UI, backend endpoints/services for audio handling/streaming.
- **Existing dependencies:** Stable chat pipeline (Phases 1-5), auth/rate limiting (Phase 4) recommended.
- **Implementation requirements:** Browser media permissions, streaming/latency handling, audio format validation, privacy controls.
- **Dependencies on previous phases:** Core chat/orchestration phases.
- **Potential risks:** Device/browser compatibility issues, latency, privacy/compliance concerns.

### Phase 9 — Device Integrations
- **Goal:** Implement device registration/control/status flows.
- **Files to create/modify:**
  - Create: device APIs/services/adapters, device auth/registration flows.
  - Modify: `server/tools/system_tool.py` or device-specific tools, frontend device management UI.
  - Align with: `user_devices` schema in `dbms/03_schema.sql`.
- **Existing dependencies:** Phases 1,3,4 (DB, profiles, auth/isolation).
- **Implementation requirements:** Device identity/protocol abstraction, secure pairing, status synchronization, auditing.
- **Dependencies on previous phases:** Phases 1,3,4.
- **Potential risks:** Security exposure of device control surfaces, unreliable device connectivity states.

### Phase 10 — Proactive Automation
- **Goal:** Add scheduled/proactive tasks and notifications.
- **Files to create/modify:**
  - Create: scheduler/worker infrastructure, automation rules/tasks models, notification channels.
  - Modify: backend orchestration/services, frontend notification/preferences UI.
- **Existing dependencies:** Mature persistence/auth/orchestration/memory foundations (Phases 1-6, often 7-9 depending on triggers).
- **Implementation requirements:** Job queue/scheduler, idempotency, retry/backoff, user consent/preferences, observability.
- **Dependencies on previous phases:** Phases 1-6 minimum.
- **Potential risks:** Unintended actions/spammy behavior, operational complexity, failure recovery challenges.

## 13. Important Commands to Run the Application

> Commands below are based on inspected files (`README.md`, `client/package.json`, `server/server.py`, `server/config.py`). Backend dependency installation is **not fully specified** in-repo (no manifest).

### 13.1 Prerequisites
- Node.js + npm (for `client/package.json` scripts)
- Python 3.x + pip (for Flask backend)
- Ollama installed and running locally, with configured model pulled (default `qwen2.5:7b` per `server/config.py:10`)

### 13.2 Backend (Flask)
```bash
# from repo root
cd server

# create/activate virtual environment (example)
python3 -m venv .venv
source .venv/bin/activate   # macOS/Linux

# install dependencies (no requirements.txt in repo; inferred from imports)
pip install flask flask-cors python-dotenv ollama requests ddgs

# ensure root .env contains required variables (names only): OLLAMA_MODEL, PORT, WEATHER_API_KEY
# server/config.py loads ../.env relative to server/

python server.py
```
- Backend listens on `http://0.0.0.0:${PORT}` (default `8000`) with `debug=True` (`server/config.py:11`, `server/server.py:64-66`).

### 13.3 Frontend (React/Vite)
```bash
# from repo root
cd client
npm install
npm run dev
```
- Vite dev server URL is typically `http://localhost:5173` (Vite default; not hardcoded in config). Frontend posts to `VITE_API_URL` or defaults to `http://localhost:8000` (`client/src/App.tsx:12`).

### 13.4 Lint / Build / Preview (Frontend)
```bash
cd client
npm run lint
npm run build
npm run preview
```
- Build script runs TypeScript build and Vite build (`client/package.json:8`).

## 14. Environment Variable Names Required (Without Values)

| Variable name | Used/declared in | Purpose | Required? | Notes |
|---|---|---|---|---|
| `OLLAMA_MODEL` | `.env.example:5`, `server/config.py:10` | Select Ollama model for chat generation and `/chat` "current model" response path | Optional (has default `qwen2.5:7b`) | Read by config/router/service |
| `PORT` | `.env.example:8`, `server/config.py:11`, `server/server.py:4,65` | Flask server port | Optional (has default `8000`) | Parsed as int in config |
| `WEATHER_API_KEY` | `.env.example:10`, `server/config.py:28`, `server/tools/weather_tool.py:2,49` | OpenWeatherMap API access for weather tool | Required for successful weather lookups; optional for app startup | Tool returns API error message if missing/invalid |
| `VITE_API_URL` | `client/src/App.tsx:12` | Frontend backend base URL override | Optional (defaults to `http://localhost:8000`) | No client `.env*` template found in repo; can be provided via Vite env mechanism |

## 15. Dependencies and Installation Requirements

### 15.1 Frontend Dependencies (Declared)
- **Package manager:** npm (`client/package-lock.json` present)
- **Runtime:** `react`, `react-dom`, `@mui/material`, `@mui/icons-material`, `@emotion/react`, `@emotion/styled` (`client/package.json:12-18`)
- **Development:** `typescript`, `vite`, `@vitejs/plugin-react`, `eslint`, `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-react-refresh`, `globals`, `@types/react`, `@types/react-dom`, `@types/node` (`client/package.json:20-31`)
- **Install:** `cd client && npm install`

### 15.2 Backend Dependencies (Inferred from Source Imports; No Manifest Found)
- **Python packages inferred:**
  - `flask` (`server/server.py:1`)
  - `flask-cors` (`server/server.py:2`)
  - `python-dotenv` (`server/config.py:3`)
  - `ollama` (`server/services/ollama_service.py:1`)
  - `requests` (`server/tools/weather_tool.py:1`)
  - `ddgs` (`server/tools/search_tool.py:1`)
- **Standard library:** `os`, `pathlib`, `json`, `datetime`
- **External runtime/service dependency:** Ollama daemon + local model (used by `ollama.chat`)
- **Install (inferred):** `pip install flask flask-cors python-dotenv ollama requests ddgs`

### 15.3 Database Dependencies / Requirements (Proposed, Not Integrated)
- **PostgreSQL:** 13+ (`dbms/03_schema.sql:2`)
- **Schema script:** `dbms/03_schema.sql` (transactional DDL; may require `gen_random_uuid()` availability)
- **Backend DB driver/ORM:** **None currently declared/used** in `server/`

## 16. HANDOVER CONTEXT FOR CONTINUED DEVELOPMENT

### 16.1 What This Repository Is (Current Reality)
- NEXA AI is an early-stage local prototype with a **React/Vite frontend** and **Flask backend** for single-endpoint chat (`POST /chat`).
- The assistant uses **keyword-based tool routing** for weather/date/search and falls back to **Ollama** for general responses.
- Persistence is currently **JSON-file based and global** (`server/memory/history.json`), not PostgreSQL-backed and not multi-user.
- A substantial **PostgreSQL schema design package** exists in `dbms/`, but it is **not connected** to the running application.

### 16.2 Key Entry Points and Runtime Flow
- **Frontend entry:** `client/index.html` → `client/src/main.tsx` → `client/src/App.tsx`.
- **Primary UI flow:** `ChatInput` -> `App.sendMessage` -> `POST /chat` -> append response -> `ChatWindow` render.
- **Backend entry:** `server/server.py` (`Flask` app, `CORS(app)`, `POST /chat`, `app.run` on `PORT`, debug enabled).
- **Backend decision flow:** `server/router.py:route_message` checks weather/datetime/search/current-model; if no match, `server/services/ollama_service.py:generate_reply` calls Ollama with system prompt + last 20 history + current message.
- **Persistence:** `server/memory/conversation.py` loads/appends `history.json`; `profile_memory.py` and `user_profile.json` exist but are not wired into API/UI.

### 16.3 Important Behavioral Semantics (Do Not Assume Otherwise)
- **Tool-path messages:** On tool match, backend stores assistant tool response but **does not store the user message** (`server/server.py:31-40`).
- **LLM-path messages:** Backend stores user then assistant (`server/server.py:42-54`).
- **History window to LLM:** Last 20 messages only (`server/memory/conversation.py:33`).
- **Conversation model mismatch:** Frontend maintains multiple chats locally in React state only; backend has one global history file and no conversation IDs.
- **Auth/users:** None. Any user/profile separation is future work.

### 16.4 Database Handover (Proposed, Not Live)
- **Design artifacts:** `dbms/01_normalization.md` (3NF rationale), `dbms/02_er_diagram.mmd` (ERD), `dbms/03_schema.sql` (PostgreSQL DDL).
- **Schema intent:** `users`, `ai_models`, `conversations`, `messages`, `user_preferences`, `user_devices`, `tool_integrations`, `tool_invocations` with FKs/checks/indexes/`updated_at` triggers.
- **Integration status:** No backend DB config/driver/queries/migrations. Do **not** claim DB integration is implemented because SQL exists.
- **Migration starting point:** Create backend dependency manifest, DB config/env names, connection layer, migrations/bootstrap process, then adapt conversation/profile/tool persistence to DB entities.

### 16.5 Critical Risks / Technical Debt to Address First
1. **No DB integration and no backend dependency manifest** (reproducibility + architecture gap).
2. **Conversation persistence semantics are inconsistent and non-isolated** (tool-path user omission, global history, frontend/backend mismatch).
3. **Security hardening gaps** (no auth, permissive CORS, debug server config in code, weak validation).
4. **Sensitive/debug logging exposure** in weather tool and debug logs in frontend components.
5. **Documentation/runtime drift** (README endpoints/dependencies vs actual implementation).

### 16.6 Files Another Assistant Should Read First (in order)
1. `server/server.py` — request lifecycle and persistence side effects.
2. `server/router.py` and `server/tools/*.py` — tool routing behavior and limitations.
3. `server/services/ollama_service.py` and `server/memory/conversation.py` — prompt/history construction and storage semantics.
4. `client/src/App.tsx` and `client/src/components/ChatWindow.tsx` / `Sidebar.tsx` / `ChatInput.tsx` — frontend state, API contract, local-only chat history.
5. `dbms/03_schema.sql`, `dbms/01_normalization.md`, `dbms/02_er_diagram.mmd` — intended persistence model for future integration.
6. `.env.example`, `client/package.json`, `README.md` — run/setup expectations (verify against code before acting).

### 16.7 Safe Continuation Notes
- Treat `dbms/` as **target design**, not current runtime truth.
- Preserve existing behavior unless explicitly changing API contracts (frontend expects `{reply}` from `POST /chat`).
- Prioritize a reproducible backend environment manifest and DB integration plan before feature expansion.
- Avoid exposing secrets in logs while debugging weather/Ollama/network issues.

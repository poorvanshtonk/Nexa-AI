# Native "Hey Nexa" / "Hey Alexa" Wake Engine

Local, server-side wake-word and command capture using **Silero VAD** and
**faster-whisper**. The engine runs on the machine hosting the Flask backend,
so the browser microphone can stay closed until "Hey Nexa" or "Hey Alexa" is
actually heard.

Status: implemented (2026-12). Implementation record:
[`JARVIS_CORE_IMPLEMENTATION.md`](JARVIS_CORE_IMPLEMENTATION.md).

---

## 1. Why a server-side engine

Browser `SpeechRecognition` is convenient but has two problems:

1. It is not available in every browser (Firefox, some embedded webviews).
2. Safari (WebKit) requires a user gesture before it can start listening, so a
   purely browser-based "always listening" wake word cannot be truly hands-free.

The native engine solves both: the backend owns the microphone, detects the
wake phrase locally, and transcribes the command. The browser only polls HTTP.
If the engine is disabled or its models cannot load, the client automatically
falls back to browser speech recognition.

> The engine opens the microphone on the **backend host**. On the usual
> single-machine setup (`localhost:8000` + `localhost:5173`) that is the user's
> own microphone. When the backend is deployed remotely, the remote server's
> microphone is used; the client fallback is the right choice in that setup.

---

## 2. Architecture

```mermaid
flowchart LR
    subgraph Browser["Browser (React client)"]
        Session["VoiceSession"]
        Poll["PollingWakeDetector"]
        Speech["WebSpeechWakeWordDetector<br/>(fallback)"]
        UI["VoiceControl / VoiceOverlay"]
    end

    subgraph Server["Flask backend"]
        Route["GET /voice/wake<br/>POST /voice/wake/stop"]
        Wake["services/native_wake.py"]
        VAD["Silero VAD<br/>(openwakeword.vad)"]
        Whisper["faster-whisper<br/>base.en"]
    end

    subgraph Host["Backend host"]
        Mic["16 kHz int16 microphone"]
    end

    UI --> Session
    Session --> Poll
    Session -.->|"engine unavailable"| Speech
    Poll -->|"poll every 400 ms"| Route
    Route --> Wake
    Wake --> Mic
    Wake --> VAD
    Wake -->|"candidate utterance"| Whisper
```

### 2.1 Audio pipeline

| Stage | Detail |
|---|---|
| Capture | `sounddevice.InputStream`, 16 kHz, mono, int16, 960-sample blocks (60 ms). |
| VAD | Silero VAD via `openwakeword.vad.VAD`; 480-sample internal frames, threshold `WAKE_VAD_THRESHOLD` (default `0.42`). |
| Utterance assembly | 300 ms pre-roll, 540 ms trailing silence ends a wake utterance, 2 s silence ends a command. |
| Transcription | `faster-whisper` `base.en`, CPU, `int8`, `language="en"`, `beam_size=5`, without a wake-word prompt that can cause hallucinated detections. |
| Wake matching | Regex variants for `Hey Nexa`/`Nexa` and `Hey Alexa`/`Alexa`, plus common Nexa/Alexa mishearings such as `heenexa`. |
| Command extraction | Text after the matched wake phrase, e.g. `"Hey Alexa, what's the weather?"` → `"what's the weather?"`. |

Inference runs on a dedicated worker thread; the audio callback only copies
frames into a bounded queue (150 blocks ≈ 9 s), so Flask request handling is
never blocked by VAD or Whisper.

---

## 3. Lifecycle and state machine

```mermaid
stateDiagram-v2
    [*] --> Stopped
    Stopped --> Loading: first authenticated poll
    Loading --> Listening: models ready
    Loading --> Stopped: dependency/model error
    Listening --> CapturingCommand: "Hey Nexa" heard
    Listening --> Listening: other speech
    CapturingCommand --> CommandReady: command transcribed
    CapturingCommand --> Cancelled: 2 s without speech
    CapturingCommand --> Cancelled: silence produces empty text
    CommandReady --> Stopped: command consumed
    Stopped --> FollowUp: reply finished
    FollowUp --> CommandReady: follow-up command transcribed
    FollowUp --> Listening: 2 s without speech
    Cancelled --> Stopped: cancel consumed
    Stopped --> Loading: client keeps polling
    Listening --> Stopped: /voice/wake/stop, idle watchdog, logout, or tab close
```

Key design points:

- The mic opens **lazily** on the first authenticated `GET /voice/wake` and
  stays open only while the client keeps polling.
- A bare "Hey Nexa" is reported immediately (`detected: true`,
  `capturing_command: true`); the command arrives in a later poll.
- "Hey Nexa, <command>" in one utterance returns `detected` **and** `command`
  in the same response.
- A command or cancel response makes the server call `stop()` before replying,
  so the system mic is released during thinking/TTS.
- After TTS, the client opens a command-only follow-up window. Follow-ups do
  not need the wake phrase; two seconds of silence closes that window and
  returns to wake-word standby.
- The watchdog closes the mic after `WAKE_IDLE_TIMEOUT` seconds without polls
  (default 6 s). `POST /voice/wake/stop` closes it immediately.

Concurrency guard: `start()` and `stop()` share a lock so overlapping polls
cannot open two microphone streams. VAD/Whisper model instances are cached
for the process lifetime, but reset per session.

---

## 4. HTTP contract

Both routes require `Authorization: Bearer <JWT>`.

### 4.1 `GET /voice/wake`

Query: `active=false` (or `0` / `no`) reports status **without** starting the
mic. Default is active. `mode=command` starts command-only capture for a
post-reply follow-up.

Response envelope (`{ "success": true, "data": { ... } }`):

```json
{
  "enabled": true,
  "available": true,
  "starting": false,
  "detected": false,
  "capturing_command": false,
  "command": null,
  "cancelled": false,
  "last_error": null,
  "engine": "vad_whisper",
  "model": "whisper:base.en"
}
```

| Field | Meaning |
|---|---|
| `enabled` | Engine is running and models are ready. |
| `available` | Models/dependencies are loaded (may be true while stopped). |
| `starting` | Worker is loading dependencies/models. |
| `detected` | One-shot wake signal, consumed by this response. |
| `capturing_command` | Server is listening for the command. |
| `command` | One-shot transcribed command, consumed by this response. |
| `cancelled` | One-shot "wake had no command" signal. |
| `last_error` | Human-readable setup/load/mic error, or `null`. |
| `engine` | Always `vad_whisper`. |
| `model` | `whisper:<WHISPER_WAKE_MODEL>`. |

### 4.2 `POST /voice/wake/stop`

Stops the listener, closes the system microphone, clears pending state, and
returns the same status shape. Idempotent.

---

## 5. Frontend integration

| Client state | Detector |
|---|---|
| Wake phrase `Hey Nexa`, `Nexa`, `Hey Alexa`, or `Alexa`, engine expected | `PollingWakeDetector` (native engine) |
| Native engine reports `enabled: false` after load settles | Automatic fallback to `WebSpeechWakeWordDetector` |
| Wake phrase `Hey Jarvis` or `Computer` | `WebSpeechWakeWordDetector` |
| No speech recognition and non-native phrase | Visible error; mic button remains push-to-talk |
| No speech recognition and native phrase but engine unavailable | Visible error; mic button remains push-to-talk |

`PollingWakeDetector`:

- Polls every 400 ms with an in-flight guard.
- Consumes `detected` once → `onWake()` (UI moves to *listening*).
- Consumes `command` → `onCommand()` (UI moves to *thinking* and sends the turn).
- Consumes `cancelled` → `onCancelled()` (back to wake standby).
- After TTS, starts command-only capture (`mode=command`) so follow-ups do not
  need a wake phrase; two seconds of silence returns to wake standby.
- Detects `enabled: false` with no active event → `onUnavailable()`, which
  switches the session to the browser detector when possible.
- Stops polling and POSTs `/voice/wake/stop` when the session leaves wake mode.

Lifecycle hooks that release the mic: voice toggled off, logout
(`stopNativeWake()`), `pagehide` / `beforeunload` (`keepalive` POST), and the
server-side idle watchdog.

---

## 6. Configuration

| Variable | Default | Purpose |
|---|---|---|
| `VOICE_WAKE_ENABLED` | `false` | Master switch. Set to `true` to allow the native engine. |
| `WHISPER_WAKE_MODEL` | `base.en` | faster-whisper model name or local path. |
| `WAKE_VAD_THRESHOLD` | `0.42` | Silero speech probability threshold. |
| `WAKE_WORD_COOLDOWN` | `2.5` | Seconds between accepted wake detections. |
| `WAKE_IDLE_TIMEOUT` | `6` | Seconds without a poll before the mic is closed. |

`WAKE_WORD_MODEL` and `WAKE_WORD_THRESHOLD` from the previous openWakeWord
implementation are **ignored**; update existing `.env` files to the new names.

---

## 7. Installation and smoke test

The engine is optional so the base backend stays lightweight.

```bash
pip install sounddevice faster-whisper openwakeword onnxruntime numpy
# .env
VOICE_WAKE_ENABLED=true
# optional:
WHISPER_WAKE_MODEL=base.en
WAKE_VAD_THRESHOLD=0.42
```

Live smoke test without the UI:

```bash
VOICE_WAKE_ENABLED=true python server/services/native_wake.py
```

Say "Hey Alexa, what's the weather?" or "Hey Nexa, what's the weather?" and
expect output like:

```text
detected=True command="what's the weather?" cancelled=False
```

The first run may download the `base.en` model from Hugging Face. Subsequent
runs use the local cache. Press `Ctrl+C` to stop; the mic is released in a
`finally` block.

---

## 8. Tests

`tests/test_voice_wake.py` covers:

- Wake phrase variants and false positives, plus command extraction.
- `status()` reporting the engine/model and disabled state.
- `consume_status()` command/cancel/detection transitions and mic release.
- Endpoint authentication, `active=false`, and stop behavior.
- int16 stream parameters (16 kHz, mono, 960 blocks) with a fake device.
- A VAD-gated worker run that emits a simulated "hey nexa" transcription.

```bash
.venv/bin/python -m pytest tests/test_voice_wake.py -q
cd client && npx tsc -b --pretty false
```

Live microphone validation still requires a machine with a mic and the
optional dependencies installed. The unit tests use fake audio devices and
fake Whisper output; they do not prove recognition accuracy on real speech.

---

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Client silently uses browser speech | `VOICE_WAKE_ENABLED` not true, deps missing, model download failed, or mic open failed | Check `last_error` from `GET /voice/wake`; install optional deps; check server logs. |
| `Voice engine dependencies missing` | `faster-whisper` / `openwakeword` / `sounddevice` not installed in the server venv | Install the optional packages listed above. |
| `Could not load speech wake model` | No network for the first `base.en` download, or an unsupported model name | Pre-download the model or set `WHISPER_WAKE_MODEL` to a local path. |
| `Could not open microphone` | OS mic permission denied or device busy | Grant the backend/Python process microphone access; close other audio apps. |
| Wake fires but no command arrives | User paused longer than 2 s, or speech was too quiet/empty | Repeat the wake phrase and speak within the wait window. |
| Wake responds to any mention of "Nexa" or "Alexa" | Bare brand names are intentional wake variants | Use a browser-only phrase if bare-name wake detection is undesirable. |

---

## 10. Limitations and privacy

- CPU-only `base.en` is chosen to improve wake/command recognition while
  remaining practical for local inference. Set `WHISPER_WAKE_MODEL` to a
  smaller model if latency is more important than accuracy.
- Wake matching is English-centric (`nexa` + common mishearings).
- Audio is processed in memory and never persisted. Only the transcribed
  command is returned to the client and sent to `POST /chat`.
- The engine is shared process-wide: multiple authenticated clients polling
  the same backend will share one microphone session.
- Browser fallback requires internet in Chrome/Edge; native inference does not
  once the model is cached.

---

## Related documentation

- [`CURRENT_SYSTEM_STATE.md`](../CURRENT_SYSTEM_STATE.md) — system overview and
  API reference.
- [`docs/JARVIS_CORE_IMPLEMENTATION.md`](JARVIS_CORE_IMPLEMENTATION.md) —
  implementation record and frontend voice lifecycle.
- [`docs/NEXA_IMPLEMENTATION_LOG.md`](NEXA_IMPLEMENTATION_LOG.md) — dated
  change log.

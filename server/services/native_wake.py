"""Native wake-word and command speech listener using Silero VAD + faster-whisper.

Runs locally on the machine hosting the backend so browsers like Safari do not
require a user click to wake up on "Hey Nexa" or "Hey Alexa". Opens the microphone only while
an authenticated client actively polls /voice/wake, immediately releases the
mic once a command finishes (or on stop / idle timeout), and captures audio
frames on CoreAudio's callback while running inference on a background thread.
"""

from __future__ import annotations

import logging
import os
import queue
import re
import threading
import time
from collections import deque
from typing import Any, Optional

logger = logging.getLogger(__name__)

_WAKE_PATTERN = re.compile(
    r"(?i)\b(?:"
    r"(?:hey|hi|ok|okay|he)[\s,.-]+(?:nexa|neksa|nexia|nixa|nexus|next\s+a|alexa)"
    r"|henexa"
    r"|heenexa"
    r"|nexa"
    r"|next[\s,.-]+a"
    r"|alexa"
    r")\b[\s,.:;!?-]*"
)

_SAMPLE_RATE = 16000
_BLOCK_SIZE = 960  # 60ms @ 16kHz (exact 2x480 Silero VAD frame size)
_PRE_ROLL_FRAMES = 5  # ~300ms pre-roll so the start of "Hey" is never clipped
_WAKE_SILENCE_FRAMES = 9  # ~540ms silence ends a wake utterance
_WAKE_MAX_FRAMES = 42  # ~2.5s max before checking an ongoing long utterance
_CMD_SILENCE_FRAMES = 34  # ~2s silence ends a command or follow-up utterance
_CMD_WAIT_TIMEOUT = 2.0  # seconds to wait for a command after wake/follow-up starts
_CMD_MAX_SECONDS = 14.0


def is_enabled_in_env() -> bool:
    return os.getenv("VOICE_WAKE_ENABLED", "false").strip().lower() in {"1", "true", "yes"}


def _idle_timeout_seconds() -> float:
    try:
        return max(2.0, float(os.getenv("WAKE_IDLE_TIMEOUT", "6")))
    except ValueError:
        return 6.0


def matches_wake_phrase(text: str) -> bool:
    if not text or not text.strip():
        return False
    return bool(_WAKE_PATTERN.search(text))


def extract_command_after_wake(text: str) -> str:
    if not text or not text.strip():
        return ""
    match = _WAKE_PATTERN.search(text)
    if not match:
        return ""
    return text[match.end() :].strip()


_lock = threading.Lock()
_start_lock = threading.Lock()
_detected = False
_capturing_command = False
_command_text: Optional[str] = None
_cancelled = False
_started = False
_available = False
_loading = False
_error: Optional[str] = None
_whisper_model = None
_vad_model = None
_stream = None
_audio_queue: Optional[queue.Queue] = None
_worker_stop: Optional[threading.Event] = None
_worker_thread: Optional[threading.Thread] = None
_watchdog_stop: Optional[threading.Event] = None
_watchdog_thread: Optional[threading.Thread] = None
_last_poll_at: float = 0.0
_last_fire: float = 0.0


def _load_models():
    """Load Silero VAD and the configured faster-whisper model (cached across restarts)."""
    global _whisper_model, _vad_model, _available, _loading, _error
    with _lock:
        if _whisper_model is not None and _vad_model is not None:
            _available = True
            _loading = False
            return _vad_model, _whisper_model

    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
        from openwakeword.vad import VAD  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _error = f"Voice engine dependencies missing: {exc}"
            _available = False
            _loading = False
        logger.warning(_error)
        return None, None

    try:
        vad = VAD()
        model_name = os.getenv("WHISPER_WAKE_MODEL", "base.en").strip() or "base.en"
        try:
            whisper = WhisperModel(
                model_name,
                device="cpu",
                compute_type="int8",
                local_files_only=True,
            )
        except Exception:
            whisper = WhisperModel(
                model_name,
                device="cpu",
                compute_type="int8",
                local_files_only=False,
            )
        with _lock:
            _vad_model = vad
            _whisper_model = whisper
            _available = True
            _loading = False
            _error = None
        logger.info("Loaded local wake engine (Silero VAD + faster-whisper %s)", model_name)
        return vad, whisper
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _error = f"Could not load speech wake model: {exc}"
            _available = False
            _loading = False
        logger.warning(_error)
        return None, None


def _transcribe(whisper, np, pcm_chunks: list) -> str:
    if not pcm_chunks:
        return ""
    pcm = np.concatenate(pcm_chunks)
    if pcm.size < _SAMPLE_RATE // 5:  # < 200ms audio
        return ""
    audio = pcm.astype(np.float32) / 32768.0
    try:
        segments, _ = whisper.transcribe(
            audio,
            language="en",
            vad_filter=False,
            beam_size=5,
            condition_on_previous_text=False,
        )
        return " ".join(seg.text.strip() for seg in segments if seg.text).strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Whisper transcription failed: %s", exc)
        return ""


def status() -> dict[str, Any]:
    model_name = os.getenv("WHISPER_WAKE_MODEL", "base.en").strip() or "base.en"
    with _lock:
        started = bool(_started)
        available = bool(_available)
        loading = bool(_loading)
        error = _error
        capturing = bool(_capturing_command)
    if not started and not loading and not is_enabled_in_env():
        error = error or "Native wake engine is disabled (set VOICE_WAKE_ENABLED=true)."
    return {
        "enabled": bool(started and available),
        "available": available,
        "starting": loading,
        "detected": False,
        "capturing_command": capturing,
        "command": None,
        "cancelled": False,
        "last_error": error,
        "engine": "vad_whisper",
        "model": f"whisper:{model_name}",
    }


def consume() -> bool:
    """Return and clear a pending wake signal."""
    global _detected
    with _lock:
        value = _detected
        _detected = False
    return value


def consume_status(ensure_active: bool = True, command_only: bool = False) -> dict[str, Any]:
    """Poll wake + command capture state; lazily starts mic when active."""
    global _last_poll_at, _command_text, _cancelled
    with _lock:
        _last_poll_at = time.monotonic()

    if ensure_active and is_enabled_in_env():
        with _lock:
            already_started = _started
            still_loading = _loading
            has_pending = _detected or _cancelled or _command_text is not None or _capturing_command
        if not already_started and not still_loading and not has_pending:
            if command_only:
                start(command_only=True)
            else:
                start()

    detected = consume()
    with _lock:
        command = _command_text
        _command_text = None
        cancelled = _cancelled
        _cancelled = False
        capturing = _capturing_command
        was_running = bool(_started and _available)

    # Release the system mic as soon as the command is delivered, the wake
    # attempt is cancelled, or a bare detection has no command capture pending.
    if command is not None or cancelled or (detected and not capturing):
        stop()

    payload = status()
    payload["detected"] = detected
    payload["command"] = command
    payload["cancelled"] = cancelled
    payload["capturing_command"] = capturing
    if (detected or command is not None) and was_running:
        payload["enabled"] = True
    return payload


def _start_watchdog() -> None:
    global _watchdog_stop, _watchdog_thread
    if _watchdog_thread is not None and _watchdog_thread.is_alive():
        return

    stop_event = threading.Event()
    _watchdog_stop = stop_event

    def _watch() -> None:
        timeout = _idle_timeout_seconds()
        while not stop_event.wait(1.0):
            with _lock:
                if not _started:
                    break
                elapsed = time.monotonic() - _last_poll_at
            if elapsed > timeout:
                logger.info("Native wake listener idle for %.1fs; closing system mic", elapsed)
                stop()
                break

    thread = threading.Thread(target=_watch, name="nexa-wake-watchdog", daemon=True)
    _watchdog_thread = thread
    thread.start()


def _run_worker(
    audio_q: queue.Queue,
    stop_event: threading.Event,
    command_only: bool = False,
) -> None:
    global _detected, _capturing_command, _command_text, _cancelled, _last_fire
    import numpy as np  # type: ignore[import-not-found]

    vad, whisper = _load_models()
    if vad is None or whisper is None:
        # Dependencies or models failed: release the microphone immediately so
        # the client can fall back to browser speech recognition.
        logger.warning("Wake engine unavailable; closing the system microphone")
        stop()
        return

    try:
        vad.reset_states()
    except Exception:  # noqa: BLE001
        pass

    vad_threshold = float(os.getenv("WAKE_VAD_THRESHOLD", "0.42"))
    cooldown = float(os.getenv("WAKE_WORD_COOLDOWN", "2.5"))

    pre_roll: deque = deque(maxlen=_PRE_ROLL_FRAMES)
    speech_chunks: list = []
    in_speech = False
    silence_frames = 0
    mode = "command" if command_only else "wake"
    command_started_at = time.monotonic() if command_only else 0.0
    command_had_speech = False
    wake_checked_long = False

    logger.info("Hey Nexa speech listener worker ready")

    while not stop_event.is_set():
        try:
            frame = audio_q.get(timeout=0.2)
        except queue.Empty:
            if mode == "command" and not command_had_speech:
                if time.monotonic() - command_started_at > _CMD_WAIT_TIMEOUT:
                    logger.info("Command wait timed out after wake; returning to standby")
                    with _lock:
                        _capturing_command = False
                        _cancelled = True
                    mode = "wake"
                    speech_chunks.clear()
                    in_speech = False
                    silence_frames = 0
            continue

        try:
            vad_score = float(vad.predict(frame, frame_size=480))
        except Exception as exc:  # noqa: BLE001
            logger.debug("VAD predict error: %s", exc)
            continue

        is_speech = vad_score >= vad_threshold

        if mode == "wake":
            if not in_speech:
                pre_roll.append(frame)
                if is_speech:
                    in_speech = True
                    silence_frames = 0
                    wake_checked_long = False
                    speech_chunks = list(pre_roll)
            else:
                speech_chunks.append(frame)
                if is_speech:
                    silence_frames = 0
                else:
                    silence_frames += 1

                # If user speaks continuously past ~2.4s without pausing, check prefix for "Hey Nexa".
                if not wake_checked_long and len(speech_chunks) >= _WAKE_MAX_FRAMES:
                    wake_checked_long = True
                    prefix_text = _transcribe(whisper, np, speech_chunks)
                    if matches_wake_phrase(prefix_text):
                        now = time.monotonic()
                        if now - _last_fire >= cooldown:
                            _last_fire = now
                            logger.info("Wake detected mid-utterance: %r", prefix_text)
                            with _lock:
                                _detected = True
                                _capturing_command = True
                            mode = "command"
                            command_started_at = now
                            command_had_speech = True
                            silence_frames = 0
                            continue

                if silence_frames >= _WAKE_SILENCE_FRAMES:
                    utterance_chunks = speech_chunks
                    speech_chunks = []
                    in_speech = False
                    silence_frames = 0
                    pre_roll.clear()
                    vad.reset_states()

                    text = _transcribe(whisper, np, utterance_chunks)
                    if not text:
                        continue
                    logger.debug("Wake check transcript: %r", text)
                    if matches_wake_phrase(text):
                        now = time.monotonic()
                        if now - _last_fire < cooldown:
                            continue
                        _last_fire = now
                        trailing = extract_command_after_wake(text)
                        if trailing:
                            logger.info("Wake + command captured: %r -> %r", text, trailing)
                            with _lock:
                                _detected = True
                                _capturing_command = False
                                _command_text = trailing
                            # Drain queue and await stop/restart
                            break
                        logger.info("Wake detected (%r); listening for command...", text)
                        with _lock:
                            _detected = True
                            _capturing_command = True
                        mode = "command"
                        command_started_at = now
                        command_had_speech = False

        else:  # mode == "command"
            now = time.monotonic()
            if not command_had_speech:
                pre_roll.append(frame)
                if is_speech:
                    command_had_speech = True
                    in_speech = True
                    silence_frames = 0
                    speech_chunks = list(pre_roll)
                elif now - command_started_at > _CMD_WAIT_TIMEOUT:
                    logger.info("No command spoken after wake")
                    with _lock:
                        _capturing_command = False
                        _cancelled = True
                    break
            else:
                speech_chunks.append(frame)
                if is_speech:
                    silence_frames = 0
                else:
                    silence_frames += 1

                if (
                    silence_frames >= _CMD_SILENCE_FRAMES
                    or (now - command_started_at) >= _CMD_MAX_SECONDS
                ):
                    text = _transcribe(whisper, np, speech_chunks)
                    cleaned = extract_command_after_wake(text) if matches_wake_phrase(text) else text
                    cleaned = cleaned.strip()
                    logger.info("Captured voice command: %r", cleaned)
                    with _lock:
                        _capturing_command = False
                        if cleaned:
                            _command_text = cleaned
                        else:
                            _cancelled = True
                    break


def start(command_only: bool = False) -> bool:
    """Start background microphone + speech wake listener."""
    if not is_enabled_in_env():
        logger.info("Native wake listener disabled (VOICE_WAKE_ENABLED is not true)")
        return False
    # Concurrent polls must not open two microphone streams.
    if not _start_lock.acquire(timeout=2.0):
        logger.debug("Wake engine start already in progress")
        return False
    try:
        return _start_locked(command_only)
    finally:
        _start_lock.release()


def _start_locked(command_only: bool = False) -> bool:
    global _started, _error, _stream, _audio_queue, _worker_stop, _worker_thread, _last_poll_at
    global _detected, _capturing_command, _command_text, _cancelled, _loading

    with _lock:
        _last_poll_at = time.monotonic()
        if _started and _stream is not None:
            return True
        _detected = False
        _capturing_command = command_only
        _command_text = None
        _cancelled = False
        _error = None

    try:
        import numpy as np  # type: ignore[import-not-found]
        import sounddevice as sd  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _error = f"Audio dependencies missing: {exc}"
            _loading = False
        logger.warning(_error)
        return False

    audio_q: queue.Queue = queue.Queue(maxsize=150)
    worker_stop = threading.Event()
    worker = threading.Thread(
        target=_run_worker,
        args=(audio_q, worker_stop, command_only),
        name="nexa-wake-worker",
        daemon=True,
    )

    def audio_callback(indata, _frames, _time, _status) -> None:
        try:
            pcm = np.asarray(indata[:, 0], dtype=np.int16).copy()
            audio_q.put_nowait(pcm)
        except queue.Full:
            pass
        except Exception as exc:  # noqa: BLE001
            logger.debug("Audio callback dropped frame: %s", exc)

    try:
        stream = sd.InputStream(
            samplerate=_SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=_BLOCK_SIZE,
            callback=audio_callback,
        )
        with _lock:
            _loading = _vad_model is None or _whisper_model is None
        worker.start()
        stream.start()
        with _lock:
            _audio_queue = audio_q
            _worker_stop = worker_stop
            _worker_thread = worker
            _stream = stream
            _started = True
            _last_poll_at = time.monotonic()
        _start_watchdog()
        logger.info("Native wake listener started for 'Hey Nexa'")
        return True
    except Exception as exc:  # noqa: BLE001
        worker_stop.set()
        try:
            stream.close()  # type: ignore[possibly-undefined]
        except Exception:  # noqa: BLE001
            pass
        with _lock:
            _error = f"Could not open microphone: {exc}"
            _loading = False
            _started = False
        logger.warning(_error)
        return False


def stop() -> None:
    """Stop the listener and release the system microphone."""
    with _start_lock:
        _stop_locked()


def _stop_locked() -> None:
    global _started, _stream, _detected, _capturing_command, _cancelled, _command_text, _loading
    global _worker_stop, _worker_thread, _watchdog_stop, _watchdog_thread, _audio_queue

    with _lock:
        watchdog_stop = _watchdog_stop
        _watchdog_stop = None
        _watchdog_thread = None
        worker_stop = _worker_stop
        _worker_stop = None
        worker_thread = _worker_thread
        _worker_thread = None
        _audio_queue = None
        stream = _stream
        _stream = None
        _started = False
        _loading = False
        _detected = False
        _capturing_command = False
        _cancelled = False
        _command_text = None

    if watchdog_stop is not None:
        watchdog_stop.set()
    if worker_stop is not None:
        worker_stop.set()

    if stream is not None:
        try:
            stream.stop()
            stream.close()
        except Exception:  # noqa: BLE001
            pass
        logger.info("Native wake listener stopped; system mic closed")

    if worker_thread is not None and worker_thread is not threading.current_thread():
        worker_thread.join(timeout=1.5)


def _cli() -> None:
    """Live smoke test: say "Hey Nexa ..." or "Hey Alexa ..." and watch stdout."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    os.environ.setdefault("VOICE_WAKE_ENABLED", "true")
    if not start():
        print(f"Could not start the wake engine: {status().get('last_error')}")
        raise SystemExit(1)
    print("Listening for 'Hey Nexa' or 'Hey Alexa'... press Ctrl+C to stop.")
    try:
        while True:
            payload = consume_status()
            if payload.get("detected") or payload.get("command") or payload.get("cancelled"):
                print(
                    f"detected={payload.get('detected')} "
                    f"command={payload.get('command')!r} "
                    f"cancelled={payload.get('cancelled')}"
                )
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        stop()


if __name__ == "__main__":
    _cli()

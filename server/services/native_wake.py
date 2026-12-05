"""Optional native wake-word listener.

Runs on the machine hosting the backend, so the browser does not need an
always-open microphone. The browser polls /voice/wake and only opens its mic
after a wake signal. Disabled unless VOICE_WAKE_ENABLED=true and a model is
configured, because no wake-word engine is installed by default.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any, Optional

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_detected = False
_started = False
_available = False
_error: Optional[str] = None
_model = None
_audio_interface = None
_stream = None


def _set_detected() -> None:
    global _detected
    with _lock:
        _detected = True


def consume() -> bool:
    """Return and clear a pending wake signal (one browser consumes it)."""
    global _detected
    with _lock:
        value = _detected
        _detected = False
    return value


def status() -> dict[str, Any]:
    global _available, _error, _started
    return {
        "enabled": bool(_started and _available),
        "available": bool(_available),
        "detected": False,  # fresh detections must be read via consume()
        "last_error": _error,
        "model": os.getenv("WAKE_WORD_MODEL", ""),
    }


def consume_status() -> dict[str, Any]:
    payload = status()
    payload["detected"] = consume()
    return payload


def start() -> None:
    """Start listening in the background if explicitly enabled and possible."""
    global _started, _available, _error, _model, _audio_interface, _stream

    if os.getenv("VOICE_WAKE_ENABLED", "false").strip().lower() not in {"1", "true", "yes"}:
        logger.info("Native wake listener disabled (VOICE_WAKE_ENABLED is not true)")
        return
    if _started:
        return

    model_path = os.getenv("WAKE_WORD_MODEL", "").strip()
    if not model_path:
        _error = "WAKE_WORD_MODEL is not set; native wake word cannot start."
        logger.warning(_error)
        return

    try:
        import sounddevice as sd  # type: ignore[import-not-found]
        from openwakeword.model import Model  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001 - optional dependency
        _error = f"Wake-word engine not installed: {exc}"
        logger.warning(_error)
        return

    try:
        wake_model = Model(wakeword_models=[model_path], inference_framework="onnx")
        _model = wake_model
        _available = True
        _error = None
    except Exception as exc:  # noqa: BLE001
        _error = f"Could not load wake model: {exc}"
        logger.warning(_error)
        return

    sample_rate = 16000
    block_size = 1280
    threshold = float(os.getenv("WAKE_WORD_THRESHOLD", "0.5"))
    cooldown = float(os.getenv("WAKE_WORD_COOLDOWN", "4"))
    last_fire = 0.0

    def audio_callback(indata, _frames, _time, _status) -> None:
        nonlocal last_fire
        try:
            scores = wake_model.predict(indata[:, 0])
            score = max(float(value) for value in scores.values()) if scores else 0.0
            now = time.monotonic()
            if score >= threshold and now - last_fire >= cooldown:
                last_fire = now
                _set_detected()
        except Exception as exc:  # noqa: BLE001 - never kill the audio thread
            logger.warning("Wake inference failed: %s", exc)

    try:
        _audio_interface = sd
        _stream = sd.InputStream(
            samplerate=sample_rate,
            channels=1,
            blocksize=block_size,
            callback=audio_callback,
        )
        _stream.start()
        _started = True
        logger.info("Native wake listener started with model %s", model_path)
    except Exception as exc:  # noqa: BLE001
        _error = f"Could not open microphone: {exc}"
        logger.warning(_error)


def stop() -> None:
    global _started, _stream
    if _stream is not None:
        try:
            _stream.stop()
            _stream.close()
        except Exception:  # noqa: BLE001
            pass
        _stream = None
    _started = False

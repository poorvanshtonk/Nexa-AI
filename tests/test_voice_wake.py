import os
import queue
import sys
import threading
import time
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

import server as server_module  # noqa: E402
from services import native_wake  # noqa: E402
from utils import auth as auth_module  # noqa: E402
from utils.auth import create_access_token  # noqa: E402


class FakeUser:
    user_id = "11111111-1111-1111-1111-111111111111"

    def to_profile_dict(self):
        return {"user_id": self.user_id, "name": "Test", "email": None, "city": None}


def _reset_engine() -> None:
    native_wake.stop()
    with native_wake._lock:
        native_wake._started = False
        native_wake._available = False
        native_wake._loading = False
        native_wake._error = None
        native_wake._detected = False
        native_wake._capturing_command = False
        native_wake._command_text = None
        native_wake._cancelled = False
        native_wake._last_fire = 0.0


class WakePhraseTests(unittest.TestCase):
    def test_matches_hey_nexa_and_variants(self):
        for text in (
            "Hey Nexa",
            "hey, nexa!",
            "Nexa",
            "hey nexus",
            "hi neksa",
            "okay nexia",
            "next a",
            "Hey Alexa",
            "Alexa",
            "Heenexa",
            "Hey Nexa what's the weather",
            "Hey Alexa what's the weather",
        ):
            with self.subTest(text=text):
                self.assertTrue(native_wake.matches_wake_phrase(text))

    def test_rejects_non_wake_speech(self):
        for text in ("hello there", "next up", "", "   "):
            with self.subTest(text=text):
                self.assertFalse(native_wake.matches_wake_phrase(text))

    def test_bare_brand_name_is_a_wake_phrase(self):
        self.assertTrue(native_wake.matches_wake_phrase("nexa is a brand"))

    def test_extracts_command_after_wake_phrase(self):
        self.assertEqual(
            native_wake.extract_command_after_wake("Hey Nexa, what's the weather?"),
            "what's the weather?",
        )
        self.assertEqual(
            native_wake.extract_command_after_wake("next a what's the weather?"),
            "what's the weather?",
        )
        self.assertEqual(
            native_wake.extract_command_after_wake("Hey Alexa, what's the weather?"),
            "what's the weather?",
        )
        self.assertEqual(
            native_wake.extract_command_after_wake("Heenexa what's the weather?"),
            "what's the weather?",
        )
        self.assertEqual(native_wake.extract_command_after_wake("Hey Nexa"), "")
        self.assertEqual(native_wake.extract_command_after_wake("just talking"), "")


class NativeWakeStateTests(unittest.TestCase):
    def setUp(self):
        _reset_engine()
        self.addCleanup(_reset_engine)

    def test_status_reports_vad_whisper_engine(self):
        with patch.dict(os.environ, {"VOICE_WAKE_ENABLED": "false", "WHISPER_WAKE_MODEL": "tiny.en"}):
            status = native_wake.status()
        self.assertEqual(status["engine"], "vad_whisper")
        self.assertEqual(status["model"], "whisper:tiny.en")
        self.assertFalse(status["enabled"])
        self.assertIn("VOICE_WAKE_ENABLED", status["last_error"] or "")

    def test_consume_status_stops_mic_after_detection(self):
        with patch.object(native_wake, "is_enabled_in_env", return_value=True), \
             patch.object(native_wake, "start", return_value=True) as start_mock, \
             patch.object(native_wake, "stop") as stop_mock:
            native_wake._started = True
            native_wake._available = True
            native_wake._detected = True
            payload = native_wake.consume_status(ensure_active=True)

        self.assertTrue(payload["detected"])
        self.assertTrue(payload["enabled"])
        start_mock.assert_not_called()
        stop_mock.assert_called_once()

    def test_consume_status_keeps_mic_open_while_capturing_command(self):
        with patch.object(native_wake, "is_enabled_in_env", return_value=True), \
             patch.object(native_wake, "start", return_value=True) as start_mock, \
             patch.object(native_wake, "stop") as stop_mock:
            native_wake._started = True
            native_wake._available = True
            native_wake._detected = True
            native_wake._capturing_command = True
            payload = native_wake.consume_status(ensure_active=True)

        self.assertTrue(payload["detected"])
        self.assertTrue(payload["capturing_command"])
        self.assertFalse(payload["cancelled"])
        start_mock.assert_not_called()
        stop_mock.assert_not_called()

    def test_consume_status_delivers_command_and_stops_mic(self):
        with patch.object(native_wake, "is_enabled_in_env", return_value=True), \
             patch.object(native_wake, "start", return_value=True) as start_mock, \
             patch.object(native_wake, "stop") as stop_mock:
            native_wake._started = True
            native_wake._available = True
            native_wake._detected = True
            native_wake._command_text = "what's the weather"
            payload = native_wake.consume_status(ensure_active=True)

        self.assertTrue(payload["detected"])
        self.assertEqual(payload["command"], "what's the weather")
        start_mock.assert_not_called()
        stop_mock.assert_called_once()

    def test_consume_status_reports_cancel_and_stops_mic(self):
        with patch.object(native_wake, "is_enabled_in_env", return_value=True), \
             patch.object(native_wake, "start", return_value=True), \
             patch.object(native_wake, "stop") as stop_mock:
            native_wake._started = True
            native_wake._available = True
            native_wake._cancelled = True
            payload = native_wake.consume_status(ensure_active=True)

        self.assertTrue(payload["cancelled"])
        self.assertIsNone(payload["command"])
        stop_mock.assert_called_once()

    def test_consume_status_starts_command_only_capture(self):
        with patch.object(native_wake, "is_enabled_in_env", return_value=True), \
             patch.object(native_wake, "start", return_value=True) as start_mock:
            native_wake.consume_status(command_only=True)

        start_mock.assert_called_once_with(command_only=True)


class VoiceWakeEndpointTests(unittest.TestCase):
    def setUp(self):
        self.user = FakeUser()
        repo = SimpleNamespace(get_by_id=lambda user_id: self.user)
        for target in (auth_module, server_module):
            patcher = patch.object(target, "session_scope", side_effect=lambda: nullcontext(object()))
            patcher.start()
            self.addCleanup(patcher.stop)
            patcher = patch.object(target, "UserRepository", return_value=repo)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = server_module.app.test_client()
        self.headers = {"Authorization": f"Bearer {create_access_token(self.user.user_id)}"}

    def test_wake_endpoint_requires_auth(self):
        self.assertEqual(self.client.get("/voice/wake").status_code, 401)
        self.assertEqual(self.client.post("/voice/wake/stop").status_code, 401)

    def test_wake_endpoint_returns_native_status_and_consumes_signal(self):
        signal = {
            "enabled": True,
            "available": True,
            "starting": False,
            "detected": True,
            "last_error": None,
            "engine": "vad_whisper",
            "model": "whisper:tiny.en",
        }
        with patch.object(server_module.native_wake, "consume_status", return_value=signal) as consumed:
            response = self.client.get("/voice/wake", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"], signal)
        consumed.assert_called_once_with(ensure_active=True)

    def test_wake_endpoint_can_probe_without_starting_the_mic(self):
        signal = {"enabled": False, "available": False, "starting": False, "detected": False}
        with patch.object(server_module.native_wake, "consume_status", return_value=signal) as consumed:
            response = self.client.get("/voice/wake?active=false", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        consumed.assert_called_once_with(ensure_active=False)

    def test_wake_endpoint_can_start_followup_command_capture(self):
        signal = {"enabled": True, "available": True, "starting": False}
        with patch.object(server_module.native_wake, "consume_status", return_value=signal) as consumed:
            response = self.client.get("/voice/wake?mode=command", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        consumed.assert_called_once_with(ensure_active=True, command_only=True)

    def test_wake_stop_endpoint_stops_native_listener(self):
        stopped = {
            "enabled": False,
            "available": True,
            "starting": False,
            "detected": False,
            "last_error": None,
            "engine": "vad_whisper",
            "model": "whisper:tiny.en",
        }
        with patch.object(server_module.native_wake, "stop") as stop_mock, \
             patch.object(server_module.native_wake, "status", return_value=stopped):
            response = self.client.post("/voice/wake/stop", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["data"]["enabled"])
        stop_mock.assert_called_once()

    def test_disabled_native_listener_reports_unavailable(self):
        status = {
            "enabled": False,
            "available": False,
            "starting": False,
            "detected": False,
            "last_error": "Native wake engine is disabled (set VOICE_WAKE_ENABLED=true).",
            "engine": "vad_whisper",
            "model": "whisper:tiny.en",
        }
        with patch.object(server_module.native_wake, "consume_status", return_value=status):
            response = self.client.get("/voice/wake", headers=self.headers)
        self.assertFalse(response.get_json()["data"]["available"])


class NativeWakeAudioTests(unittest.TestCase):
    def setUp(self):
        _reset_engine()

    def tearDown(self):
        _reset_engine()

    def test_transcription_does_not_prompt_whisper_with_a_wake_phrase(self):
        import numpy as np

        fake_whisper = MagicMock()
        fake_whisper.transcribe.return_value = ([SimpleNamespace(text="hello")], SimpleNamespace())
        native_wake._transcribe(fake_whisper, np, [np.ones(3200, dtype=np.int16)])

        self.assertNotIn("initial_prompt", fake_whisper.transcribe.call_args.kwargs)

    def test_native_wake_opens_int16_input_stream_and_captures_frames(self):
        import numpy as np

        fake_stream = MagicMock()
        fake_sd = MagicMock()
        fake_sd.InputStream.return_value = fake_stream
        fake_vad = MagicMock()
        fake_vad.predict.return_value = 0.0
        fake_whisper = MagicMock()

        with patch.dict(os.environ, {"VOICE_WAKE_ENABLED": "true"}), \
             patch.dict(sys.modules, {"sounddevice": fake_sd}), \
             patch.object(native_wake, "_load_models", return_value=(fake_vad, fake_whisper)), \
             patch.object(native_wake, "_start_watchdog"):
            started = native_wake.start()
            self.assertTrue(started)

            _, kwargs = fake_sd.InputStream.call_args
            self.assertEqual(kwargs["dtype"], "int16")
            self.assertEqual(kwargs["samplerate"], 16000)
            self.assertEqual(kwargs["channels"], 1)
            self.assertEqual(kwargs["blocksize"], native_wake._BLOCK_SIZE)
            self.assertEqual(native_wake._BLOCK_SIZE, 960)

            callback = kwargs["callback"]
            callback(np.ones((native_wake._BLOCK_SIZE, 1), dtype=np.int16) * 500, native_wake._BLOCK_SIZE, None, None)

            deadline = time.monotonic() + 1.0
            while native_wake._audio_queue is not None and native_wake._audio_queue.qsize() == 0:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.01)
            self.assertIsNotNone(native_wake._audio_queue)
            self.assertGreaterEqual(native_wake._audio_queue.qsize(), 1)

            native_wake.stop()

        fake_stream.start.assert_called_once()
        fake_stream.stop.assert_called_once()
        fake_stream.close.assert_called_once()

    def test_worker_detects_wake_phrase_from_vad_gated_audio(self):
        import numpy as np

        fake_vad = MagicMock()
        scores = iter([0.9] * 6 + [0.0] * 40)
        fake_vad.predict.side_effect = lambda *args, **kwargs: next(scores, 0.0)
        fake_whisper = MagicMock()
        fake_whisper.transcribe.return_value = (
            [SimpleNamespace(text="hey nexa")],
            SimpleNamespace(),
        )

        audio_q: queue.Queue = queue.Queue()
        stop_event = threading.Event()
        with patch.object(native_wake, "_load_models", return_value=(fake_vad, fake_whisper)), \
             patch.dict(os.environ, {"WAKE_VAD_THRESHOLD": "0.5"}):
            worker = threading.Thread(
                target=native_wake._run_worker, args=(audio_q, stop_event), daemon=True
            )
            worker.start()
            frame = np.ones(native_wake._BLOCK_SIZE, dtype=np.int16) * 600
            # 6 speech frames followed by enough silence to close the utterance.
            for _ in range(18):
                audio_q.put(frame)

            deadline = time.monotonic() + 3.0
            while not native_wake._detected and time.monotonic() < deadline:
                time.sleep(0.01)
            stop_event.set()
            worker.join(timeout=2.0)

        self.assertTrue(native_wake._detected)
        self.assertTrue(native_wake._capturing_command)
        fake_whisper.transcribe.assert_called()

    def test_worker_captures_followup_command_without_wake_phrase(self):
        import numpy as np

        fake_vad = MagicMock()
        scores = iter([0.9] * 6 + [0.0] * 40)
        fake_vad.predict.side_effect = lambda *args, **kwargs: next(scores, 0.0)
        fake_whisper = MagicMock()
        fake_whisper.transcribe.return_value = (
            [SimpleNamespace(text="turn on the lights")],
            SimpleNamespace(),
        )

        audio_q: queue.Queue = queue.Queue()
        stop_event = threading.Event()
        with patch.object(native_wake, "_load_models", return_value=(fake_vad, fake_whisper)), \
             patch.dict(os.environ, {"WAKE_VAD_THRESHOLD": "0.5"}):
            worker = threading.Thread(
                target=native_wake._run_worker,
                args=(audio_q, stop_event, True),
                daemon=True,
            )
            worker.start()
            frame = np.ones(native_wake._BLOCK_SIZE, dtype=np.int16) * 600
            for _ in range(40):
                audio_q.put(frame)

            deadline = time.monotonic() + 3.0
            while native_wake._command_text is None and time.monotonic() < deadline:
                time.sleep(0.01)
            stop_event.set()
            worker.join(timeout=2.0)

        self.assertEqual(native_wake._command_text, "turn on the lights")

    def test_worker_cancels_followup_after_idle_timeout(self):
        import numpy as np

        fake_vad = MagicMock()
        fake_vad.predict.return_value = 0.0
        fake_whisper = MagicMock()
        audio_q: queue.Queue = queue.Queue()
        stop_event = threading.Event()
        with patch.object(native_wake, "_load_models", return_value=(fake_vad, fake_whisper)), \
             patch.object(native_wake, "_CMD_WAIT_TIMEOUT", 0.05):
            native_wake._capturing_command = True
            worker = threading.Thread(
                target=native_wake._run_worker,
                args=(audio_q, stop_event, True),
                daemon=True,
            )
            worker.start()

            deadline = time.monotonic() + 1.0
            while not native_wake._cancelled and time.monotonic() < deadline:
                time.sleep(0.01)
            stop_event.set()
            worker.join(timeout=1.0)

        self.assertTrue(native_wake._cancelled)
        self.assertFalse(native_wake._capturing_command)


if __name__ == "__main__":
    unittest.main()

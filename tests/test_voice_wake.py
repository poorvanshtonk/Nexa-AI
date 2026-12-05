import os
import sys
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

import server as server_module  # noqa: E402
from utils import auth as auth_module  # noqa: E402
from utils.auth import create_access_token  # noqa: E402


class FakeUser:
    user_id = "11111111-1111-1111-1111-111111111111"

    def to_profile_dict(self):
        return {"user_id": self.user_id, "name": "Test", "email": None, "city": None}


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

    def test_wake_endpoint_returns_native_status_and_consumes_signal(self):
        signal = {
            "enabled": True,
            "available": True,
            "detected": True,
            "last_error": None,
            "model": "/models/nexa.onnx",
        }
        with patch.object(server_module.native_wake, "consume_status", return_value=signal) as consumed:
            response = self.client.get("/voice/wake", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"], signal)
        consumed.assert_called_once()

    def test_disabled_native_listener_reports_unavailable(self):
        status = {
            "enabled": False,
            "available": False,
            "detected": False,
            "last_error": "WAKE_WORD_MODEL is not set",
            "model": "",
        }
        with patch.object(server_module.native_wake, "consume_status", return_value=status):
            response = self.client.get("/voice/wake", headers=self.headers)
        self.assertFalse(response.get_json()["data"]["available"])


if __name__ == "__main__":
    unittest.main()

import os
import sys
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

import server as server_module  # noqa: E402
from tools import location_tool  # noqa: E402
from utils import auth as auth_module  # noqa: E402
from utils.auth import create_access_token  # noqa: E402
from utils.validators import ValidationError, validate_coordinate  # noqa: E402


class FakeUser:
    def __init__(self):
        self.user_id = "11111111-1111-1111-1111-111111111111"
        self.name = "Test User"
        self.city = "Old City"
        self.created_at = None
        self.updated_at = None

    def to_profile_dict(self):
        return {
            "user_id": self.user_id,
            "name": self.name,
            "email": None,
            "city": self.city,
            "created_at": None,
            "updated_at": None,
        }


class ValidatorTests(unittest.TestCase):
    def test_valid_coordinates(self):
        self.assertEqual(validate_coordinate("19.0760", "latitude", -90, 90), 19.076)
        self.assertEqual(validate_coordinate(72.8777, "longitude", -180, 180), 72.8777)

    def test_invalid_coordinates(self):
        for value, bounds in (("abc", (-90, 90)), (91, (-90, 90)), (None, (-180, 180)), (True, (-90, 90))):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    validate_coordinate(value, "coordinate", *bounds)


class ReverseGeocodeTests(unittest.TestCase):
    def test_parses_city_and_region(self):
        fake_response = SimpleNamespace(
            content=b"{}",
            json=lambda: {
                "display_name": "Mumbai, Maharashtra, India",
                "address": {"city": "Mumbai", "state": "Maharashtra", "country": "India"},
            },
        )
        with patch.object(location_tool.requests, "get", return_value=fake_response):
            result = location_tool.reverse_geocode(19.076, 72.8777)
        self.assertEqual(result["city"], "Mumbai")
        self.assertEqual(result["label"], "Mumbai, Maharashtra, India")
        self.assertEqual(result["source"], "nominatim")

    def test_offline_returns_coordinate_fallback(self):
        with patch.object(location_tool.requests, "get", side_effect=OSError("offline")):
            result = location_tool.reverse_geocode(19.076, 72.8777)
        self.assertEqual(result["source"], "coordinates")
        self.assertIn("19.076", result["city"])


class LocationEndpointTests(unittest.TestCase):
    def setUp(self):
        self.user = FakeUser()
        self.preferences = {}
        repo = SimpleNamespace(
            get_by_id=lambda user_id: self.user,
            get_preferences_dict=lambda user_id: dict(self.preferences),
            update_profile=lambda user, city=None: setattr(user, "city", city) or user,
            upsert_preferences=lambda user_id, prefs: self.preferences.update(prefs) or dict(self.preferences),
        )
        for target in (auth_module, server_module):
            patcher = patch.object(target, "session_scope", side_effect=lambda: nullcontext(object()))
            patcher.start()
            self.addCleanup(patcher.stop)
            patcher = patch.object(target, "UserRepository", return_value=repo)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.client = server_module.app.test_client()
        self.headers = {"Authorization": f"Bearer {create_access_token(self.user.user_id)}"}

    def test_location_requires_auth(self):
        self.assertEqual(self.client.get("/location").status_code, 401)
        self.assertEqual(self.client.post("/location", json={}).status_code, 401)

    def test_location_validation(self):
        for payload in ({"latitude": "bad", "longitude": 72}, {"latitude": 100, "longitude": 0}):
            with self.subTest(payload=payload):
                resp = self.client.post("/location", json=payload, headers=self.headers)
                self.assertEqual(resp.status_code, 400)

    def test_location_detection_updates_profile_and_preferences(self):
        resolved = {
            "city": "Mumbai",
            "label": "Mumbai, Maharashtra, India",
            "latitude": 19.076,
            "longitude": 72.8777,
            "source": "nominatim",
        }
        with patch.object(server_module, "reverse_geocode", return_value=resolved) as geo_mock:
            resp = self.client.post(
                "/location",
                json={"latitude": 19.076, "longitude": 72.8777},
                headers=self.headers,
            )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        self.assertEqual(data["city"], "Mumbai")
        self.assertEqual(data["source"], "nominatim")
        self.assertEqual(self.user.city, "Mumbai")
        self.assertEqual(self.preferences["location_city"], "Mumbai")
        self.assertEqual(self.preferences["location_lat"], "19.076000")
        geo_mock.assert_called_once()

        get_resp = self.client.get("/location", headers=self.headers)
        self.assertEqual(get_resp.get_json()["data"]["city"], "Mumbai")


if __name__ == "__main__":
    unittest.main()

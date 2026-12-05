import os
import sys
import unittest
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

import server as server_module
from utils.auth import create_access_token, decode_access_token, hash_password, verify_password
from utils.validators import ValidationError, validate_email, validate_password


class AuthModuleTests(unittest.TestCase):
    def test_password_hashing_and_verification(self):
        raw = "MySecretPassword123!"
        hashed = hash_password(raw)
        self.assertNotEqual(raw, hashed)
        self.assertTrue(verify_password(raw, hashed))
        self.assertFalse(verify_password("WrongPassword!", hashed))
        self.assertFalse(verify_password("", hashed))

    def test_jwt_token_creation_and_decoding(self):
        test_uid = uuid.uuid4()
        token = create_access_token(test_uid)
        self.assertIsInstance(token, str)
        decoded = decode_access_token(token)
        self.assertEqual(decoded, test_uid)

    def test_jwt_invalid_token(self):
        self.assertIsNone(decode_access_token("not-a-valid-token"))
        self.assertIsNone(decode_access_token(""))

    def test_email_validation(self):
        self.assertEqual(validate_email("test@example.com"), "test@example.com")
        self.assertEqual(validate_email("  USER@Domain.ORG  "), "user@domain.org")
        with self.assertRaises(ValidationError):
            validate_email("not-an-email")
        with self.assertRaises(ValidationError):
            validate_email("missing-domain@")
        with self.assertRaises(ValidationError):
            validate_email("")

    def test_password_validation(self):
        self.assertEqual(validate_password("123456"), "123456")
        with self.assertRaises(ValidationError):
            validate_password("12345")  # too short
        with self.assertRaises(ValidationError):
            validate_password(123456)   # not a string


class AuthEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = server_module.app.test_client()

    def test_register_validation_errors(self):
        # Empty body
        resp = self.client.post("/auth/register", json={})
        self.assertEqual(resp.status_code, 400)

        # Invalid email
        resp = self.client.post("/auth/register", json={"name": "Alice", "email": "bad", "password": "password123"})
        self.assertEqual(resp.status_code, 400)

        # Password too short
        resp = self.client.post("/auth/register", json={"name": "Alice", "email": "alice@test.com", "password": "123"})
        self.assertEqual(resp.status_code, 400)

    def test_login_validation_errors(self):
        # Missing password
        resp = self.client.post("/auth/login", json={"email": "alice@test.com"})
        self.assertEqual(resp.status_code, 400)

        # Invalid email format
        resp = self.client.post("/auth/login", json={"email": "bad-email", "password": "password123"})
        self.assertEqual(resp.status_code, 400)

    def test_auth_me_requires_token(self):
        resp = self.client.get("/auth/me")
        self.assertEqual(resp.status_code, 401)
        data = resp.get_json()
        self.assertFalse(data.get("success", True))

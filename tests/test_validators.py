import os
import sys
import unittest
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

from utils.validators import (  # noqa: E402
    ValidationError,
    parse_uuid,
    validate_non_empty_string,
    validate_optional_string,
    validate_preferences_payload,
)


class ValidatorTests(unittest.TestCase):
    def test_parse_uuid_valid(self):
        value = uuid.uuid4()
        self.assertEqual(parse_uuid(str(value), "conversation_id"), value)

    def test_parse_uuid_invalid(self):
        with self.assertRaises(ValidationError):
            parse_uuid("not-a-uuid", "conversation_id")

    def test_validate_non_empty_string(self):
        self.assertEqual(validate_non_empty_string("  hello  ", "message"), "hello")
        with self.assertRaises(ValidationError):
            validate_non_empty_string("   ", "message")

    def test_validate_optional_string(self):
        self.assertIsNone(validate_optional_string(None, "city"))
        self.assertEqual(validate_optional_string(" NYC ", "city"), "NYC")

    def test_validate_preferences_payload(self):
        prefs = validate_preferences_payload({"theme": "dark", "language": "en"})
        self.assertEqual(prefs["theme"], "dark")
        with self.assertRaises(ValidationError):
            validate_preferences_payload({"theme": 123})
        with self.assertRaises(ValidationError):
            validate_preferences_payload(["not", "a", "dict"])


if __name__ == "__main__":
    unittest.main()

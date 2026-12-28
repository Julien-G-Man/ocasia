import os
from unittest.mock import patch

from django.test import SimpleTestCase

from config.sentry_scrub import redact_secrets


class RedactSecretsTests(SimpleTestCase):
    def test_removes_keys_wherever_they_are_in_the_event(self):
        event = {
            "exception": {"values": [{"value": "Illegal header value b'Bearer sk-proj-abcdef123456\\nx'"}]},
            "breadcrumbs": {"values": [{"message": "Gemini rejected AIzaSyA1234567890abcdef"}]},
            "extra": {"headers": {"x-goog-api-key": "plain-looking-key-99"}},
        }

        with patch.dict(os.environ, {"GEMINI_API_KEY": "plain-looking-key-99"}):
            cleaned = str(redact_secrets(event))

        for secret in ("sk-proj-abcdef123456", "AIzaSyA1234567890abcdef", "plain-looking-key-99"):
            self.assertNotIn(secret, cleaned)

    def test_leaves_ordinary_text_alone(self):
        event = {"message": "Quiz 42 failed after 3.1s", "level": "error", "count": 2}

        self.assertEqual(redact_secrets(event), event)

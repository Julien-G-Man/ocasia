import json
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase

from apps.core.ai_engine.client import AIClient, APIIntegrationError

REPLY = {
    "status": "completed",
    "steps": [
        {"type": "thought", "signature": "abc"},
        {"type": "model_output", "content": [{"type": "text", "text": "Hello from Gemini"}]},
    ],
}


class GeminiProviderTests(SimpleTestCase):
    def setUp(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "test-model"}):
            self.ai = AIClient(provider_priority=["gemini"])
        self.requests = []

    async def generate(self, status_code, body):
        def handler(request):
            self.requests.append(request)
            return httpx.Response(status_code, json=body)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await self.ai.generate_content(client, "Say hello", max_tokens=50)

    async def test_calls_the_interactions_api_and_returns_the_model_text(self):
        self.assertEqual(await self.generate(200, REPLY), "Hello from Gemini")

        request = self.requests[0]
        self.assertEqual(str(request.url), "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(request.headers["x-goog-api-key"], "test-key")
        payload = json.loads(request.content)
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["input"], "Say hello")
        # Thinking tokens count against the limit, so the answer needs room on top.
        self.assertEqual(payload["generation_config"]["max_output_tokens"], 50 + 2048)
        self.assertIs(payload["store"], False)

    async def test_a_reply_without_text_counts_as_a_failure(self):
        with self.assertRaisesMessage(APIIntegrationError, "status=incomplete"):
            await self.generate(200, {"status": "incomplete", "steps": [{"type": "thought"}]})

    async def test_an_http_error_reports_what_google_said(self):
        with self.assertRaisesMessage(APIIntegrationError, "model not found"):
            await self.generate(404, {"error": {"message": "model not found"}})

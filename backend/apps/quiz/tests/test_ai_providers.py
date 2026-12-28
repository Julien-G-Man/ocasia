import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from django.test import SimpleTestCase, override_settings

from apps.core.ai_engine.client import AIClient, APIIntegrationError
from apps.core.config import settings

DEFAULT_MODEL = settings.default("GEMINI_MODEL")

REPLY = {
    "status": "completed",
    "steps": [
        {"type": "thought", "signature": "abc"},
        {"type": "model_output", "content": [{"type": "text", "text": "Hello from Gemini"}]},
    ],
}


def gemini_client(model="test-model"):
    with override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL=model):
        return AIClient(provider_priority=["gemini"])


class GeminiProviderTests(SimpleTestCase):
    def setUp(self):
        self.requests = []

    async def generate(self, *replies, model="test-model"):
        """Run one generation; each reply is the (status, body) of the next request."""
        ai = gemini_client(model)
        queue = list(replies)

        def handler(request):
            self.requests.append(request)
            status_code, body = queue.pop(0)
            return httpx.Response(status_code, json=body)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ai.generate_content(client, "Say hello", max_tokens=50)

    def models_requested(self):
        return [json.loads(request.content)["model"] for request in self.requests]

    async def test_calls_the_interactions_api_and_returns_the_model_text(self):
        self.assertEqual(await self.generate((200, REPLY)), "Hello from Gemini")

        request = self.requests[0]
        self.assertEqual(str(request.url), "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(request.headers["x-goog-api-key"], "test-key")
        payload = json.loads(request.content)
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["input"], "Say hello")
        # Thinking tokens count against the limit, so the answer needs room on top.
        self.assertEqual(payload["generation_config"]["max_output_tokens"], 50 + 2048)
        self.assertIs(payload["store"], False)

    async def test_the_default_model_takes_over_when_the_configured_one_fails(self):
        missing = (404, {"error": {"message": "model not found"}})
        self.assertEqual(await self.generate(missing, (200, REPLY)), "Hello from Gemini")
        self.assertEqual(self.models_requested(), ["test-model", DEFAULT_MODEL])

    async def test_the_default_model_is_not_tried_twice(self):
        with self.assertRaisesMessage(APIIntegrationError, "model not found"):
            await self.generate((404, {"error": {"message": "model not found"}}), model=DEFAULT_MODEL)
        self.assertEqual(self.models_requested(), [DEFAULT_MODEL])

    async def test_a_reply_without_text_counts_as_a_failure(self):
        empty = (200, {"status": "incomplete", "steps": [{"type": "thought"}]})
        with self.assertRaisesMessage(APIIntegrationError, "status=incomplete"):
            await self.generate(empty, empty)


class ClaudeProviderTests(SimpleTestCase):
    async def test_leaves_room_for_thinking_and_keeps_effort_low(self):
        with override_settings(CLAUDE_API_KEY="test-key", CLAUDE_MODEL="claude-test"):
            ai = AIClient(provider_priority=["claude"])
        create = AsyncMock(return_value=SimpleNamespace(
            content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text="Hello from Claude")],
            stop_reason="end_turn",
        ))
        ai._anthropic_client = SimpleNamespace(messages=SimpleNamespace(create=create))

        self.assertEqual(await ai.generate_content(None, "Say hello", max_tokens=50), "Hello from Claude")
        self.assertEqual(create.await_args.kwargs["model"], "claude-test")
        self.assertEqual(create.await_args.kwargs["max_tokens"], 50 + 2048)
        self.assertEqual(create.await_args.kwargs["output_config"], {"effort": "low"})


class OpenAIProviderTests(SimpleTestCase):
    async def test_turns_reasoning_off_and_limits_output_tokens(self):
        with override_settings(OPENAI_API_KEY="test-key", OPENAI_MODEL="openai-test"):
            ai = AIClient(provider_priority=["openai"])
        create = AsyncMock(return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Hello from OpenAI"), finish_reason="stop")],
        ))
        ai._openai_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

        self.assertEqual(await ai.generate_content(None, "Say hello", max_tokens=50), "Hello from OpenAI")
        self.assertEqual(create.await_args.kwargs["model"], "openai-test")
        self.assertEqual(create.await_args.kwargs["max_completion_tokens"], 50)
        self.assertEqual(create.await_args.kwargs["reasoning_effort"], "none")


class GenerateTextTests(SimpleTestCase):
    async def test_a_json_array_reply_stays_json(self):
        with override_settings(OPENAI_API_KEY="test-key"):
            ai = AIClient(provider_priority=["openai"])
        ai._call_openai = AsyncMock(return_value='```json\n[{"question": "Q?", "answer": "A."}]\n```')

        text = await ai.generate_text("Make a flashcard")

        self.assertEqual(json.loads(text), [{"question": "Q?", "answer": "A."}])


class ProviderSettingsTests(SimpleTestCase):
    def test_an_empty_model_setting_means_the_default(self):
        with override_settings(CLAUDE_MODEL=""):
            self.assertEqual(settings.CLAUDE_MODEL, settings.default("CLAUDE_MODEL"))

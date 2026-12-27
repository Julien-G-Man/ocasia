from unittest.mock import patch

from django.test import SimpleTestCase
from langchain_core.messages import AIMessage, AIMessageChunk

from apps.tutor.agent.runner import TutorAgent


class _FakeModel:
    """Minimal stand-in for a tool-bound chat model."""

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return AIMessage(content="A clear answer.")

    async def astream(self, messages):
        yield AIMessage(content="A clear answer.")


class TutorAgentTests(SimpleTestCase):
    async def test_run_rejects_empty_message_before_calling_model(self):
        agent = TutorAgent("   ")

        with self.assertRaisesMessage(ValueError, "message must not be empty"):
            await agent.run()

    async def test_stream_reports_empty_message(self):
        agent = TutorAgent("   ")

        events = [event async for event in agent.stream()]

        self.assertEqual(
            events, [{"type": "error", "message": "message must not be empty"}]
        )

    @patch("apps.tutor.agent.runner.build_chat_model", return_value=_FakeModel())
    async def test_run_returns_model_response(self, _build_model):
        agent = TutorAgent(
            "What is recursion?",
            history=[{"message_type": "user", "content": "I am learning algorithms."}],
        )

        result = await agent.run()

        self.assertEqual(result.response, "A clear answer.")
        self.assertEqual(result.tool_calls_made, [])

    @patch("apps.tutor.agent.runner.build_chat_model", return_value=_FakeModel())
    async def test_stream_emits_tokens_then_done(self, _build_model):
        agent = TutorAgent("What is recursion?")

        events = [event async for event in agent.stream()]

        self.assertEqual(events[0], {"type": "token", "content": "A clear answer."})
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["side_data"], {})

    async def test_stream_passes_text_on_while_the_model_is_still_writing(self):
        order = []

        class Chunked(_FakeModel):
            async def astream(self, messages):
                for part in ("Recur", "sion"):
                    order.append(f"model wrote {part}")
                    yield AIMessageChunk(content=part)

        with patch("apps.tutor.agent.runner.build_chat_model", return_value=Chunked()):
            async for event in TutorAgent("What is recursion?").stream():
                if event["type"] == "token":
                    order.append(f"student got {event['content']}")

        self.assertEqual(
            order, ["model wrote Recur", "student got Recur", "model wrote sion", "student got sion"]
        )

    async def test_stream_separates_text_written_before_and_after_a_tool(self):
        class ToolThenAnswer(_FakeModel):
            turns = 0

            async def astream(self, messages):
                self.turns += 1
                if self.turns == 1:
                    yield AIMessageChunk(content="Let me check.", tool_call_chunks=[
                        {"name": "request_quiz_form", "args": '{"topic": "Heat"}', "id": "call-1", "index": 0}
                    ])
                else:
                    yield AIMessageChunk(content="Fill in the form below.")

        with patch("apps.tutor.agent.runner.build_chat_model", return_value=ToolThenAnswer()):
            events = [event async for event in TutorAgent("Quiz me on heat").stream()]

        self.assertEqual(
            [event["type"] for event in events],
            ["token", "tool_start", "tool_done", "token", "token", "done"],
        )
        text = "".join(event["content"] for event in events if event["type"] == "token")
        self.assertEqual(text, "Let me check.\n\nFill in the form below.")
        self.assertEqual(events[-1]["side_data"]["action"], "show_quiz_form")

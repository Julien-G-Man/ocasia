"""How long the game waits between one question ending and the next starting."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.clash.consumers import ANSWER_REVEAL_SECONDS, ClashConsumer


@patch("apps.clash.consumers.time.time", return_value=1000.0)
class PauseAfterQuestionTests(SimpleTestCase):
    def setUp(self):
        self.consumer = ClashConsumer()
        self.consumer.room = SimpleNamespace(time_per_question=30)

    def test_waits_out_the_clock_when_everyone_answers_early(self, _now):
        self.assertEqual(self.consumer._pause_after_question(995.0), 25.0)

    def test_still_shows_the_answer_when_the_clock_is_nearly_out(self, _now):
        for started in (972.0, 969.0):
            with self.subTest(started=started):
                self.assertEqual(self.consumer._pause_after_question(started), ANSWER_REVEAL_SECONDS)

"""Difficulty of the tutor's inline quiz follows the student's history."""

from unittest.mock import patch

from django.test import SimpleTestCase

from apps.tutor.agent.tools.performance import quiz_difficulty_for

LOAD = "apps.tutor.agent.tools.performance._load_performance"


def history(average, topics=()):
    return True, {"avg_score": average, "all_topics": list(topics)}


class QuizDifficultyTests(SimpleTestCase):
    def test_uses_topic_accuracy_first(self):
        for accuracy, expected in ((40, "medium"), (70, "medium"), (90, "hard")):
            with self.subTest(accuracy=accuracy), patch(LOAD, return_value=history(10, [("Cells", accuracy, 8)])):
                self.assertEqual(quiz_difficulty_for(1, "cells and tissues"), expected)

    def test_falls_back_to_average_score(self):
        for average, expected in ((40, "medium"), (70, "medium"), (90, "hard")):
            with self.subTest(average=average), patch(LOAD, return_value=history(average)):
                self.assertEqual(quiz_difficulty_for(1, "Optics"), expected)

    def test_is_medium_without_history(self):
        with patch(LOAD, return_value=(True, None)):
            self.assertEqual(quiz_difficulty_for(1, "Optics"), "medium")

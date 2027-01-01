"""Topic-performance and spaced-repetition updates for quiz submissions."""

import logging
from datetime import timedelta

from asgiref.sync import sync_to_async
from django.utils import timezone

from apps.flashcards.scheduling import update_sm2
from apps.quiz.models import QuizTopicSchedule, TopicPerformance
from apps.quiz.utils.scoring import score_to_sm2_quality

logger = logging.getLogger(__name__)

WEAK_BELOW = 70  # percent
MIN_QUESTIONS = 3
RECENT_DAYS = 60
# Earlier answers weigh as at most this many questions, so recent ones move the score.
HISTORY_WEIGHT = 10


def weak_topics(user):
    """Topics the student is currently weak in, weakest first."""
    return TopicPerformance.objects.filter(
        user=user,
        total_questions__gte=MIN_QUESTIONS,
        accuracy__lt=WEAK_BELOW,
        last_attempted__gte=timezone.now() - timedelta(days=RECENT_DAYS),
    ).order_by("accuracy")


def _update_topic_performance_sync(user, topic: str, correct: int, total: int, subject: str) -> None:
    if total <= 0:
        return
    # "enzymes" and "Enzymes" are one topic.
    row = TopicPerformance.objects.filter(user=user, topic__iexact=topic).first()
    if row is None:
        row = TopicPerformance(user=user, topic=topic, subject=subject or topic)
    weight = min(row.total_questions, HISTORY_WEIGHT)
    row.accuracy = round((row.accuracy * weight + correct * 100) / (weight + total), 2)
    row.total_questions += total
    row.correct_answers += correct
    row.save()


def _update_quiz_schedule_sync(user, topic: str, score_percent: float) -> None:
    schedule, _ = QuizTopicSchedule.objects.get_or_create(
        user=user,
        topic=topic,
        defaults={"subject": topic},
    )
    update_sm2(schedule, score_to_sm2_quality(score_percent))


async def update_topic_performance(user, topic: str, correct: int, total: int, *, subject: str = "") -> None:
    await sync_to_async(_update_topic_performance_sync, thread_sensitive=True)(user, topic, correct, total, subject)


async def update_quiz_schedule(user, topic: str, score_percent: float) -> None:
    await sync_to_async(_update_quiz_schedule_sync, thread_sensitive=True)(user, topic, score_percent)

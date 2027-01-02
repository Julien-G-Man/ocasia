"""What signed-in users and visitors see and send."""

import datetime
import logging

from django.core.cache import cache
from django.db import models as dm
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.services import EmailDeliveryError
from apps.clash.models import ClashParticipant, ClashRoom
from apps.flashcards.models import Deck
from apps.materials.models import Material
from apps.quiz.models import QuizSession
from apps.quiz.utils.scheduling import weak_topics
from apps.tutor.models import TutorSession

from ..models import ContactMessage, QuizExperienceRating
from .email import EmailService

logger = logging.getLogger(__name__)


class DashboardService:
    """What signed-in users and visitors see and send."""

    def __init__(self, user=None):
        self.user = user

    def stats(self) -> dict:
        cache_key = f'dash:stats:{self.user.id}'
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        quiz_stats = QuizSession.objects.filter(user=self.user).aggregate(
            total=dm.Count('id'),
            avg=dm.Avg('score_percentage'),
        )

        total_flashcard_sets = Deck.objects.filter(user=self.user).count()

        feedback_stats = QuizExperienceRating.objects.aggregate(
            total=dm.Count('id'),
            average=dm.Avg('rating'),
        )

        weak_qs = weak_topics(self.user)[:3]
        weak_areas = [{
            'topic':           tp.topic,
            'accuracy':        round(tp.accuracy, 1),
            'total_questions': tp.total_questions,
        } for tp in weak_qs]

        clash_agg = ClashParticipant.objects.filter(
            user=self.user, room__status=ClashRoom.FINISHED
        ).aggregate(
            total=dm.Count('id'),
            wins=dm.Count('id', filter=dm.Q(rank=1)),
            best_rank=dm.Min('rank'),
        )

        result = {
            'total_quizzes': quiz_stats['total'] or 0,
            'average_score': round(float(quiz_stats['avg'] or 0), 1),
            'total_flashcard_sets': total_flashcard_sets,
            'total_chats': TutorSession.objects.filter(user=self.user).count(),
            'study_streak': self._study_streak(),
            'total_ratings': int(feedback_stats.get('total') or 0),
            'average_experience_rating': round(float(feedback_stats.get('average') or 0), 2),
            'weak_areas': weak_areas,
            'total_clashes': int(clash_agg['total'] or 0),
            'clash_wins': int(clash_agg['wins'] or 0),
            'best_rank': clash_agg['best_rank'],
        }
        cache.set(cache_key, result, timeout=60)
        return result

    def _study_streak(self) -> int:
        """Consecutive days (ending today) with at least one study activity."""
        quiz_dates = (
            QuizSession.objects
            .filter(user=self.user)
            .annotate(day=TruncDate('created_at'))
            .values_list('day', flat=True)
            .distinct()
        )

        activity_days = set(d for d in quiz_dates if d)

        deck_dates = (
            Deck.objects
            .filter(user=self.user)
            .annotate(day=TruncDate('created_at'))
            .values_list('day', flat=True)
            .distinct()
        )
        activity_days.update(d for d in deck_dates if d)

        chat_dates = (
            TutorSession.objects
            .filter(user=self.user)
            .annotate(day=TruncDate('created_at'))
            .values_list('day', flat=True)
            .distinct()
        )
        activity_days.update(d for d in chat_dates if d)

        material_dates = (
            Material.objects
            .filter(uploaded_by=self.user)
            .annotate(day=TruncDate('created_at'))
            .values_list('day', flat=True)
            .distinct()
        )
        activity_days.update(d for d in material_dates if d)

        streak = 0
        today = timezone.now().date()
        while (today - datetime.timedelta(days=streak)) in activity_days:
            streak += 1
        return streak

    @staticmethod
    def submit_contact(data: dict, already_emailed: bool) -> bool:
        """Store a contact message and email it. False if the email could not be sent."""
        ContactMessage.objects.create(**data)
        if already_emailed:
            return True
        try:
            EmailService().send_contact(**data)
        except (EmailDeliveryError, ValueError) as exc:
            logger.exception("Contact email delivery failed: %s", exc)
            return False
        return True

    @staticmethod
    def subscribe_newsletter(email: str) -> bool:
        try:
            EmailService().send_newsletter(email)
        except (EmailDeliveryError, ValueError) as exc:
            logger.exception("Newsletter email delivery failed: %s", exc)
            return False
        return True

    def quiz_feedback(self, source: str, session_key: str) -> dict:
        """The rating totals for a source, and this visitor's own rating."""
        if self.user:
            own = QuizExperienceRating.objects.filter(user=self.user, source=source)
        else:
            own = QuizExperienceRating.objects.filter(user__isnull=True, session_key=session_key, source=source)
        current = own.order_by('-updated_at').first()

        return {
            'source': source,
            **_rating_totals(QuizExperienceRating.objects.filter(source=source)),
            'user_rating': int(current.rating) if current else None,
        }

    def rate_quiz(self, source: str, rating: int, session_key: str, ip: str, user_agent: str) -> dict:
        """Save this visitor's rating, replacing any earlier one."""
        values = {'rating': rating, 'ip_address': ip, 'user_agent': user_agent}

        if self.user:
            saved, _ = QuizExperienceRating.objects.update_or_create(
                user=self.user,
                source=source,
                defaults={**values, 'session_key': session_key},
            )
        else:
            saved = QuizExperienceRating.objects.filter(
                user__isnull=True, session_key=session_key, source=source,
            ).order_by('-updated_at').first()

            if saved:
                for field, value in values.items():
                    setattr(saved, field, value)
                saved.save(update_fields=[*values, 'updated_at'])
            else:
                saved = QuizExperienceRating.objects.create(
                    user=None, session_key=session_key, source=source, **values,
                )

        return {
            'detail': 'Feedback saved.',
            'rating': int(saved.rating),
            'source': source,
            **_rating_totals(QuizExperienceRating.objects.filter(source=source)),
        }


def _rating_totals(ratings) -> dict:
    totals = ratings.aggregate(total=dm.Count('id'), average=dm.Avg('rating'))
    return {
        'total_ratings': int(totals.get('total') or 0),
        'average_rating': round(float(totals.get('average') or 0), 2),
    }

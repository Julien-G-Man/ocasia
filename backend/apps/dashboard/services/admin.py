"""What the admin dashboard reads and changes."""

import datetime
import logging

from django.core.cache import cache
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import models as dm
from django.db.models import TextField, Value
from django.db.models.functions import Cast, Coalesce, Length, TruncDate
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.serializers import user_to_dict
from apps.clash.models import ClashParticipant, ClashRoom
from apps.flashcards.models import Deck, Flashcard
from apps.materials.models import Material
from apps.quiz.models import QuizSession
from apps.tutor.models import TutorMessage, TutorSession

from ..helpers import _admin_activity_actor, _cost_from_tokens, _safe_char_sum, _tokens_from_chars
from ..models import AIResponseLatency, AnonymousUsageEvent, ContactMessage, DeletedUser, QuizExperienceRating
from ..settings_model import SystemSettings
from ..settings_serializers import SystemSettingsSerializer
from ..user_archive import RestoreError, archive_and_delete, restore

logger = logging.getLogger(__name__)


class DashboardError(Exception):
    """A request that cannot be met. The message is shown to the user."""

    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class AdminService:
    """What the admin dashboard reads and changes. ``user`` is the admin making the request."""

    PERIOD_DAYS = {"day": 1, "week": 7, "month": 30, "quarter": 90, "year": 365, "all": None}

    def __init__(self, user):
        self.user = user

    @staticmethod
    def overview() -> dict:
        cached = cache.get('admin:stats')
        if cached is not None:
            return cached

        now = timezone.now()
        day_ago = now - datetime.timedelta(days=1)
        AnonymousUsageEvent.purge_expired(hours=24)

        quiz_stats = QuizSession.objects.aggregate(
            total=dm.Count('id'),
            avg=dm.Avg('score_percentage'),
            total_questions=Coalesce(dm.Sum('total_questions'), Value(0)),
        )

        total_users = User.objects.count()
        verified_users = User.objects.filter(is_email_verified=True).count()
        total_flashcard_decks = Deck.objects.count()
        total_flashcards = Flashcard.objects.count()
        total_chat_sessions = TutorSession.objects.exclude(user__isnull=True).count()
        total_chat_messages = TutorMessage.objects.count()
        total_materials = Material.objects.count()

        feedback_stats = QuizExperienceRating.objects.aggregate(
            total=dm.Count('id'),
            average=dm.Avg('rating'),
        )

        recent_ratings = [
            {
                'rating': row.rating,
                'source': row.source,
                'created_at': row.created_at.isoformat(),
                'actor': row.user.email if row.user else 'Anonymous',
                'is_authenticated': bool(row.user_id),
            }
            for row in QuizExperienceRating.objects.select_related('user').order_by('-created_at')[:20]
        ]

        # Clash stats
        total_clashes = ClashRoom.objects.filter(status=ClashRoom.FINISHED).count()
        clashes_24h = ClashRoom.objects.filter(
            status=ClashRoom.FINISHED, finished_at__gte=day_ago
        ).count()

        clash_questions_chars = _safe_char_sum(
            ClashRoom.objects.filter(status=ClashRoom.FINISHED),
            Length(Cast('questions', output_field=TextField()))
        )
        estimated_tokens_clash = _tokens_from_chars(clash_questions_chars)

        # 24h activity
        quizzes_24h = QuizSession.objects.filter(created_at__gte=day_ago).count()
        decks_24h = Deck.objects.filter(created_at__gte=day_ago).count()
        cards_24h = Flashcard.objects.filter(created_at__gte=day_ago).count()
        chat_messages_24h = TutorMessage.objects.filter(created_at__gte=day_ago).count()
        new_users_24h = User.objects.filter(date_joined__gte=day_ago).count()
        materials_24h = Material.objects.filter(created_at__gte=day_ago).count()
        anonymous_usage_24h = AnonymousUsageEvent.objects.filter(created_at__gte=day_ago).count()

        anonymous_qs = AnonymousUsageEvent.objects.filter(created_at__gte=day_ago)
        anonymous_quiz_24h = anonymous_qs.filter(path__icontains='/quiz/').count()
        anonymous_chat_24h = anonymous_qs.filter(
            dm.Q(path__icontains='/chat/') | dm.Q(path__icontains='/chatbot/')
        ).count()
        anonymous_flashcards_24h = anonymous_qs.filter(path__icontains='/flashcards/').count()
        anonymous_chars_24h = anonymous_qs.aggregate(
            total=Coalesce(dm.Sum('request_chars'), Value(0)) + Coalesce(dm.Sum('response_chars'), Value(0))
        ).get('total') or 0
        anonymous_tokens_24h = _tokens_from_chars(int(anonymous_chars_24h))

        # Character volume for token estimates
        chat_chars = _safe_char_sum(TutorMessage.objects.all(), Length('content'))

        flashcard_q_chars = _safe_char_sum(Flashcard.objects.all(), Length('question'))
        flashcard_a_chars = _safe_char_sum(Flashcard.objects.all(), Length('answer'))
        flashcard_chars = flashcard_q_chars + flashcard_a_chars

        quiz_subject_chars = _safe_char_sum(QuizSession.objects.all(), Length('subject'))
        quiz_questions_json_chars = _safe_char_sum(
            QuizSession.objects.all(),
            Length(Cast('questions_data', output_field=TextField()))
        )
        quiz_answers_json_chars = _safe_char_sum(
            QuizSession.objects.all(),
            Length(Cast('user_answers', output_field=TextField()))
        )
        quiz_chars = quiz_subject_chars + quiz_questions_json_chars + quiz_answers_json_chars

        estimated_tokens_chat = _tokens_from_chars(chat_chars)
        estimated_tokens_flashcards = _tokens_from_chars(flashcard_chars)
        estimated_tokens_quiz = _tokens_from_chars(quiz_chars)
        estimated_tokens_total = (
            estimated_tokens_chat +
            estimated_tokens_flashcards +
            estimated_tokens_quiz +
            estimated_tokens_clash
        )

        avg_quizzes_per_user = round((quiz_stats['total'] or 0) / max(total_users, 1), 2)
        avg_chats_per_user = round(total_chat_sessions / max(total_users, 1), 2)

        # Estimated cost
        estimated_cost_usd = _cost_from_tokens(estimated_tokens_total)

        # Average AI response latency (7-day rolling window)
        week_ago = timezone.now() - datetime.timedelta(days=7)
        latency_agg = AIResponseLatency.objects.filter(created_at__gte=week_ago).aggregate(
            avg_ms=dm.Avg('duration_ms'),
            sample_count=dm.Count('id'),
        )
        avg_response_ms = round(float(latency_agg['avg_ms'] or 0), 1)
        latency_sample_count = int(latency_agg['sample_count'] or 0)

        # Last-24h activity feed for dashboard overview only
        recent_activity_payload, _, _ = AdminService._collect_activity(start_at=day_ago, limit=20, offset=0)

        result = {
            'total_users': total_users,
            'verified_users': verified_users,
            'total_quizzes': quiz_stats['total'] or 0,
            'total_quiz_questions': int(quiz_stats['total_questions'] or 0),
            'total_materials': total_materials,
            'total_flashcard_decks': total_flashcard_decks,
            'total_flashcards': total_flashcards,
            'total_chat_sessions': total_chat_sessions,
            'total_chat_messages': total_chat_messages,
            'total_clashes': total_clashes,
            'average_score': round(float(quiz_stats['avg'] or 0), 1),
            'total_ratings': int(feedback_stats.get('total') or 0),
            'average_experience_rating': round(float(feedback_stats.get('average') or 0), 2),
            'recent_ratings': recent_ratings,
            'avg_quizzes_per_user': avg_quizzes_per_user,
            'avg_chats_per_user': avg_chats_per_user,
            'activity_24h': {
                'new_users': new_users_24h,
                'quizzes': quizzes_24h,
                'decks': decks_24h,
                'flashcards': cards_24h,
                'chat_messages': chat_messages_24h,
                'uploaded_materials': materials_24h,
                'clashes': clashes_24h,
                'anonymous_api_hits': anonymous_usage_24h,
            },
            'unauthenticated_usage_24h': {
                'quiz_requests': anonymous_quiz_24h,
                'chat_requests': anonymous_chat_24h,
                'flashcard_requests': anonymous_flashcards_24h,
                'estimated_tokens': anonymous_tokens_24h,
                'source': 'anonymous_api_events',
                'retention_hours': 24,
            },
            'recent_activity': recent_activity_payload,
            'estimated_tokens': {
                'chat': estimated_tokens_chat,
                'quiz': estimated_tokens_quiz,
                'flashcards': estimated_tokens_flashcards,
                'clash': estimated_tokens_clash,
                'total': estimated_tokens_total,
                'estimated_cost_usd': estimated_cost_usd,
                'method': 'chars_div_4_estimate',
                'note': 'Approximation only. Provider billing tokens may differ.',
            },
            'avg_response_ms': avg_response_ms,
            'latency_sample_count': latency_sample_count,
        }
        cache.set('admin:stats', result, timeout=120)
        return result

    @staticmethod
    def usage_trends(days: int) -> dict:
        cache_key = f'admin:trends:{days}'
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        today = timezone.now().date()
        start_day = today - datetime.timedelta(days=days - 1)

        def _series(qs, date_field: str):
            rows = (
                qs.filter(**{f"{date_field}__date__gte": start_day})
                .annotate(day=TruncDate(date_field))
                .values("day")
                .annotate(count=dm.Count("id"))
                .order_by("day")
            )
            return {r["day"]: int(r["count"]) for r in rows}

        users_map = _series(User.objects.all(), "date_joined")
        quizzes_map = _series(QuizSession.objects.all(), "created_at")
        decks_map = _series(Deck.objects.all(), "created_at")
        chats_map = _series(TutorMessage.objects.all(), "created_at")
        materials_map = _series(Material.objects.all(), "created_at")
        clashes_map = _series(
            ClashRoom.objects.filter(status=ClashRoom.FINISHED), "finished_at"
        )

        labels = []
        users = []
        quizzes = []
        decks = []
        chats = []
        materials = []
        clashes = []
        for offset in range(days):
            day = start_day + datetime.timedelta(days=offset)
            labels.append(day.isoformat())
            users.append(users_map.get(day, 0))
            quizzes.append(quizzes_map.get(day, 0))
            decks.append(decks_map.get(day, 0))
            chats.append(chats_map.get(day, 0))
            materials.append(materials_map.get(day, 0))
            clashes.append(clashes_map.get(day, 0))

        result = {
            "days": days,
            "labels": labels,
            "series": {
                "new_users": users,
                "quizzes": quizzes,
                "decks": decks,
                "chat_messages": chats,
                "uploaded_materials": materials,
                "clashes": clashes,
            },
        }
        cache.set(cache_key, result, timeout=120)
        return result

    @staticmethod
    def anonymous_usage(limit: int) -> dict:
        deleted_count = AnonymousUsageEvent.purge_expired(hours=24)
        start_at = timezone.now() - datetime.timedelta(hours=24)

        queryset = AnonymousUsageEvent.objects.filter(created_at__gte=start_at)

        rows = list(queryset.order_by("-created_at")[:limit])
        events = [
            {
                "id": row.id,
                "created_at": row.created_at.isoformat(),
                "method": row.method,
                "path": row.path,
                "query_string": row.query_string,
                "status_code": row.status_code,
                "request_chars": row.request_chars,
                "response_chars": row.response_chars,
                "tutor_message": row.tutor_message,
                "tutor_response": row.tutor_response,
                "session_key": row.session_key,
                "ip_address": row.ip_address,
                "user_agent": row.user_agent,
            }
            for row in rows
        ]

        totals = queryset.aggregate(
            total=dm.Count("id"),
            unique_sessions=dm.Count("session_key", distinct=True),
        )

        top_paths = list(
            queryset.values("path")
            .annotate(count=dm.Count("id"))
            .order_by("-count", "path")[:20]
        )

        by_status = list(
            queryset.values("status_code")
            .annotate(count=dm.Count("id"))
            .order_by("status_code")
        )

        return {
            "retention_hours": 24,
            "deleted_expired": int(deleted_count or 0),
            "total_last_24h": int(totals.get("total") or 0),
            "unique_sessions_last_24h": int(totals.get("unique_sessions") or 0),
            "top_paths": top_paths,
            "by_status": by_status,
            "events": events,
        }

    @classmethod
    def activity_feed(cls, period: str, custom_days, limit: int, offset: int) -> dict:
        if custom_days is not None:
            days = custom_days
            resolved_period = f"custom_{custom_days}_days"
        else:
            days = cls.PERIOD_DAYS.get(period, 1)
            resolved_period = period if period in cls.PERIOD_DAYS else "day"

        start_at = None if days is None else timezone.now() - datetime.timedelta(days=days)
        activities, total_count, counts_by_type = cls._collect_activity(start_at=start_at, limit=limit, offset=offset)

        return {
            "period": resolved_period,
            "days": days,
            "limit": limit,
            "offset": offset,
            "total": total_count,
            "has_more": (offset + len(activities)) < total_count,
            "counts": counts_by_type,
            "activities": activities,
        }

    @staticmethod
    def _collect_activity(start_at=None, limit=50, offset=0):
        """Build merged activity timeline from quiz, flashcards, chat sessions, materials, and clashes."""
        limit = max(1, min(int(limit or 50), 200))
        offset = max(0, int(offset or 0))
        fetch_size = min(max(limit + offset, 120), 600)

        recent_activity = []

        quizzes_qs = QuizSession.objects.select_related("user")
        decks_qs = Deck.objects.select_related("user")
        chats_qs = TutorSession.objects.select_related("user").annotate(message_count=dm.Count("messages"))
        materials_qs = Material.objects.select_related("uploaded_by")
        clashes_qs = ClashRoom.objects.select_related("host").annotate(
            participant_count=dm.Count("participants")
        ).filter(status=ClashRoom.FINISHED)

        if start_at is not None:
            quizzes_qs = quizzes_qs.filter(created_at__gte=start_at)
            decks_qs = decks_qs.filter(created_at__gte=start_at)
            chats_qs = chats_qs.filter(created_at__gte=start_at)
            materials_qs = materials_qs.filter(created_at__gte=start_at)
            clashes_qs = clashes_qs.filter(finished_at__gte=start_at)

        for quiz in quizzes_qs.order_by("-created_at")[:fetch_size]:
            subject = quiz.subject or "General"
            recent_activity.append(
                {
                    "type": "quiz",
                    "actor": _admin_activity_actor(quiz.user),
                    "text": f"completed a {subject} quiz ({quiz.score_percentage}%)",
                    "created_at": quiz.created_at,
                }
            )

        for deck in decks_qs.order_by("-created_at")[:fetch_size]:
            subject = deck.subject or "General"
            recent_activity.append(
                {
                    "type": "flashcards",
                    "actor": _admin_activity_actor(deck.user),
                    "text": f"created flashcard deck '{deck.title}' ({subject})",
                    "created_at": deck.created_at,
                }
            )

        for chat in chats_qs.order_by("-created_at")[:fetch_size]:
            msg_count = int(getattr(chat, "message_count", 0) or 0)
            recent_activity.append(
                {
                    "type": "chat",
                    "actor": _admin_activity_actor(chat.user),
                    "text": f"started chat session ({msg_count} message{'s' if msg_count != 1 else ''})",
                    "created_at": chat.created_at,
                }
            )

        for material in materials_qs.order_by("-created_at")[:fetch_size]:
            title = material.title or "Untitled"
            recent_activity.append(
                {
                    "type": "material",
                    "actor": _admin_activity_actor(material.uploaded_by),
                    "text": f"uploaded material '{title}' ({material.file_size_display})",
                    "created_at": material.created_at,
                }
            )

        for clash in clashes_qs.order_by("-finished_at")[:fetch_size]:
            n = int(getattr(clash, "participant_count", 0) or 0)
            recent_activity.append(
                {
                    "type": "clash",
                    "actor": _admin_activity_actor(clash.host),
                    "text": f"hosted a Clash on '{clash.subject}' ({n} player{'s' if n != 1 else ''}, {clash.difficulty})",
                    "created_at": clash.finished_at,
                }
            )

        recent_activity.sort(key=lambda item: item["created_at"], reverse=True)

        counts_by_type = {
            "quiz": 0,
            "flashcards": 0,
            "chat": 0,
            "material": 0,
            "clash": 0,
        }
        for item in recent_activity:
            item_type = item.get("type")
            if item_type in counts_by_type:
                counts_by_type[item_type] += 1

        total_count = len(recent_activity)
        page_items = recent_activity[offset: offset + limit]
        serialized = [
            {
                "type": item["type"],
                "actor": item["actor"],
                "text": item["text"],
                "created_at": item["created_at"].isoformat(),
            }
            for item in page_items
        ]
        return serialized, total_count, counts_by_type

    @staticmethod
    def list_users(page: int, page_size: int) -> list:
        # Use a safe Subquery for chat count so we don't depend on
        # the TutorSession.user related_name being 'tutorsession'.
        chat_count_sq = (
            TutorSession.objects
            .filter(user=dm.OuterRef('pk'))
            .values('user')
            .annotate(c=dm.Count('id'))
            .values('c')
        )

        all_users = (
            User.objects
            .annotate(
                total_quizzes=dm.Count('quiz_sessions', distinct=True),
                total_flashcard_sets=dm.Count('decks', distinct=True),
                total_chats=Coalesce(dm.Subquery(chat_count_sq), Value(0)),
            )
            .order_by('-date_joined')
        )

        paginator = Paginator(all_users, page_size)
        try:
            page_obj = paginator.page(page)
        except PageNotAnInteger:
            page_obj = paginator.page(1)
        except EmptyPage:
            page_obj = paginator.page(paginator.num_pages)

        data = []
        for u in page_obj:
            d = user_to_dict(u)
            d['total_quizzes'] = int(getattr(u, 'total_quizzes', 0) or 0)
            d['total_flashcard_sets'] = int(getattr(u, 'total_flashcard_sets', 0) or 0)
            d['total_chats'] = int(getattr(u, 'total_chats', 0) or 0)
            d['date_joined'] = u.date_joined.strftime('%b %d, %Y')
            data.append(d)

        return data

    @staticmethod
    def user_details(user_id: int) -> dict:
        target = _get_user(user_id)

        quizzes_qs = QuizSession.objects.filter(user=target)
        decks_qs = Deck.objects.filter(user=target)
        flashcards_qs = Flashcard.objects.filter(deck__user=target)
        chat_sessions_qs = TutorSession.objects.filter(user=target)
        chat_messages_qs = TutorMessage.objects.filter(session__user=target)
        materials_qs = Material.objects.filter(uploaded_by=target)
        clash_parts_qs = ClashParticipant.objects.filter(
            user=target, room__status=ClashRoom.FINISHED
        ).select_related('room')

        quiz_count = quizzes_qs.count()
        flashcard_decks_count = decks_qs.count()
        flashcards_count = flashcards_qs.count()
        chat_sessions_count = chat_sessions_qs.count()
        chat_messages_count = chat_messages_qs.count()

        quiz_chars = (
            _safe_char_sum(quizzes_qs, Length('subject')) +
            _safe_char_sum(quizzes_qs, Length(Cast('questions_data', output_field=TextField()))) +
            _safe_char_sum(quizzes_qs, Length(Cast('user_answers', output_field=TextField())))
        )
        flashcard_chars = (
            _safe_char_sum(flashcards_qs, Length('question')) +
            _safe_char_sum(flashcards_qs, Length('answer'))
        )
        chat_chars = _safe_char_sum(chat_messages_qs, Length('content'))

        tokens_quiz = _tokens_from_chars(quiz_chars)
        tokens_flashcards = _tokens_from_chars(flashcard_chars)
        tokens_chat = _tokens_from_chars(chat_chars)

        # Clash stats
        total_clashes = clash_parts_qs.count()
        clashes_as_host = clash_parts_qs.filter(is_host=True).count()
        clash_wins = clash_parts_qs.filter(rank=1).count()
        clash_avg_score = clash_parts_qs.aggregate(avg=dm.Avg('score'))['avg'] or 0

        # Clash token estimate — only rooms this user hosted (host pays for question generation)
        hosted_room_ids = list(clash_parts_qs.filter(is_host=True).values_list('room_id', flat=True))
        clash_chars = _safe_char_sum(
            ClashRoom.objects.filter(id__in=hosted_room_ids),
            Length(Cast('questions', output_field=TextField()))
        )
        tokens_clash = _tokens_from_chars(clash_chars)

        quiz_stats = quizzes_qs.aggregate(
            avg=dm.Avg('score_percentage'),
            total_questions=Coalesce(dm.Sum('total_questions'), Value(0)),
        )

        # Get user's quiz experience rating
        user_rating = QuizExperienceRating.objects.filter(user=target).order_by('-updated_at').first()
        user_rating_value = user_rating.rating if user_rating else None

        # Recent per-user activity (quizzes + flashcards + chat)
        recent_activity = []
        for q in quizzes_qs.order_by('-created_at')[:10]:
            recent_activity.append({
                "type": "quiz",
                "text": f"completed a {(q.subject or 'General')} quiz ({q.score_percentage}%)",
                "created_at": q.created_at,
            })

        for d in decks_qs.order_by('-created_at')[:10]:
            recent_activity.append({
                "type": "flashcards",
                "text": f"created flashcard deck '{d.title}'",
                "created_at": d.created_at,
            })

        for s in chat_sessions_qs.order_by('-created_at')[:10]:
            msg_count = TutorMessage.objects.filter(session=s).count()
            recent_activity.append({
                "type": "chat",
                "text": f"chat session ({msg_count} message{'s' if msg_count != 1 else ''})",
                "created_at": s.created_at,
            })

        for p in clash_parts_qs.order_by('-room__finished_at')[:10]:
            role = 'hosted' if p.is_host else 'played'
            player_count = ClashParticipant.objects.filter(room=p.room).count()
            recent_activity.append({
                "type": "clash",
                "text": f"{role} a Clash on '{p.room.subject}' — #{p.rank} of {player_count} ({p.score} pts)",
                "created_at": p.room.finished_at,
            })

        recent_activity.sort(key=lambda item: item["created_at"], reverse=True)
        recent_activity = [
            {**item, "created_at": item["created_at"].isoformat()}
            for item in recent_activity[:20]
        ]

        tokens_total = tokens_quiz + tokens_flashcards + tokens_chat + tokens_clash
        return {
            'user': user_to_dict(target),
            'summary': {
                'total_quizzes': quiz_count,
                'total_quiz_questions': int(quiz_stats.get('total_questions') or 0),
                'average_score': round(float(quiz_stats.get('avg') or 0), 1),
                'total_flashcard_decks': flashcard_decks_count,
                'total_flashcards': flashcards_count,
                'total_chat_sessions': chat_sessions_count,
                'total_chat_messages': chat_messages_count,
                'total_materials': materials_qs.count(),
                'total_clashes': total_clashes,
                'clashes_as_host': clashes_as_host,
                'clash_wins': clash_wins,
                'clash_avg_score': int(round(float(clash_avg_score))),
                'user_rating': user_rating_value,
            },
            'estimated_tokens': {
                'quiz': tokens_quiz,
                'flashcards': tokens_flashcards,
                'chat': tokens_chat,
                'clash': tokens_clash,
                'total': tokens_total,
                'estimated_cost_usd': _cost_from_tokens(tokens_total),
                'method': 'chars_div_4_estimate',
            },
            'recent_activity': recent_activity,
        }

    def delete_user(self, user_id: int) -> str:
        """Remove an account so that it can be restored. Returns its username."""
        target = _get_user(user_id)
        if target.is_admin:
            raise DashboardError('Cannot delete an admin.')

        # Audit log the deletion
        logger.warning("AUDIT: Admin %s deleted user %s (%s) at %s",
                       self.user.email, target.id, target.email, timezone.now())

        archive_and_delete(target, deleted_by=self.user.email)
        cache.delete('admin:stats')  # or the overview keeps counting them
        return target.username

    @staticmethod
    def list_deleted_users() -> list:
        fields = ('id', 'email', 'username', 'deleted_by', 'deleted_at')
        return list(DeletedUser.objects.values(*fields)[:200])

    def restore_user(self, entry_id: int) -> str:
        entry = _get_deleted_user(entry_id)
        try:
            restore(entry)
        except RestoreError as exc:
            raise DashboardError(str(exc), 409)
        cache.delete('admin:stats')
        logger.warning("AUDIT: Admin %s restored user %s", self.user.email, entry.email)
        return entry.username

    def erase_deleted_user(self, entry_id: int) -> None:
        entry = _get_deleted_user(entry_id)
        logger.warning("AUDIT: Admin %s permanently deleted user %s", self.user.email, entry.user_id)
        entry.delete()

    @staticmethod
    def contact_messages(limit: int) -> dict:
        return {
            'messages': list(
                ContactMessage.objects.values('id', 'name', 'email', 'title', 'message', 'created_at')[:limit]
            ),
            'total': ContactMessage.objects.count(),
        }

    @staticmethod
    def quiz_ratings(source: str, limit: int) -> dict:
        queryset = QuizExperienceRating.objects.select_related('user').order_by('-created_at')
        if source:
            queryset = queryset.filter(source=source)

        rows = list(queryset[:limit])

        payload = [
            {
                'id': row.id,
                'rating': row.rating,
                'source': row.source,
                'created_at': row.created_at.isoformat(),
                'actor': row.user.email if row.user else 'Anonymous',
                'is_authenticated': bool(row.user_id),
            }
            for row in rows
        ]

        stats = queryset.aggregate(total=dm.Count('id'), average=dm.Avg('rating'))

        return {
            'ratings': payload,
            'total': int(stats.get('total') or 0),
            'average_rating': round(float(stats.get('average') or 0), 2),
        }

    @staticmethod
    def system_settings() -> dict:
        return SystemSettingsSerializer(SystemSettings.get_instance()).data

    def update_system_settings(self, data) -> dict:
        serializer = SystemSettingsSerializer(SystemSettings.get_instance(), data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=self.user)
        return serializer.data


def _get_user(user_id: int) -> User:
    try:
        return User.objects.get(id=user_id)
    except User.DoesNotExist:
        raise DashboardError('User not found.', 404)


def _get_deleted_user(entry_id: int) -> DeletedUser:
    entry = DeletedUser.objects.filter(pk=entry_id).first()
    if entry is None:
        raise DashboardError('Deleted account not found.', 404)
    return entry

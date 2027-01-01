"""Clash business logic and database access for the HTTP views. Public methods return plain data."""

import asyncio
import logging

from asgiref.sync import async_to_sync
from django.db.models import Count, Prefetch

from apps.core.ai_engine import APIIntegrationError
from apps.quiz.services import generate_quiz
from .models import ClashRoom, ClashParticipant, MAX_PARTICIPANTS, VALID_TIME_OPTIONS

logger = logging.getLogger(__name__)

# The quiz service generates at most 30 MCQs per request.
MAX_QUESTIONS = 30
GENERATE_TIMEOUT_SECONDS = 120


class ClashError(Exception):
    """A request that cannot be met. The message is shown to the user."""

    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class ClashService:
    """Clash operations for one request. Make a new one each time: it holds that request's user."""

    def __init__(self, user=None):
        self.user = user

    def create_room(self, *, subject, difficulty, num_questions, time_per_question, study_text) -> dict:
        """Generate the questions, save the room and add the host as its first player."""
        if difficulty not in ("easy", "medium", "hard"):
            difficulty = "medium"
        num_questions = max(5, min(num_questions, MAX_QUESTIONS))
        if time_per_question not in VALID_TIME_OPTIONS:
            time_per_question = 20

        if len(study_text) < 50:
            study_text = (
                f"Generate a {difficulty} quiz on {subject}. "
                f"Use broad general knowledge of {subject}. "
                f"Cover varied subtopics so players with different preparation levels all encounter something familiar."
            )

        logger.info("Clash: generating %d %s questions on %r for %s",
                    num_questions, difficulty, subject, self.user.email)
        try:
            quiz_data = async_to_sync(_generate_with_timeout)(
                subject=subject,
                study_text=study_text,
                difficulty=difficulty,
                num_mcq=num_questions,
                num_short=0,
            )
        except ValueError as exc:
            logger.warning("Clash quiz generation returned invalid output: %s", exc)
            raise ClashError("Question generation failed.", 502)
        except (APIIntegrationError, asyncio.TimeoutError) as exc:
            logger.error("Clash quiz generation unavailable: %r", exc)
            raise ClashError("Quiz service unavailable. Try again.", 503)

        questions = quiz_data.get("mcq_questions", [])[:num_questions]
        if not questions:
            raise ClashError("No questions were generated. Try a different subject.", 502)

        room = ClashRoom.objects.create(
            host=self.user,
            subject=subject,
            difficulty=difficulty,
            questions=questions,
            num_questions=len(questions),
            time_per_question=time_per_question,
        )
        ClashParticipant.objects.create(
            room=room, user=self.user, display_name=self.user.username, is_host=True
        )

        logger.info("Clash room %s created by %s: subject=%r, %d questions",
                    room.room_code, self.user.email, subject, len(questions))
        return _room_summary(room)

    def join_room(self, room_code: str) -> dict:
        """Add the user to a waiting room. Joining again returns their existing place."""
        room = _get_room(room_code, "Room not found. Check the code and try again.")

        if room.status == ClashRoom.FINISHED:
            raise ClashError("This Clash has already ended.")
        if room.status == ClashRoom.ACTIVE:
            raise ClashError("This Clash is already in progress.")

        participant = room.participants.filter(user=self.user).first()
        if not participant:
            if room.participants.count() >= MAX_PARTICIPANTS:
                raise ClashError(f"Room is full (max {MAX_PARTICIPANTS} players).")
            participant = ClashParticipant.objects.create(
                room=room, user=self.user, display_name=self.user.username, is_host=False
            )
            logger.info("Clash room %s joined by %s (%d players)",
                        room.room_code, self.user.email, room.participants.count())

        return {**_room_summary(room), "is_host": participant.is_host}

    @staticmethod
    def room_lobby(room_code: str) -> dict:
        """Lobby info: participant list, room metadata and status. Never the questions."""
        room = _get_room(room_code)
        return {
            **_room_summary(room),
            "status": room.status,
            "host_username": room.host.username,
            "participants": [
                {
                    "username": p.user.username,
                    "display_name": p.display_name,
                    "is_host": p.is_host,
                    "profile_image": p.user.profile_image or "",
                }
                for p in room.participants.select_related("user")
            ],
        }

    def results(self, room_code: str) -> dict:
        """Final leaderboard for a finished Clash, with the questions and the caller's answers."""
        room = _get_room(room_code)
        participants = list(room.participants.select_related("user").order_by("-score", "joined_at"))
        mine = self._own_entry(participants)
        # The response carries every question's answer.
        if room.status != ClashRoom.FINISHED:
            raise ClashError("This Clash has not finished yet.")

        return {
            "room_code": room.room_code,
            "subject": room.subject,
            "difficulty": room.difficulty,
            "num_questions": room.num_questions,
            "status": room.status,
            "questions": room.questions or [],
            "my_answers": mine.answers,
            "rankings": [_standing(p, position) for position, p in enumerate(participants, start=1)],
        }

    def history(self) -> list:
        """The user's finished Clashes, newest first."""
        participations = list(
            ClashParticipant.objects
            .filter(user=self.user, room__status=ClashRoom.FINISHED)
            .select_related("room")
            .order_by("-room__finished_at")
        )
        player_counts = dict(
            ClashParticipant.objects
            .filter(room_id__in=[p.room_id for p in participations])
            .values("room_id")
            .annotate(players=Count("id"))
            .values_list("room_id", "players")
            .order_by()
        )
        return [
            {
                "room_code": p.room.room_code,
                "subject": p.room.subject,
                "difficulty": p.room.difficulty,
                "num_questions": p.room.num_questions,
                "score": p.score,
                "rank": p.rank,
                "player_count": player_counts.get(p.room_id, 1),
                "is_host": p.is_host,
                "finished_at": _iso(p.room.finished_at),
            }
            for p in participations
        ]

    def history_detail(self, room_code: str) -> dict:
        """Full detail for a finished Clash the user played in."""
        room = _get_room(room_code, status=ClashRoom.FINISHED)
        participants = list(room.participants.select_related("user").order_by("rank", "-score", "joined_at"))
        mine = self._own_entry(participants)

        return {
            **_room_summary(room),
            "host_username": room.host.username,
            "finished_at": _iso(room.finished_at),
            "created_at": _iso(room.created_at),
            "questions": room.questions or [],
            "my_answers": mine.answers or [],
            "my_rank": mine.rank,
            "my_score": mine.score,
            "participants": [_standing(p, p.rank) for p in participants],
        }

    @staticmethod
    def share_subject(room_code: str) -> str:
        """The room's subject for its invite preview, or "" if there is no such room."""
        return ClashRoom.objects.filter(room_code=room_code).values_list("subject", flat=True).first() or ""

    @staticmethod
    def admin_list() -> list:
        """Every Clash room with summary stats."""
        rooms = ClashRoom.objects.select_related("host").prefetch_related(
            Prefetch("participants", ClashParticipant.objects.select_related("user").order_by("rank", "-score"))
        ).order_by("-created_at")

        summaries = []
        for room in rooms:
            participants = room.participants.all()
            winner = next((p for p in participants if p.rank == 1), None)
            summaries.append({
                **_admin_room(room),
                "participant_count": len(participants),
                "winner": winner and {
                    "username": winner.user.username,
                    "display_name": winner.display_name,
                    "score": winner.score,
                },
            })
        return summaries

    @staticmethod
    def admin_detail(room_code: str) -> dict:
        """Full detail for one Clash room."""
        room = _get_room(room_code)
        participants = room.participants.select_related("user").order_by("rank", "-score", "joined_at")

        return {
            **_admin_room(room),
            "participants": [
                {
                    "rank": p.rank,
                    "username": p.user.username,
                    "display_name": p.display_name,
                    "score": p.score,
                    "is_host": p.is_host,
                    "correct": _correct(p),
                    "joined_at": _iso(p.joined_at),
                }
                for p in participants
            ],
        }

    def _own_entry(self, participants) -> ClashParticipant:
        mine = next((p for p in participants if p.user_id == self.user.id), None)
        if not mine:
            raise ClashError("You did not participate in this clash.", 403)
        return mine


# ─────────────────────────── Helpers ───────────────────────────

async def _generate_with_timeout(**kwargs):
    return await asyncio.wait_for(generate_quiz(**kwargs), timeout=GENERATE_TIMEOUT_SECONDS)


def _get_room(room_code: str, missing: str = "Room not found.", **filters) -> ClashRoom:
    try:
        return ClashRoom.objects.select_related("host").get(room_code=room_code.upper(), **filters)
    except ClashRoom.DoesNotExist:
        raise ClashError(missing, 404)


def _room_summary(room) -> dict:
    return {
        "room_code": room.room_code,
        "subject": room.subject,
        "difficulty": room.difficulty,
        "num_questions": room.num_questions,
        "time_per_question": room.time_per_question,
    }


def _admin_room(room) -> dict:
    return {
        **_room_summary(room),
        "status": room.status,
        "host_username": room.host.username,
        "created_at": _iso(room.created_at),
        "started_at": _iso(room.started_at),
        "finished_at": _iso(room.finished_at),
    }


def _standing(participant, rank) -> dict:
    return {
        "rank": rank,
        "username": participant.user.username,
        "display_name": participant.display_name,
        "score": participant.score,
        "is_host": participant.is_host,
        "correct": _correct(participant),
        "profile_image": participant.user.profile_image or "",
    }


def _correct(participant) -> int:
    return sum(1 for a in (participant.answers or []) if a.get("correct"))


def _iso(moment):
    return moment.isoformat() if moment else None

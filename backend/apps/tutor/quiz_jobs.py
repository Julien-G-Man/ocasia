"""Quiz generation for the tutor, run as a background task on the server's loop."""

import asyncio
import contextvars
import logging
from time import perf_counter

from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import close_old_connections, connection

from apps.core.ai_engine import APIIntegrationError
from apps.quiz.models import GeneratedQuiz
from apps.quiz.services import QuizGenerationError
from apps.tutor.models import TutorMessage

logger = logging.getLogger(__name__)

JOB_TIMEOUT = 180  # seconds
_running: set[asyncio.Task] = set()  # the loop only holds weak references to tasks


def quiz_message(quiz: GeneratedQuiz) -> str:
    """What the tutor says about a quiz, given its current state."""
    state, error = quiz.current_status
    if state == GeneratedQuiz.READY:
        count = len(quiz.quiz_data.get("mcq_questions", [])) + len(quiz.quiz_data.get("short_questions", []))
        url = f"{settings.FRONTEND_URL.rstrip('/')}/quiz/play/{quiz.id}"
        return (
            f"Your quiz on **{quiz.subject}** is ready "
            f"({count} questions, {quiz.quiz_data.get('difficulty', 'medium')}).\n\n"
            f"[Take the quiz]({url})"
        )
    if state == GeneratedQuiz.FAILED:
        return f"I couldn't generate your quiz on **{quiz.subject}**. {error} Ask me to try again."
    return f"I'm generating your quiz on **{quiz.subject}**. The link will appear here when it's ready."


def _public_error(exc: Exception) -> str:
    """A reason that is safe to show; provider errors can contain keys."""
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return "It took too long."
    if isinstance(exc, QuizGenerationError):
        return "The AI returned a quiz I couldn't read."
    if isinstance(exc, APIIntegrationError):
        return "The AI service is unavailable right now."
    return "Something went wrong on our side."


def _save(quiz: GeneratedQuiz, **fields) -> None:
    try:
        for name, value in fields.items():
            setattr(quiz, name, value)
        quiz.save(update_fields=list(fields))
        TutorMessage.objects.filter(quiz=quiz).update(content=quiz_message(quiz))
    finally:
        # No request will close this thread's database connection for us.
        if not connection.in_atomic_block:
            close_old_connections()


async def _run(quiz: GeneratedQuiz, build, num_questions: int, time_limit: int) -> None:
    started = perf_counter()
    logger.info("Quiz %s: generating %d questions on %r", quiz.id, num_questions, quiz.subject)
    try:
        data = dict(await asyncio.wait_for(build(), JOB_TIMEOUT))
    except Exception as exc:
        logger.exception("Quiz %s failed after %.1fs", quiz.id, perf_counter() - started)
        await sync_to_async(_save)(quiz, status=GeneratedQuiz.FAILED, error=_public_error(exc))
        return
    data.update(id=str(quiz.id), time_limit=time_limit, created_at=None, source_filename="")
    await sync_to_async(_save)(quiz, status=GeneratedQuiz.READY, quiz_data=data)
    logger.info(
        "Quiz %s ready: %d/%d questions in %.1fs",
        quiz.id, len(data.get("mcq_questions", [])), num_questions, perf_counter() - started,
    )


def start_quiz_job(quiz: GeneratedQuiz, build, *, num_questions: int, time_limit: int) -> asyncio.Task:
    """Start generating; the task keeps going if the student's connection drops."""
    # An empty context detaches the task from the request's thread, which ends with the request.
    task = asyncio.create_task(
        _run(quiz, build, num_questions, time_limit), context=contextvars.Context()
    )
    _running.add(task)
    task.add_done_callback(_running.discard)
    return task

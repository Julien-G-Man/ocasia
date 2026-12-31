"""Per-user hourly limits on the endpoints that cost money to serve. Rates are in settings."""

from types import SimpleNamespace

from asgiref.sync import sync_to_async
from django.http import JsonResponse
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle

from apps.accounts.throttles import ClientIPMixin


class AIGenerateThrottle(UserRateThrottle):
    scope = "ai_generate"  # quizzes, flashcards, Clash questions


class AIChatThrottle(UserRateThrottle):
    scope = "ai_chat"  # tutor messages and uploads

    def get_cache_key(self, request, view):
        # Guests have their own limit below.
        if not getattr(request.user, "is_authenticated", False):
            return None
        return super().get_cache_key(request, view)


class GuestTutorThrottle(ClientIPMixin, AnonRateThrottle):
    """The page sends guests to sign up after three messages. This bounds anyone who skips the page.

    The rate is per address and a whole campus can share one, so it is well above three.
    """

    scope = "tutor_guest"


class AIExplainThrottle(UserRateThrottle):
    scope = "ai_explain"


class QuizSubmitThrottle(UserRateThrottle):
    scope = "quiz_submit"  # each written answer is graded by the model


async def over_ai_limit(throttle_class, user):
    """For plain Django views: a 429 response if the user is over the limit, else None."""
    throttle = throttle_class()
    request = SimpleNamespace(user=user, META={})
    if await sync_to_async(throttle.allow_request)(request, None):
        return None
    minutes = int((throttle.wait() or 0) // 60) + 1
    message = f"You've reached the hourly AI limit. Please try again in {minutes} minute(s)."
    return JsonResponse({"error": message, "detail": message}, status=429)

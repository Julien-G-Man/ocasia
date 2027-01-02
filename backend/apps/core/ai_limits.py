"""Per-user hourly limits on the endpoints that cost money to serve. Rates are in settings."""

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

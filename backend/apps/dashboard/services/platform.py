"""Applies the admin's platform settings to API requests: maintenance mode, feature switches and daily limits."""

from django.db.models import F
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

from ..models import DailyUsage, SystemSettings

# Still reachable during maintenance: admins have to sign in, and Paystack must not lose a payment.
OPEN_DURING_MAINTENANCE = {
    "/api/auth/login/",
    "/api/auth/google/",
    "/api/auth/logout/",
    "/api/auth/me/",
    "/api/subscriptions/webhook/",
    "/api/subscriptions/webhook",
}
DEFAULT_MAINTENANCE_MESSAGE = "Ocasia is down for maintenance. Please try again shortly."

# Requests that create something new: path -> (feature switch, daily limit it counts against).
# Reading and studying what already exists stays available when a feature is off.
GATED_POSTS = {
    "/api/quiz/generate/": ("features_quiz_enabled", "quiz"),
    "/api/quiz/quick/": ("features_quiz_enabled", "quiz"),
    "/api/tutor/quiz/from-agent/": ("features_quiz_enabled", "quiz"),
    "/api/flashcards/generate/": ("features_flashcard_enabled", None),
    "/api/flashcards/explain/": ("features_flashcard_enabled", None),
    "/api/tutor/chat/": ("features_chat_enabled", "chat"),
    "/api/tutor/chat/stream/": ("features_chat_enabled", "chat"),
    "/api/tutor/upload/": ("features_chat_enabled", "chat"),
    "/api/materials/upload/": ("features_materials_enabled", None),
}
DAILY_LIMITS = {
    "quiz": ("quiz_daily_limit", "You've used today's quizzes. More are available tomorrow."),
    "chat": ("chatbot_daily_limit", "You've used today's messages to Socrates. More are available tomorrow."),
}


def locked_out(user, settings=None) -> bool:
    """Whether maintenance mode shuts this user (None for a guest) out. Admins stay in."""
    settings = settings or SystemSettings.get_instance()
    return settings.maintenance_mode and not (user and (user.is_admin or user.is_staff))


class Refused(Exception):
    def __init__(self, status: int, message: str, **extra):
        super().__init__(message)
        self.status = status
        # The screens read "error" or "detail", depending on the page.
        self.body = {"detail": message, "error": message, **extra}


class PlatformGate:
    """One request's pass through the platform settings."""

    def __init__(self, request):
        self.request = request
        self.reserved = None

    def admit(self) -> None:
        """Raise ``Refused`` if the settings don't allow this request."""
        path = self.request.path_info
        if self.request.method == "OPTIONS" or not path.startswith("/api/"):
            return

        settings = SystemSettings.get_instance()
        # The token is only looked up during maintenance.
        if settings.maintenance_mode and path not in OPEN_DURING_MAINTENANCE and locked_out(self._user(), settings):
            raise Refused(503, settings.maintenance_message or DEFAULT_MAINTENANCE_MESSAGE, maintenance=True)

        gated = GATED_POSTS.get(path) if self.request.method == "POST" else None
        if gated is None:
            return
        feature, kind = gated
        if not getattr(settings, feature):
            raise Refused(503, "This feature is switched off for now. Please try again later.")
        if kind:
            self._reserve(settings, kind)

    def settle(self, status: int) -> None:
        """A request that failed doesn't use up the day's allowance."""
        if self.reserved and status >= 400:
            DailyUsage.objects.filter(pk=self.reserved, count__gt=0).update(count=F("count") - 1)

    def _reserve(self, settings, kind: str) -> None:
        field, message = DAILY_LIMITS[kind]
        limit = getattr(settings, field)
        user = self._user() if limit > 0 else None
        if user is None:
            return  # no limit set, or a guest, who has a limit of their own
        row, _ = DailyUsage.objects.get_or_create(user=user, day=timezone.localdate(), kind=kind)
        # One conditional update, so that requests sent together can't pass the limit.
        if not DailyUsage.objects.filter(pk=row.pk, count__lt=limit).update(count=F("count") + 1):
            raise Refused(429, message)
        self.reserved = row.pk

    def _user(self):
        """The token's user. DRF signs requests in inside the view, which is too late here."""
        try:
            signed_in = TokenAuthentication().authenticate(self.request)
        except AuthenticationFailed:
            return None  # the view answers a bad token itself
        return signed_in[0] if signed_in else None

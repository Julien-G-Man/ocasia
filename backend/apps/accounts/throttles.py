"""Rate limits. A whole campus can share one IP address, so limits on guessing are per account."""
import hashlib
from collections.abc import Mapping

from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle


def client_ip(request):
    # Render serves through Cloudflare, which sets CF-Connecting-IP itself and rejects a
    # caller's own. X-Forwarded-For is not used: callers can put anything at the front of it.
    # A host without Cloudflare in front would need a different source here.
    return request.META.get("HTTP_CF_CONNECTING_IP") or request.META.get("REMOTE_ADDR")


class ClientIPMixin:
    def get_ident(self, request):
        return client_ip(request)


class AnonThrottle(ClientIPMixin, AnonRateThrottle):
    pass


class UserThrottle(ClientIPMixin, UserRateThrottle):
    pass


class _IPThrottle(ClientIPMixin, SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class _FieldThrottle(ClientIPMixin, SimpleRateThrottle):
    """Counts attempts against the account named in the request body."""
    field = None
    per_ip = False

    def get_cache_key(self, request, view):
        data = request.data if isinstance(request.data, Mapping) else {}
        value = str(data.get(self.field, "")).strip().lower()
        if not value:
            return None  # the serializer rejects it
        if self.per_ip:
            value = f"{value}|{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": hashlib.sha256(value.encode()).hexdigest()}


class SignupThrottle(_IPThrottle):
    scope = "signup"


class GoogleThrottle(_IPThrottle):
    scope = "google"


class LoginIPThrottle(_IPThrottle):
    scope = "login_ip"


class LoginAccountIPThrottle(_FieldThrottle):
    scope, field, per_ip = "login_account_ip", "identifier", True


class LoginAccountThrottle(_FieldThrottle):
    scope, field = "login_account", "identifier"


class ResetIPThrottle(_IPThrottle):
    scope = "reset_ip"


class ResetEmailThrottle(_FieldThrottle):
    scope, field = "reset_email", "email"


class ResetConfirmThrottle(_IPThrottle):
    scope = "reset_confirm"


class ResendThrottle(SimpleRateThrottle):
    scope = "resend"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class EmailChangeThrottle(ResendThrottle):
    """Per account: limits password guesses and mail sent to addresses the caller names."""
    scope = "email_change"


class EmailConfirmThrottle(_IPThrottle):
    scope = "email_confirm"

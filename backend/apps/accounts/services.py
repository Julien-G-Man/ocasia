import logging
from email.utils import parseaddr
import requests
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import base36_to_int, urlencode, urlsafe_base64_encode

logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """Raised when an email could not be sent."""


def get_uid(user) -> str:
    return urlsafe_base64_encode(force_bytes(user.pk))


class _PasswordResetTokens(PasswordResetTokenGenerator):
    # Its own salt, so no other kind of token works for resetting a password.
    key_salt = "apps.accounts.services.PasswordResetTokens"


password_reset_tokens = _PasswordResetTokens()


class _EmailVerificationTokens(PasswordResetTokenGenerator):
    key_salt = "apps.accounts.services.EmailVerificationTokens"

    def _make_hash_value(self, user, timestamp):
        # Tied to the address it was sent to; logging in does not cancel the link.
        return f"{user.pk}{user.email}{user.is_email_verified}{timestamp}"


email_verification_tokens = _EmailVerificationTokens()


EMAIL_CHANGE_SECONDS = 60 * 60


class _EmailChangeTokens(PasswordResetTokenGenerator):
    """Dies on use, on cancel, on a newer request, on a password change and after an hour."""
    key_salt = "apps.accounts.services.EmailChangeTokens"

    def _make_hash_value(self, user, timestamp):
        requested = user.pending_email_requested_at
        return (f"{user.pk}{user.email}{user.pending_email}{user.password}"
                f"{requested.timestamp() if requested else ''}{timestamp}")

    def check_token(self, user, token):
        if not super().check_token(user, token):
            return False
        made = base36_to_int(token.split("-")[0])
        return self._num_seconds(self._now()) - made <= EMAIL_CHANGE_SECONDS


email_change_tokens = _EmailChangeTokens()


# ─── Delivery ─────────────────────────────────────────────────────────────────
# Password reset, verification and dashboard emails go through Brevo.
# Welcome emails are sent via EmailJS on the frontend.

def _sender() -> dict:
    """DEFAULT_FROM_EMAIL as Brevo wants it: accepts "a@b.com" or "Name <a@b.com>"."""
    name, address = parseaddr(settings.DEFAULT_FROM_EMAIL or "")
    if not address:
        raise EmailDeliveryError("DEFAULT_FROM_EMAIL is not configured")
    return {"email": address, "name": name or settings.SITE_NAME}


def _send_via_brevo(subject: str, to_email: str, html_body: str, text_body: str) -> None:
    """Send via Brevo's HTTP API. The sender address must be verified in Brevo."""
    try:
        resp = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.BREVO_API_KEY, "Content-Type": "application/json"},
            json={
                "sender": _sender(),
                "to": [{"email": to_email}],
                "subject": subject,
                "htmlContent": html_body,
                "textContent": text_body,
            },
            timeout=10,
        )
    except requests.RequestException as exc:
        raise EmailDeliveryError(f"Brevo request failed: {exc}") from exc
    if resp.status_code not in (200, 201):
        raise EmailDeliveryError(f"Brevo API returned {resp.status_code}: {resp.text}")
    logger.info("Email sent via Brevo to %s", to_email)


def _send_email(subject: str, to_email: str, html_body: str, text_body: str) -> None:
    """Send through Brevo. Without a key in local development, print the email instead."""
    if not settings.BREVO_API_KEY:
        if settings.DEBUG:
            logger.info("=== [CONSOLE EMAIL] To: %s | Subject: %s ===\n%s", to_email, subject, text_body)
            return
        logger.error("Email not sent to %s: BREVO_API_KEY is not configured", to_email)
        raise EmailDeliveryError("BREVO_API_KEY is not configured")

    try:
        _send_via_brevo(subject, to_email, html_body, text_body)
    except EmailDeliveryError as exc:
        logger.error("Email not sent to %s: %s", to_email, exc)
        raise


# ─── Public API ───────────────────────────────────────────────────────────────

def send_templated_email(*, subject: str, to_email: str, template_prefix: str, context: dict) -> None:
    text_body = render_to_string(f"{template_prefix}.txt", context)
    html_body = render_to_string(f"{template_prefix}.html", context)
    _send_email(subject=subject, to_email=to_email, html_body=html_body, text_body=text_body)


def send_verification_email(user) -> None:
    """Email a verification link to the account's own address. The link is never returned or logged."""
    query = urlencode({"uid": get_uid(user), "token": email_verification_tokens.make_token(user)})
    context = {
        "site_name": settings.SITE_NAME,
        "name": user.username,
        "verify_link": f"{settings.FRONTEND_URL.rstrip('/')}/auth/verify-email?{query}",
        "valid_hours": settings.PASSWORD_RESET_TIMEOUT // 3600,
    }
    send_templated_email(
        subject=f"Verify your {settings.SITE_NAME} email",
        to_email=user.email,
        template_prefix="accounts/emails/verify_email",
        context=context,
    )


def send_password_reset_email(user) -> None:
    """Email a reset link to the account's own address. The link is never returned or logged."""
    query = urlencode({"uid": get_uid(user), "token": password_reset_tokens.make_token(user)})
    context = {
        "site_name": settings.SITE_NAME,
        "name": user.username,
        "reset_link": f"{settings.FRONTEND_URL.rstrip('/')}/auth/reset-password?{query}",
        "valid_hours": settings.PASSWORD_RESET_TIMEOUT // 3600,
    }
    send_templated_email(
        subject=f"Reset your {settings.SITE_NAME} password",
        to_email=user.email,
        template_prefix="accounts/emails/password_reset",
        context=context,
    )


def send_email_change_confirmation(user) -> None:
    """Email the confirmation link to the new address."""
    query = urlencode({"uid": get_uid(user), "token": email_change_tokens.make_token(user)})
    send_templated_email(
        subject=f"Confirm your new {settings.SITE_NAME} email",
        to_email=user.pending_email,
        template_prefix="accounts/emails/email_change_confirm",
        context={
            "site_name": settings.SITE_NAME,
            "name": user.username,
            "confirm_link": f"{settings.FRONTEND_URL.rstrip('/')}/auth/confirm-email-change?{query}",
        },
    )


def send_email_change_warning(user) -> None:
    """Tell the current address that a change was asked for."""
    send_templated_email(
        subject=f"Your {settings.SITE_NAME} email is about to change",
        to_email=user.email,
        template_prefix="accounts/emails/email_change_warning",
        context={"site_name": settings.SITE_NAME, "name": user.username, "new_email": user.pending_email},
    )

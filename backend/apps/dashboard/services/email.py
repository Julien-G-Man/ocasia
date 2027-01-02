"""The emails the dashboard sends."""

import logging
from email.utils import parseaddr

from django.conf import settings

from apps.accounts.services import send_templated_email

logger = logging.getLogger(__name__)


class EmailService:
    """The contact form and newsletter emails."""

    def __init__(self):
        self.site_name = getattr(settings, "SITE_NAME", "Ocasia")
        self.admin_email = (
            getattr(settings, "ADMIN_EMAIL", None)
            or parseaddr(settings.DEFAULT_FROM_EMAIL or "")[1]
        )

    def send_contact(self, title: str, name: str, email: str, message: str) -> None:
        if not self.admin_email:
            raise ValueError("No admin recipient configured for contact emails.")

        admin_context = {
            "site_name": self.site_name,
            "title": title,
            "name": name,
            "email": email,
            "message": message,
        }
        user_context = {
            "site_name": self.site_name,
            "title": title,
            "name": name,
            "email": email,
        }

        send_templated_email(
            subject=f"New Contact Message - {self.site_name}",
            to_email=self.admin_email,
            template_prefix="dashboard/emails/contact_admin",
            context=admin_context,
        )
        send_templated_email(
            subject=f"We received your message - {self.site_name}",
            to_email=email,
            template_prefix="dashboard/emails/contact_user",
            context=user_context,
        )

        logger.info("Contact form email sent for %s", email)

    def send_newsletter(self, email: str) -> None:
        if not self.admin_email:
            raise ValueError("No admin recipient configured for newsletter emails.")

        admin_context = {
            "site_name": self.site_name,
            "email": email,
        }
        user_context = {
            "site_name": self.site_name,
            "email": email,
        }

        send_templated_email(
            subject=f"New Newsletter Subscription - {self.site_name}",
            to_email=self.admin_email,
            template_prefix="dashboard/emails/newsletter_admin",
            context=admin_context,
        )
        send_templated_email(
            subject=f"You are subscribed - {self.site_name}",
            to_email=email,
            template_prefix="dashboard/emails/newsletter_user",
            context=user_context,
        )

        logger.info("Newsletter subscription email sent for %s", email)

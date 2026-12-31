from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Subscription


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_subscription(sender, instance, created, **kwargs):
    """Auto-create a free Subscription row for every new user."""
    # raw: the row is being restored or loaded, and its subscription comes with it.
    if created and not kwargs.get('raw'):
        Subscription.objects.get_or_create(user=instance)

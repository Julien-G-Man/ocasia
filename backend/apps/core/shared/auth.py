"""Token sign-in for plain Django views. DRF views get this from ``authentication_classes``."""

from asgiref.sync import sync_to_async
from django.http import JsonResponse
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


def get_token_user(request):
    """Returns (user, error_response). error_response is None on success."""
    try:
        result = TokenAuthentication().authenticate(request)
    except AuthenticationFailed as exc:
        return None, JsonResponse({"detail": str(exc)}, status=401)

    if result is None:
        return None, JsonResponse({"detail": "Authentication credentials were not provided."}, status=401)

    user, _token = result
    if not user or not user.is_active:
        return None, JsonResponse({"detail": "Invalid user."}, status=401)

    return user, None


# TokenAuthentication touches the database, so async views run it in a thread.
get_token_user_async = sync_to_async(get_token_user, thread_sensitive=True)

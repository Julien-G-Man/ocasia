import logging
import threading

from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User
from .serializers import (
    SignupSerializer,
    LoginSerializer,
    VerifyEmailSerializer,
    ResendVerificationSerializer,
    UpdateProfileSerializer,
    StudyProfileSerializer,
    ChangePasswordSerializer,
    RequestPasswordResetSerializer,
    ConfirmPasswordResetSerializer,
    user_to_dict,
)
from .throttles import (
    LoginAccountIPThrottle,
    LoginAccountThrottle,
    LoginIPThrottle,
    ResendThrottle,
    ResetConfirmThrottle,
    ResetEmailThrottle,
    ResetIPThrottle,
    SignupThrottle,
    client_ip,
)
from .services import EmailDeliveryError, send_password_reset_email, send_verification_email

logger = logging.getLogger(__name__)


class ThrottledAPIView(APIView):
    def check_throttles(self, request):
        # Stop at the first limit hit, so a blocked caller cannot also use up an account's allowance.
        for throttle in self.get_throttles():
            if not throttle.allow_request(request, self):
                minutes = int((throttle.wait() or 0) // 60) + 1
                raise Throttled(detail=f"Too many attempts. Please try again in {minutes} minute(s).")


def _deliver(send, user):
    try:
        send(user)
    except EmailDeliveryError:
        logger.error("%s could not be delivered (user id %s)", send.__name__, user.pk)
    except Exception:
        logger.exception("%s failed (user id %s)", send.__name__, user.pk)


def _send_in_background(send, user):
    # The request neither waits for the mail provider nor reveals by its timing that mail was sent.
    threading.Thread(target=_deliver, args=(send, user), daemon=True).start()


class SignupView(ThrottledAPIView):
    """POST /api/auth/signup/ - public, creates user, returns token + user, emails a verification link."""
    permission_classes = [AllowAny]
    throttle_classes = [SignupThrottle]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = serializer.save()
            token, _ = Token.objects.get_or_create(user=user)

            logger.info("New user registered: %s (admin=%s)", user.email, user.is_admin)
            _send_in_background(send_verification_email, user)
            return Response(
                {"token": token.key, "user": user_to_dict(user)},
                status=status.HTTP_201_CREATED,
            )
        except Exception:
            logger.exception("Unexpected error during signup")
            return Response(
                {"detail": "Registration failed. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class LoginView(ThrottledAPIView):
    """POST /api/auth/login/ - public, returns token + user (including is_email_verified)."""
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginAccountIPThrottle, LoginAccountThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            errors = serializer.errors
            non_field = errors.get("non_field_errors", [])
            detail = non_field[0] if non_field else "Invalid credentials."
            return Response({"detail": detail}, status=status.HTTP_401_UNAUTHORIZED)

        user = serializer.validated_data["user"]
        
        user.last_login = timezone.now()
        user.last_login_ip = client_ip(request)
        user.save(update_fields=["last_login", "last_login_ip"])

        # Invalidate old tokens and create new one (security: prevent token reuse)
        Token.objects.filter(user=user).delete()
        token = Token.objects.create(user=user)

        logger.info("User logged in: %s (admin=%s)", user.email, user.is_admin)
        return Response(
            {"token": token.key, "user": user_to_dict(user)},
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """POST /api/auth/logout/ - deletes token server-side."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            request.user.auth_token.delete()
            logger.info("User logged out: %s", request.user.email)
        except Token.DoesNotExist:
            pass
        return Response({"detail": "Logged out successfully."}, status=status.HTTP_200_OK)


class MeView(APIView):
    """GET /api/auth/me/ - re-hydrate auth state on page refresh."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"user": user_to_dict(request.user)}, status=status.HTTP_200_OK)


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        if not serializer.is_valid():
            errors = serializer.errors
            non_field = errors.get("non_field_errors", [])
            detail = non_field[0] if non_field else "Verification failed."
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()
        logger.info("Email verified for: %s", user.email)
        return Response(
            {"detail": "Email verified successfully.", "user": user_to_dict(user)},
            status=status.HTTP_200_OK,
        )


class ResendVerificationEmailView(ThrottledAPIView):
    """
    POST /api/auth/resend-verification/
    Authenticated - lets unverified users request a new verification email.
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [ResendThrottle]

    def post(self, request):
        serializer = ResendVerificationSerializer(data={}, context={"request": request})
        if not serializer.is_valid():
            errors = serializer.errors
            non_field = errors.get("non_field_errors", [])
            detail = non_field[0] if non_field else "Could not resend email."
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.validated_data["user"]
        _send_in_background(send_verification_email, user)
        return Response(
            {"detail": "Verification email sent."},
            status=status.HTTP_200_OK,
        )


class ProfileView(APIView):
    """GET /api/profile/ - full profile data including stats summary"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from apps.quiz.models import QuizSession
        from apps.flashcards.models import Deck
        from django.db import models as dm

        user = request.user
        stats = QuizSession.objects.filter(user=user).aggregate(
            total=dm.Count('id'),
            avg=dm.Avg('score_percent'),
        )

        return Response({
            'user': user_to_dict(user),
            'stats': {
                'total_quizzes': stats['total'] or 0,
                'average_score': round(stats['avg'] or 0, 1),
                'total_flashcard_sets': Deck.objects.filter(user=user).count(),
            }
        })


class UpdateProfileView(APIView):
    """POST /api/auth/update-profile/ - update username and/or email."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = UpdateProfileSerializer(
            instance=request.user,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        old_email = request.user.email
        user = serializer.save()
        if user.email != old_email:
            _send_in_background(send_verification_email, user)
        logger.info("Profile updated: %s", user.email)
        return Response({"user": user_to_dict(user)}, status=status.HTTP_200_OK)


class StudyProfileView(APIView):
    """POST /api/profile/study/ - save or skip the study step."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = StudyProfileSerializer(instance=request.user, data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        user = serializer.save()
        return Response({"user": user_to_dict(user)}, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    """POST /api/auth/change-password/ - validates old pw, sets new, rotates token."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"request": request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()

        Token.objects.filter(user=user).delete()
        new_token, _ = Token.objects.get_or_create(user=user)

        logger.info("Password changed for: %s", user.email)
        return Response(
            {"detail": "Password updated successfully.", "token": new_token.key},
            status=status.HTTP_200_OK,
        )


class UploadProfileImageView(APIView):
    """POST /api/auth/upload-profile-image/ - multipart image upload."""
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        file = request.FILES.get("profile_image")
        if not file:
            return Response(
                {"detail": "No image file provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        allowed_types = {"image/jpeg", "image/png", "image/webp", "image/gif"}
        if file.content_type not in allowed_types:
            return Response(
                {"detail": "Unsupported format. Use JPEG, PNG, WebP, or GIF."},
                status=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )

        if file.size > 5 * 1024 * 1024:
            return Response(
                {"detail": "Image must be under 5 MB."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        try:
            image_url = self._upload(file, request.user)
        except Exception:
            logger.exception("Profile image upload failed for %s", request.user.email)
            return Response(
                {"detail": "Upload failed. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        request.user.profile_image = image_url
        request.user.save(update_fields=["profile_image"])

        logger.info("Profile image updated for: %s", request.user.email)
        return Response({"user": user_to_dict(request.user)}, status=status.HTTP_200_OK)

    def _upload(self, file, user):
        import os
        from dotenv import load_dotenv
        load_dotenv()
        env = os.getenv("ENVIRONMENT", "dev")
        
        if os.getenv("STORAGE_BACKEND") == "cloudinary":
            import cloudinary.uploader
            result = cloudinary.uploader.upload(
                file,
                folder=f"lamla/{env}/profile_images/{user.id}",
                resource_type="image",
                use_filename=True,
                unique_filename=True,
            )
            return result["secure_url"]

        from django.core.files.storage import default_storage
        from django.core.files.base import ContentFile
        from django.conf import settings
        
        file.seek(0)
        path = default_storage.save(
            f"profile_images/{user.id}/{file.name}",
            ContentFile(file.read())
        )
        return f"{settings.MEDIA_URL}{path}"


class RequestPasswordResetView(ThrottledAPIView):
    """
    POST /api/auth/request-password-reset/
    Public. Accepts an email and emails a reset link if an account exists.
    The response is the same either way and never carries the uid or token.
    """
    permission_classes = [AllowAny]
    throttle_classes = [ResetIPThrottle, ResetEmailThrottle]

    def post(self, request):
        serializer = RequestPasswordResetSerializer(data=request.data)
        if serializer.is_valid():
            user = User.objects.filter(email=serializer.validated_data["email"]).first()
            if user:
                _send_in_background(send_password_reset_email, user)

        return Response(
            {"detail": "If an account with that email exists, a reset link has been sent."},
            status=status.HTTP_200_OK,
        )


class ConfirmPasswordResetView(ThrottledAPIView):
    """
    POST /api/auth/confirm-password-reset/
    Public. Validates uid + token, sets new password, invalidates existing auth tokens.
    """
    permission_classes = [AllowAny]
    throttle_classes = [ResetConfirmThrottle]

    def post(self, request):
        serializer = ConfirmPasswordResetSerializer(data=request.data)
        if not serializer.is_valid():
            errors = serializer.errors
            non_field = errors.get("non_field_errors", [])
            detail = non_field[0] if non_field else "Password reset failed."
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()

        # Invalidate all existing auth tokens — forces re-login with new password
        Token.objects.filter(user=user).delete()

        logger.info("Password reset confirmed for: %s", user.email)
        return Response(
            {"detail": "Password reset successfully. Please log in with your new password."},
            status=status.HTTP_200_OK,
        )


class DebugUsers(APIView):
    """List all users for debugging. Admin-only."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_admin:
            return Response(
                {"detail": "Admin access required."},
                status=status.HTTP_403_FORBIDDEN
            )
        from .models import User
        users = User.objects.all().values("id", "email", "username", "is_email_verified", "is_admin", "date_joined")
        return Response({"users": list(users)})

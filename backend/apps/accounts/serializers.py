import os
import logging
from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from .models import User
from .services import email_change_tokens, email_verification_tokens, password_reset_tokens

logger = logging.getLogger(__name__)

# ── Helpers ───────────────────────────────────────────────────────────────────

def user_to_dict(user):
    """Minimal safe user payload sent to the frontend."""
    return {
        "id":                user.id,
        "email":             user.email,
        "username":          user.username,
        "is_admin":          user.is_admin,
        "is_email_verified": user.is_email_verified,
        "profile_image":     user.profile_image,
        "is_donor":          user.is_donor,
        "date_joined":       user.date_joined.isoformat(),
        "study_level":       user.study_level,
        "university":        user.university,
        "programme":         user.programme,
        "year_level":        user.year_level,
        "graduation_year":   user.graduation_year,
        "needs_onboarding":  user.onboarded_at is None and not user.is_admin,
        "has_password":      user.has_usable_password(),
        "pending_email":     user.pending_email,
    }


# ── Signup ────────────────────────────────────────────────────────────────────

class SignupSerializer(serializers.Serializer):
    email    = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    username = serializers.CharField(max_length=50)

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Username cannot be blank.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_password(self, value):
        try:
            password_validation.validate_password(value)
        except ValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            email    = validated_data["email"],
            password = validated_data["password"],
            username = validated_data["username"],
        )


# ── Login ─────────────────────────────────────────────────────────────────────

class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField() # accepts email or username
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        identifier    = data.get("identifier", "").strip().lower()
        password = data.get("password", "")
        logger.debug("Login attempt for email/username=%s password=%s", identifier, "****")

        if not identifier or not password:
            raise serializers.ValidationError("Both email/username and password are required.")

        user = authenticate(
            request=self.context.get("request"),
            username=identifier,   # backend receives it as 'username'
            password=password,
        )

        if user is None:
            raise serializers.ValidationError("Incorrect credentials")

        if not user.is_active:
            raise serializers.ValidationError("This account has been deactivated.")

        data["user"] = user
        return data


# ── Email Verification ────────────────────────────────────────────────────────

class VerifyEmailSerializer(serializers.Serializer):
    uid   = serializers.CharField()
    token = serializers.CharField()

    def validate(self, data):
        # Decode the uid back to a user PK
        try:
            pk   = force_str(urlsafe_base64_decode(data["uid"]))
            user = User.objects.get(pk=pk)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise serializers.ValidationError("Invalid or expired verification link.")

        # Validate the token
        if not email_verification_tokens.check_token(user, data["token"]):
            raise serializers.ValidationError("Invalid or expired verification link.")

        if user.is_email_verified:
            raise serializers.ValidationError("This email has already been verified.")

        data["user"] = user
        return data

    def save(self):
        user = self.validated_data["user"]
        user.is_email_verified = True
        user.email_verified_at = timezone.now()
        user.save(update_fields=["is_email_verified", "email_verified_at"])
        return user


# ── Resend Verification Email ─────────────────────────────────────────────────

class ResendVerificationSerializer(serializers.Serializer):
    """
    Used by authenticated users who haven't verified yet.
    No input fields needed — we use request.user from the view.
    """

    def validate(self, data):
        user = self.context["request"].user
        if user.is_email_verified:
            raise serializers.ValidationError("Your email is already verified.")
        data["user"] = user
        return data


# ── Profile update ────────────────────────────────────────────────────────────

class UpdateProfileSerializer(serializers.Serializer):
    username = serializers.CharField(min_length=3, max_length=50, required=False, allow_blank=False)

    # The email address is locked: there is deliberately no field for it here.

    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Username cannot be blank.")
        if User.objects.filter(username__iexact=value).exclude(pk=self.context["request"].user.pk).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def update(self, instance, validated_data):
        instance.username = validated_data.get("username", instance.username)
        instance.save()
        return instance


# ── Study details ─────────────────────────────────────────────────────────────

class StudyProfileSerializer(serializers.Serializer):
    """The study step after sign-up: fill it in, or skip it."""
    skip        = serializers.BooleanField(default=False)
    username    = serializers.CharField(min_length=3, max_length=50, required=False)
    study_level = serializers.ChoiceField(choices=User.StudyLevel.choices, required=False)
    university  = serializers.CharField(max_length=150, required=False, allow_blank=True)
    programme   = serializers.CharField(max_length=150, required=False, allow_blank=True)
    year_level  = serializers.ChoiceField(choices=[100, 200, 300, 400, 500, 600], required=False)
    graduation_year = serializers.IntegerField(required=False)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate(self, data):
        if data["skip"]:
            return data
        level = data.get("study_level")
        if not level:
            raise serializers.ValidationError({"study_level": "Choose your level."})

        # "Computer   Science" and "Computer Science" are one programme.
        for field in ("university", "programme"):
            data[field] = " ".join(data.get(field, "").split())

        if level == User.StudyLevel.HIGH_SCHOOL:
            data["university"] = data["programme"] = ""
        else:
            missing = {f: "This field is required." for f in ("university", "programme") if not data[f]}
            if level == User.StudyLevel.UNDERGRADUATE:
                for field in ("year_level", "graduation_year"):
                    if field not in data:
                        missing[field] = "This field is required."
            if missing:
                raise serializers.ValidationError(missing)
            if level == User.StudyLevel.UNDERGRADUATE:
                data["programme_years"] = self._programme_years(data["year_level"], data["graduation_year"])
        return data

    def _programme_years(self, year_level, graduation_year):
        # Saved details stay valid after the graduation year has passed.
        saved = self.instance
        if (year_level, graduation_year) == (saved.year_level, saved.graduation_year):
            return saved.programme_years
        # Level 300 graduating after next year means a four-year programme.
        years = year_level // 100 + graduation_year - User.academic_year() - 1
        # Six at most, as there is no level above 600.
        if not year_level // 100 <= years <= 6:
            raise serializers.ValidationError(
                {"graduation_year": "That graduation year does not fit your level."}
            )
        return years

    def update(self, instance, validated_data):
        if not validated_data["skip"]:
            instance.username = validated_data.get("username", instance.username)
            instance.study_level = validated_data["study_level"]
            instance.university = validated_data["university"]
            instance.programme = validated_data["programme"]
            undergraduate = instance.study_level == User.StudyLevel.UNDERGRADUATE
            instance.graduation_year = validated_data["graduation_year"] if undergraduate else None
            instance.programme_years = validated_data["programme_years"] if undergraduate else None
        instance.onboarded_at = instance.onboarded_at or timezone.now()
        # A skip writes only the marker, so it can't undo details saved meanwhile.
        fields = ["onboarded_at"]
        if not validated_data["skip"]:
            fields += ["username", "study_level", "university", "programme",
                       "graduation_year", "programme_years"]
        instance.save(update_fields=fields)
        return instance


# ── Change email ──────────────────────────────────────────────────────────────

def email_available(email, user):
    """Whether `user` may move to this address."""
    if email == os.getenv("ADMIN_EMAIL", "").strip().lower():
        return False
    return not User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists()


class RequestEmailChangeSerializer(serializers.Serializer):
    """Does not say whether the address is taken: that would reveal who has an account."""
    email    = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True)

    def validate_password(self, value):
        if not self.instance.has_usable_password():
            raise serializers.ValidationError("Set a password first, using Forgot password.")
        if not self.instance.check_password(value):
            raise serializers.ValidationError("That password is incorrect.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if value == self.instance.email.lower():
            raise serializers.ValidationError("That is already your email.")
        return value

    def update(self, instance, validated_data):
        instance.pending_email = validated_data["email"]
        instance.pending_email_requested_at = timezone.now()
        instance.save(update_fields=["pending_email", "pending_email_requested_at"])
        return instance


class ConfirmEmailChangeSerializer(serializers.Serializer):
    uid   = serializers.CharField()
    token = serializers.CharField()

    def save(self):
        invalid = serializers.ValidationError({"detail": "This link is invalid or has expired."})
        with transaction.atomic():
            try:
                pk = force_str(urlsafe_base64_decode(self.validated_data["uid"]))
                user = User.objects.select_for_update().get(pk=pk)
            except (User.DoesNotExist, ValueError, TypeError, OverflowError):
                raise invalid
            if not user.pending_email or not email_change_tokens.check_token(user, self.validated_data["token"]):
                raise invalid
            if not email_available(user.pending_email, user):
                raise serializers.ValidationError({"detail": "That address is no longer available."})

            user.email = user.pending_email
            user.pending_email = ""
            user.pending_email_requested_at = None
            user.is_email_verified = True
            user.email_verified_at = timezone.now()
            user.google_sub = None  # that Google account belonged to the old address
            user.save(update_fields=[
                "email", "pending_email", "pending_email_requested_at",
                "is_email_verified", "email_verified_at", "google_sub",
            ])
        return user


# ── Request Password Reset ────────────────────────────────────────────────────

class RequestPasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


# ── Confirm Password Reset ────────────────────────────────────────────────────

class ConfirmPasswordResetSerializer(serializers.Serializer):
    uid          = serializers.CharField()
    token        = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, data):
        try:
            pk   = force_str(urlsafe_base64_decode(data["uid"]))
            user = User.objects.get(pk=pk)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise serializers.ValidationError("Invalid or expired reset link.")

        if not password_reset_tokens.check_token(user, data["token"]):
            raise serializers.ValidationError("Invalid or expired reset link.")

        data["user"] = user
        return data

    def validate_new_password(self, value):
        try:
            password_validation.validate_password(value)
        except ValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

    def save(self):
        user = self.validated_data["user"]
        user.set_password(self.validated_data["new_password"])
        user.pending_email = ""
        user.save()
        return user


# ── Password change ───────────────────────────────────────────────────────────

class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_old_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        try:
            password_validation.validate_password(value, self.context["request"].user)
        except ValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

    def save(self):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.pending_email = ""
        user.save()
        return user
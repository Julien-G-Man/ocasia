import os
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Custom manager for email-based authentication."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email address is required.")
        email = self.normalize_email(email)

        # Automatically grant admin if email matches the env-configured admin email
        admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
        if admin_email and email.lower() == admin_email:
            extra_fields.setdefault("is_admin", True)
            extra_fields.setdefault("is_staff", True)
            extra_fields.setdefault("is_superuser", True)
            # Auto-verify the admin account
            extra_fields.setdefault("is_email_verified", True)
            extra_fields.setdefault("email_verified_at", timezone.now())
        else:
            extra_fields.setdefault("is_admin", False)

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_admin", True)
        extra_fields.setdefault("is_email_verified", True)
        extra_fields.setdefault("email_verified_at", timezone.now())

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """
    Custom user model.
    - Email is the unique identifier.
    - username is the display name (unique).
    - is_admin is set server-side by matching ADMIN_EMAIL env var.
    """

    email    = models.EmailField(unique=True, db_index=True)
    username = models.CharField(max_length=50, unique=True, db_index=True)

    # Application-level admin flag (separate from Django's is_staff/is_superuser)
    is_admin = models.BooleanField(default=False)

    # Django internals
    is_active = models.BooleanField(default=True)
    is_staff  = models.BooleanField(default=False)

    profile_image = models.URLField(blank=True, null=True)

    # Google's ID for the account that signs in here; null until Google is first used.
    google_sub = models.CharField(max_length=255, unique=True, null=True, blank=True)
    
    is_email_verified  = models.BooleanField(default=False)
    email_verified_at  = models.DateTimeField(null=True, blank=True)

    is_donor = models.BooleanField(default=False)

    # A new address waiting to be confirmed; `email` is unchanged until then.
    pending_email = models.EmailField(blank=True)
    pending_email_requested_at = models.DateTimeField(null=True, blank=True)

    # Study details, self-reported: never use them to decide access.
    class StudyLevel(models.TextChoices):
        HIGH_SCHOOL = "high_school", "High school"
        UNDERGRADUATE = "undergraduate", "Undergraduate"
        POSTGRADUATE = "postgraduate", "Postgraduate"

    study_level = models.CharField(max_length=20, choices=StudyLevel.choices, blank=True)
    university  = models.CharField(max_length=150, blank=True)
    programme   = models.CharField(max_length=150, blank=True)
    # Undergraduates only. Together they give the current level, which moves up each year.
    graduation_year = models.PositiveSmallIntegerField(null=True, blank=True)
    programme_years = models.PositiveSmallIntegerField(null=True, blank=True)
    # Set when the student has filled in or skipped the study step.
    onboarded_at = models.DateTimeField(null=True, blank=True)

    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    date_joined = models.DateTimeField(default=timezone.now)
    last_login  = models.DateTimeField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD  = "email"
    REQUIRED_FIELDS = ["username"]  # prompted by createsuperuser

    class Meta:
        verbose_name        = "User"
        verbose_name_plural = "Users"
        ordering            = ["-date_joined"]

    @staticmethod
    def academic_year():
        """The calendar year the current academic year began (September)."""
        today = timezone.now()
        return today.year if today.month >= 9 else today.year - 1

    @property
    def year_level(self):
        """100, 200 ... 600 for undergraduates, otherwise None."""
        if self.study_level != self.StudyLevel.UNDERGRADUATE or not self.graduation_year:
            return None
        years_after_this_one = self.graduation_year - self.academic_year() - 1
        return min(max(self.programme_years - years_after_this_one, 1), self.programme_years) * 100

    def __str__(self):
        return f"{self.username} <{self.email}>"
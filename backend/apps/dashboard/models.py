from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class QuizExperienceRating(models.Model):
    """Stores quiz experience star ratings from authenticated and anonymous users."""

    SOURCE_CHOICES = [
        ("quiz_results", "Quiz Results"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quiz_experience_ratings",
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    source = models.CharField(max_length=40, choices=SOURCE_CHOICES, default="quiz_results", db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["source", "updated_at"]),
        ]

    def __str__(self):
        actor = self.user.email if self.user else (self.session_key or "anonymous")
        return f"{actor} rated {self.rating}/5"


class AnonymousUsageEvent(models.Model):
    """Ephemeral activity log for unauthenticated API usage (24h retention)."""

    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    method = models.CharField(max_length=10)
    path = models.CharField(max_length=255, db_index=True)
    query_string = models.CharField(max_length=255, blank=True)
    status_code = models.PositiveSmallIntegerField(db_index=True)
    request_chars = models.PositiveIntegerField(default=0)
    response_chars = models.PositiveIntegerField(default=0)
    tutor_message = models.TextField(blank=True)
    tutor_response = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["path", "created_at"]),
        ]

    @classmethod
    def purge_expired(cls, hours: int = 24) -> int:
        cutoff = timezone.now() - timezone.timedelta(hours=hours)
        deleted, _ = cls.objects.filter(created_at__lt=cutoff).delete()
        return int(deleted)


class AIResponseLatency(models.Model):
    """Per-request AI latency log. Kept for 30 days; used for avg response time stats."""

    CHAT = 'chat'
    QUIZ = 'quiz'
    FLASHCARDS = 'flashcards'
    FEATURE_CHOICES = [
        (CHAT, 'Chat'),
        (QUIZ, 'Quiz'),
        (FLASHCARDS, 'Flashcards'),
    ]

    feature = models.CharField(max_length=20, choices=FEATURE_CHOICES, db_index=True)
    duration_ms = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['feature', 'created_at'])]

    @classmethod
    def purge_old(cls, days: int = 30) -> int:
        cutoff = timezone.now() - timezone.timedelta(days=days)
        deleted, _ = cls.objects.filter(created_at__lt=cutoff).delete()
        return int(deleted)


class ContactMessage(models.Model):
    """A message from the public contact form, kept for the admin dashboard."""

    name = models.CharField(max_length=120)
    email = models.EmailField(max_length=254)
    title = models.CharField(max_length=180)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class DeletedUser(models.Model):
    """An account an admin removed, with everything needed to bring it back."""

    user_id = models.PositiveBigIntegerField()
    email = models.EmailField(max_length=254)
    username = models.CharField(max_length=50)
    deleted_by = models.EmailField(max_length=254)
    deleted_at = models.DateTimeField(auto_now_add=True, db_index=True)
    data = models.JSONField()  # holds the password hash: never return it from the API

    class Meta:
        ordering = ["-deleted_at"]


class SystemSettings(models.Model):
    """Global system configuration accessible only to admins."""
    
    # Feature toggles
    features_quiz_enabled = models.BooleanField(default=True, help_text="Enable/disable quiz feature")
    features_flashcard_enabled = models.BooleanField(default=True, help_text="Enable/disable flashcard feature")
    features_chat_enabled = models.BooleanField(default=True, help_text="Enable/disable chat feature")
    features_materials_enabled = models.BooleanField(default=True, help_text="Enable/disable materials upload")
    
    # File upload limits
    max_upload_size_mb = models.IntegerField(default=25, help_text="Maximum file upload size in MB")
    allowed_file_types = models.TextField(
        default="pdf,docx,doc,txt,xlsx,xls,pptx,ppt",
        help_text="Comma-separated list of allowed file extensions"
    )
    
    # Quiz settings
    default_quiz_time_limit_minutes = models.IntegerField(default=30, help_text="Default quiz time limit in minutes")
    max_quiz_questions = models.IntegerField(default=100, help_text="Maximum questions per quiz")
    
    # System behavior
    maintenance_mode = models.BooleanField(default=False, help_text="Enable maintenance mode (blocks user access)")
    maintenance_message = models.TextField(blank=True, help_text="Message shown during maintenance mode")
    
    # Rate limiting
    chatbot_daily_limit = models.IntegerField(default=0, help_text="Chat messages per user per day (0=unlimited)")
    quiz_daily_limit = models.IntegerField(default=0, help_text="Quizzes per user per day (0=unlimited)")
    
    # General settings
    platform_name = models.CharField(max_length=255, default="Ocasia")
    support_email = models.EmailField(blank=True, help_text="Contact email for support requests")
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="settings_updates"
    )
    
    class Meta:
        db_table = 'system_settings'
        verbose_name = 'System Settings'
        verbose_name_plural = 'System Settings'
    
    def __str__(self):
        return f"System Settings (updated {self.updated_at.strftime('%Y-%m-%d %H:%M')})"
    
    @classmethod
    def get_instance(cls):
        """Get or create the singleton system settings instance."""
        instance, _ = cls.objects.get_or_create(pk=1)
        return instance


class DailyUsage(models.Model):
    """What each user has used of the admin's daily limits. Kept in the database so a restart doesn't reset it."""

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="daily_usage")
    day = models.DateField()
    kind = models.CharField(max_length=10)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "day", "kind"], name="one_daily_usage_per_kind"),
        ]


__all__ = ["DailyUsage", "DeletedUser", "SystemSettings", "QuizExperienceRating", "AnonymousUsageEvent", "AIResponseLatency", "ContactMessage"]

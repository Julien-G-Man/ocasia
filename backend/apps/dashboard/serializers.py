from rest_framework import serializers
from .models import SystemSettings

class ContactFormSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=5, max_length=180)
    name = serializers.CharField(min_length=2, max_length=120)
    email = serializers.EmailField(max_length=254)
    message = serializers.CharField(min_length=10, max_length=5000)
    # The browser sets this when EmailJS has already emailed the message.
    already_emailed = serializers.BooleanField(default=False)


class NewsletterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class QuizFeedbackSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    source = serializers.CharField(max_length=40, required=False, default="quiz_results")


class SystemSettingsSerializer(serializers.ModelSerializer):
    """Serializer for system settings."""
    
    updated_by_username = serializers.CharField(
        source='updated_by.username',
        read_only=True,
        allow_null=True
    )
    
    class Meta:
        model = SystemSettings
        fields = [
            'id',
            'features_quiz_enabled',
            'features_flashcard_enabled',
            'features_chat_enabled',
            'features_materials_enabled',
            'max_upload_size_mb',
            'allowed_file_types',
            'default_quiz_time_limit_minutes',
            'max_quiz_questions',
            'maintenance_mode',
            'maintenance_message',
            'chatbot_daily_limit',
            'quiz_daily_limit',
            'platform_name',
            'support_email',
            'created_at',
            'updated_at',
            'updated_by_username',
        ]
        read_only_fields = [
            'id',
            'created_at',
            'updated_at',
            'updated_by_username',
        ]

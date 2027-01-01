"""Request serializers for the quiz API."""

from rest_framework import serializers

MAX_MCQ = 30
MAX_SHORT = 10


class QuizGenerateRequestSerializer(serializers.Serializer):
    subject = serializers.CharField(required=False, allow_blank=True, default="General")
    extractedText = serializers.CharField(required=False, allow_blank=True, default="")
    num_mcq = serializers.IntegerField(required=False, default=7, min_value=0, max_value=MAX_MCQ)
    num_short = serializers.IntegerField(required=False, default=0, min_value=0, max_value=MAX_SHORT)
    difficulty = serializers.CharField(required=False, allow_blank=True, default="medium")
    source_type = serializers.CharField(required=False, allow_blank=True, default="text")
    source_filename = serializers.CharField(required=False, allow_blank=True, default="")
    quiz_time = serializers.IntegerField(required=False, default=10, min_value=1, max_value=180)


class QuickQuizRequestSerializer(serializers.Serializer):
    prompt = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)
    num_questions = serializers.ChoiceField(choices=[5, 10, 20], default=10)
    quiz_time = serializers.ChoiceField(choices=[5, 10, 20], default=10)


class QuizSubmitRequestSerializer(serializers.Serializer):
    quiz_data = serializers.DictField()
    user_answers = serializers.DictField(required=False, default=dict)
    quiz_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    duration_minutes = serializers.IntegerField(required=False, default=0, min_value=0)
    time_limit = serializers.IntegerField(required=False, default=0, min_value=0)
    exam_mode = serializers.BooleanField(required=False, default=False)
    practice = serializers.BooleanField(required=False, default=False)  # a retry: graded, not recorded

    def validate_quiz_data(self, value):
        """The client sends the questions back, and each written one costs a model call."""
        mcq = value.get("mcq_questions") or []
        short = value.get("short_questions") or []
        if not (isinstance(mcq, list) and isinstance(short, list)):
            raise serializers.ValidationError("Questions must be lists.")
        questions = mcq + short
        if not all(isinstance(question, dict) for question in questions):
            raise serializers.ValidationError("Each question must be an object.")
        # The same test submit_quiz uses to decide what the model grades.
        written = [q for q in questions if q.get("type") != "mcq" and not q.get("options")]
        if len(questions) > MAX_MCQ + MAX_SHORT or len(written) > MAX_SHORT:
            raise serializers.ValidationError("This quiz has too many questions.")
        return value


class QuizYouTubeRequestSerializer(serializers.Serializer):
    url = serializers.URLField()

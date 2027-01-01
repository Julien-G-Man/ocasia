"""Request bodies for the Clash endpoints. Ranges are enforced in ``services``."""

from rest_framework import serializers


def _required(message):
    return {"required": message, "blank": message, "null": message}


class CreateClashSerializer(serializers.Serializer):
    subject = serializers.CharField(
        max_length=200,
        error_messages={**_required("Subject is required."),
                        "max_length": "Subject must be 200 characters or fewer."},
    )
    difficulty = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    num_questions = serializers.IntegerField(required=False, allow_null=True)
    time_per_question = serializers.IntegerField(required=False, allow_null=True)
    study_text = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class JoinClashSerializer(serializers.Serializer):
    room_code = serializers.CharField(error_messages=_required("Room code is required."))

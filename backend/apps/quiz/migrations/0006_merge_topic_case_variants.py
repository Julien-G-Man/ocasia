"""Merge TopicPerformance rows that differ only in letter case."""

from django.db import migrations
from django.db.models import Count
from django.db.models.functions import Lower


def merge(apps, schema_editor):
    TopicPerformance = apps.get_model("quiz", "TopicPerformance")
    keyed = TopicPerformance.objects.annotate(key=Lower("topic"))
    duplicates = list(keyed.values("user_id", "key").annotate(n=Count("id")).filter(n__gt=1))
    for group in duplicates:
        rows = list(
            keyed.filter(user_id=group["user_id"], key=group["key"]).order_by("-last_attempted", "-id")
        )
        # Same weighting as live updates: a row counts for at most 10 questions.
        weights = [min(row.total_questions, 10) for row in rows]
        accuracy = sum(row.accuracy * w for row, w in zip(rows, weights)) / (sum(weights) or 1)
        keep, extra = rows[0], rows[1:]
        # update() leaves last_attempted (auto_now) as it was.
        TopicPerformance.objects.filter(pk=keep.pk).update(
            total_questions=sum(row.total_questions for row in rows),
            correct_answers=sum(row.correct_answers for row in rows),
            accuracy=round(accuracy, 2),
        )
        TopicPerformance.objects.filter(pk__in=[row.pk for row in extra]).delete()


class Migration(migrations.Migration):
    dependencies = [("quiz", "0005_generatedquiz")]

    operations = [migrations.RunPython(merge, migrations.RunPython.noop)]

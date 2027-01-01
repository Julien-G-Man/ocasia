from datetime import datetime, time, timedelta
from django.utils import timezone


def due_before():
    """Cards are due by the day, so one scheduled for this evening counts all day."""
    tomorrow = timezone.localdate() + timedelta(days=1)
    return timezone.make_aware(datetime.combine(tomorrow, time.min))


def review(card, quality: int):
    """Apply a study rating. Remembering a card before it is due is practice only,
    so cramming can't push its next review further away."""
    if quality >= 3 and card.next_review >= due_before():
        return
    update_sm2(card, quality)


def update_sm2(card, quality: int):
    """
    quality: 0-5
    """

    quality = max(0, min(5, int(quality)))

    if quality < 3:
        card.repetition = 0
        card.interval = 1
    else:
        if card.repetition == 0:
            card.interval = 1
        elif card.repetition == 1:
            card.interval = 6
        else:
            card.interval = round(card.interval * card.ease_factor)

        card.repetition += 1

    card.ease_factor += (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))

    if card.ease_factor < 1.3:
        card.ease_factor = 1.3

    now = timezone.now()
    card.next_review = now + timedelta(days=card.interval)
    card.last_review = now

    card.save()

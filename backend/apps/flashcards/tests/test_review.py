"""Study ratings and which cards are due."""

import json
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.accounts.models import User
from apps.flashcards.models import Deck, Flashcard
from apps.flashcards.scheduling import review


class ReviewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="ama@example.com", username="ama")
        self.deck = Deck.objects.create(user=self.user, title="Cells", subject="Biology")

    def _card(self, **fields):
        return Flashcard.objects.create(deck=self.deck, question="Q", answer="A", **fields)

    def test_cramming_does_not_push_a_card_away(self):
        card = self._card()

        for _ in range(4):
            review(card, 4)

        self.assertEqual((card.repetition, card.interval), (1, 1))

    def test_forgetting_a_card_early_still_counts(self):
        card = self._card(repetition=3, interval=15, next_review=timezone.now() + timedelta(days=9))

        review(card, 0)

        self.assertEqual((card.repetition, card.interval), (0, 1))

    def test_a_due_card_moves_forward(self):
        card = self._card(repetition=1, next_review=timezone.now() - timedelta(days=2))

        review(card, 4)

        self.assertEqual(card.interval, 6)

    def test_deck_marks_due_cards_and_lists_them_first(self):
        later = self._card(next_review=timezone.now() + timedelta(days=5))
        due = self._card()

        response = self.client.get(
            f"/api/flashcards/deck/{self.deck.id}/",
            HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}",
            secure=True,
        )

        cards = json.loads(response.content)["cards"]
        self.assertEqual([(c["id"], c["due"]) for c in cards], [(due.id, True), (later.id, False)])

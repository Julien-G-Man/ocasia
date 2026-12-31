"""Editing a flashcard."""

from unittest.mock import patch

from django.db import connection
from django.test import TransactionTestCase, override_settings
from rest_framework.authtoken.models import Token

from apps.accounts.models import User
from apps.flashcards.models import Deck, Flashcard


@override_settings(SECURE_SSL_REDIRECT=False)
class UpdateFlashcardTests(TransactionTestCase):
    # TransactionTestCase, so the view does not run inside a transaction the test opened.
    def test_editing_a_card_saves_it(self):
        user = User.objects.create_user(email="ama@example.com", username="ama")
        token = Token.objects.create(user=user)
        deck = Deck.objects.create(user=user, title="Cells", subject="Biology")
        card = Flashcard.objects.create(deck=deck, question="Q", answer="A")

        # Make SQLite refuse a row lock outside a transaction, as Postgres does.
        with patch.object(connection.features, "has_select_for_update", True), \
                patch.object(connection.ops, "for_update_sql", return_value=""):
            response = self.client.post(
                "/api/flashcards/cards/update/",
                {"card_id": card.id, "question": "New", "answer": "Better"},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Token {token.key}",
            )

        self.assertEqual(response.status_code, 200)
        card.refresh_from_db()
        self.assertEqual((card.question, card.answer), ("New", "Better"))

from django.urls import path

from . import views

urlpatterns = [

    # Extraction and generation
    path("flashcards/ajax-extract-text/", views.FlashcardExtractTextView.as_view(), name="flashcards_extract_text"),
    path("flashcards/generate/", views.GenerateFlashcardsView.as_view(), name="flashcards_generate"),

    # Deck management
    path("flashcards/decks/", views.DeckListView.as_view(), name="flashcards_decks"),
    path("flashcards/history/", views.HistoryView.as_view(), name="flashcards_history"),
    path("flashcards/decks/<int:deck_id>/", views.DeckCardsView.as_view(), name="flashcards_deck_cards"),
    path("flashcards/decks/save/",views.SaveDeckView.as_view(), name="flashcards_save_deck"),
    # Aliases matching simplified docs
    path("flashcards/deck/<int:deck_id>/", views.DeckCardsView.as_view(), name="flashcards_deck_cards_alias"),
    path("flashcards/save/", views.SaveDeckView.as_view(), name="flashcards_save_deck_alias"),

    # Study system
    path("flashcards/review/",views.ReviewFlashcardView.as_view(), name="flashcards_review"),

    # AI tutor follow-up
    path("flashcards/explain/",views.ExplainFlashcardView.as_view(), name="flashcards_explain"),

    # Card management
    path("flashcards/cards/update/", views.UpdateFlashcardView.as_view(), name="flashcards_update_card"),
    path("flashcards/cards/<int:card_id>/delete/", views.DeleteFlashcardView.as_view(), name="flashcards_delete_card"),
]

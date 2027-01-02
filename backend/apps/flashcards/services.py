"""Flashcard business logic and database access; AI runs on Django's in-process engine."""

import asyncio
import json
import logging
import re
from time import perf_counter

from asgiref.sync import async_to_sync
from django.core.cache import cache
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import transaction
from django.db.models import Count, Q

from apps.core.ai_engine import ai_client
from apps.core.ai_engine.utils import _coerce_text, _extract_json_substring
from apps.dashboard.models import AIResponseLatency
from apps.flashcards.models import Deck, Flashcard
from apps.flashcards.prompts import (
    build_explain_prompt,
    build_flashcards_prompt,
    build_flashcards_repair_prompt,
)
from apps.flashcards.scheduling import due_before, review

logger = logging.getLogger(__name__)
_CARD_WRAPPER_KEYS = ("cards", "flashcards", "items", "data", "results", "questions")

# Upper bound on a whole request, including provider fallbacks and JSON repair.
GENERATE_TIMEOUT_SECONDS = 60
EXPLAIN_TIMEOUT_SECONDS = 40


class FlashcardError(Exception):
    """A request that cannot be met. The message is shown to the user."""

    def __init__(self, detail: str, status_code: int = 400, errors=None):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.errors = errors


class FlashcardGenerationError(ValueError):
    """The provider responded, but its flashcards could not be validated."""


def _parse_response(raw):
    if isinstance(raw, (list, dict)):
        return raw
    text = _coerce_text(raw)
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return _extract_json_substring(text)


def _normalize_cards(raw, limit: int) -> list[dict]:
    if isinstance(raw, dict):
        wrapped = next((raw[key] for key in _CARD_WRAPPER_KEYS if isinstance(raw.get(key), list)), None)
        if wrapped is None:
            wrapped = next((value for value in raw.values() if isinstance(value, list)), [])
        raw = wrapped
    if not isinstance(raw, list):
        return []

    cards, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or item.get("front") or "").strip()[:2000]
        answer = str(item.get("answer") or item.get("back") or "").strip()[:4000]
        key = (" ".join(question.casefold().split()), " ".join(answer.casefold().split()))
        if question and answer and key not in seen:
            seen.add(key)
            cards.append({"question": question, "answer": answer})
        if len(cards) >= limit:
            break
    return cards


class FlashcardService:
    """A user's decks and cards, and the AI behind them."""

    def __init__(self, user=None):
        self.user = user

    # -- AI -----------------------------------------------------------------

    @staticmethod
    async def generate_flashcards(
        *, text: str, subject: str, num_cards: int = 10,
        difficulty: str = "intermediate", prompt: str = "",
    ) -> dict:
        """Generate cards with AI Engine provider fallback and validate service output."""
        subject = subject.strip() if isinstance(subject, str) else ""
        text = text.strip() if isinstance(text, str) else ""
        prompt = prompt.strip() if isinstance(prompt, str) else ""
        if not subject:
            raise ValueError("Subject is required.")
        if len(text) < 30:
            raise ValueError("Study text must contain at least 30 characters.")
        if len(text) > 50_000:
            text = text[:50_000]
        try:
            num_cards = max(1, min(int(num_cards), 25))
        except (TypeError, ValueError) as exc:
            raise ValueError("Number of cards must be an integer.") from exc
        difficulty = str(difficulty or "").lower()
        difficulty = difficulty if difficulty in {"beginner", "intermediate", "exam"} else "intermediate"

        token_budget = max(1200, num_cards * 80)  # 25 cards with maths overrun 1200
        raw = await ai_client.generate_text(
            build_flashcards_prompt(
                subject=subject, text=text, num_cards=num_cards,
                difficulty=difficulty, additional_instructions=prompt[:1500],
            ),
            max_tokens=token_budget,
            timeout=30,
        )
        cards = _normalize_cards(_parse_response(raw), num_cards)
        if not cards:
            logger.warning("Flashcard provider returned invalid output; attempting one repair.")
            repaired = await ai_client.generate_text(
                build_flashcards_repair_prompt(_coerce_text(raw)[:6000]),
                max_tokens=token_budget,
                timeout=30,
            )
            cards = _normalize_cards(_parse_response(repaired), num_cards)
        if not cards:
            raise FlashcardGenerationError("AI returned an invalid flashcards format.")
        return {"cards": cards, "fallback_used": False}

    @staticmethod
    async def explain_flashcard(*, question: str, answer: str) -> str:
        """Explain a missed flashcard in a few beginner-friendly sentences."""
        raw = await ai_client.generate_text(
            build_explain_prompt(question, answer), max_tokens=200, timeout=30
        )
        explanation = _coerce_text(raw)
        if not explanation:
            raise FlashcardGenerationError("AI returned an empty explanation.")
        return explanation

    def generate(self, **request) -> dict:
        """generate_flashcards for a sync caller, with a time limit and latency logging."""
        started = perf_counter()
        result = async_to_sync(asyncio.wait_for)(self.generate_flashcards(**request), GENERATE_TIMEOUT_SECONDS)
        _record_latency("flashcards", int((perf_counter() - started) * 1000))
        return result

    def explain(self, *, before_generating, card_id=None, question="", answer="") -> dict:
        """Explain a card, reusing the stored explanation if it has one.

        ``before_generating`` is called only when the AI is about to be used, so
        stored explanations don't count against the caller's limit.
        """
        card = None
        if card_id:
            card = self._card(card_id)
            if card.explanation:
                return {"explanation": card.explanation}
            question, answer = card.question, card.answer

        before_generating()
        explanation = async_to_sync(asyncio.wait_for)(
            self.explain_flashcard(question=question, answer=answer), EXPLAIN_TIMEOUT_SECONDS
        )
        if card:
            card.explanation = explanation
            card.save(update_fields=["explanation"])
        return {"explanation": explanation, "fallback_used": False}

    # -- Decks --------------------------------------------------------------

    def save_deck(self, subject: str, cards: list) -> int:
        with transaction.atomic():
            deck = Deck.objects.create(user=self.user, title=subject, subject=subject)
            Flashcard.objects.bulk_create(
                [Flashcard(deck=deck, question=c["question"], answer=c["answer"]) for c in cards]
            )
        cache.delete_many([f'flash:hist:{self.user.id}', 'admin:stats'])
        return deck.id

    def list_decks(self, page: int, page_size: int) -> dict:
        decks = Deck.objects.filter(user=self.user).annotate(
            card_count=Count("cards"),
            due_today=Count("cards", filter=Q(cards__next_review__lt=due_before())),
        ).order_by("-created_at")

        paginator = Paginator(decks, page_size)
        try:
            page_obj = paginator.page(page)
        except PageNotAnInteger:
            page_obj = paginator.page(1)
        except EmptyPage:
            page_obj = paginator.page(paginator.num_pages)

        return {
            "decks": [
                {
                    "id": d.id,
                    "title": d.title,
                    "created_at": d.created_at.isoformat(),
                    "card_count": d.card_count,
                    "due_today": d.due_today,
                }
                for d in page_obj
            ],
            "pagination": {
                "current_page": page_obj.number,
                "total_pages": paginator.num_pages,
                "total_count": paginator.count,
                "page_size": page_size,
                "has_next": page_obj.has_next(),
                "has_previous": page_obj.has_previous(),
            },
        }

    def history(self) -> dict:
        cache_key = f'flash:hist:{self.user.id}'
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        decks = (
            Deck.objects.filter(user=self.user)
            .annotate(card_count=Count("cards"))
            .order_by("-created_at")[:30]
        )
        result = {
            "history": [
                {
                    "id": d.id,
                    "title": d.title,
                    "subject": d.subject,
                    "card_count": d.card_count,
                    "created_at": d.created_at.isoformat(),
                }
                for d in decks
            ]
        }
        cache.set(cache_key, result, timeout=120)
        return result

    def deck_cards(self, deck_id: int) -> dict:
        deck = self._deck(deck_id)
        cards = Flashcard.objects.filter(
            deck_id=deck_id,
            deck__user=self.user,
        ).order_by("next_review", "id").values("id", "question", "answer", "next_review")

        cutoff = due_before()
        return {
            "title": deck.title,
            "cards": [{**card, "due": card.pop("next_review") < cutoff} for card in cards],
        }

    def delete_deck(self, deck_id: int) -> None:
        self._deck(deck_id).delete()

    # -- Cards --------------------------------------------------------------

    def review_card(self, card_id: int, quality: int) -> None:
        review(self._card(card_id), quality)

    def update_card(self, card_id: int, question: str, answer: str) -> dict:
        # select_for_update() only works inside a transaction.
        with transaction.atomic():
            card = self._card(card_id, lock=True)
            card.question = question
            card.answer = answer
            card.save(update_fields=["question", "answer"])
        return {"id": card.id, "question": card.question, "answer": card.answer}

    def delete_card(self, card_id: int) -> int:
        """Delete a card and return the id of the deck it was in."""
        card = self._card(card_id)
        deck_id = card.deck_id
        card.delete()
        return deck_id

    # -- Lookups limited to the user's own rows -----------------------------

    def _deck(self, deck_id: int) -> Deck:
        deck = Deck.objects.filter(id=deck_id, user=self.user).first()
        if not deck:
            raise FlashcardError("Deck not found", 404)
        return deck

    def _card(self, card_id: int, lock: bool = False) -> Flashcard:
        cards = Flashcard.objects.select_for_update() if lock else Flashcard.objects
        try:
            return cards.get(id=card_id, deck__user=self.user)
        except Flashcard.DoesNotExist:
            raise FlashcardError("Flashcard not found", 404)


def _record_latency(feature: str, duration_ms: int) -> None:
    try:
        AIResponseLatency.objects.create(feature=feature, duration_ms=duration_ms)
    except Exception:
        pass

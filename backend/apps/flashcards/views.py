import asyncio
import json
import logging
from time import perf_counter
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_http_methods
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from asgiref.sync import sync_to_async
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed
from django.db import transaction
from django.db.models import Count, Q
from .models import Deck, Flashcard
from .scheduling import due_before, review
from .serializers import (
    GenerateFlashcardsRequestSerializer,
    SaveDeckRequestSerializer,
    ReviewFlashcardRequestSerializer,
    ExplainFlashcardRequestSerializer,
    UpdateFlashcardRequestSerializer,
)
from apps.core.ai_engine import APIIntegrationError
from apps.core.ai_limits import AIExplainThrottle, AIGenerateThrottle, over_ai_limit
from . import services

logger = logging.getLogger(__name__)

# Upper bound on a whole request, including provider fallbacks and JSON repair.
GENERATE_TIMEOUT_SECONDS = 60
EXPLAIN_TIMEOUT_SECONDS = 40


async def _record_ai_latency(feature: str, duration_ms: int) -> None:
    try:
        from apps.dashboard.models import AIResponseLatency
        await sync_to_async(AIResponseLatency.objects.create)(
            feature=feature, duration_ms=duration_ms
        )
    except Exception:
        pass


def _parse_json_body(request):
    if not request.body:
        return None, JsonResponse({"error": "Request body is required"}, status=400)

    try:
        return json.loads(request.body), None
    except json.JSONDecodeError:
        return None, JsonResponse({"error": "Invalid JSON body"}, status=400)


def _serializer_error_response(serializer):
    return JsonResponse(
        {
            "error": "Invalid request data",
            "details": serializer.errors,
        },
        status=400,
    )

def _get_authenticated_user(request):
    """
    Authenticate API requests using DRF token auth.
    Returns (user, error_response). error_response is None on success.
    """
    try:
        auth_result = TokenAuthentication().authenticate(request)
    except AuthenticationFailed as exc:
        return None, JsonResponse({"detail": str(exc)}, status=401)

    if auth_result is None:
        return None, JsonResponse(
            {"detail": "Authentication credentials were not provided."},
            status=401
        )

    user, _token = auth_result
    if not user or not user.is_active:
        return None, JsonResponse({"detail": "Invalid user."}, status=401)

    return user, None


async def _get_authenticated_user_async(request):
    """
    Async-safe token authentication for async views.
    TokenAuthentication touches DB, so run in a thread.
    """
    try:
        auth_result = await sync_to_async(
            TokenAuthentication().authenticate,
            thread_sensitive=True
        )(request)
    except AuthenticationFailed as exc:
        return None, JsonResponse({"detail": str(exc)}, status=401)

    if auth_result is None:
        return None, JsonResponse(
            {"detail": "Authentication credentials were not provided."},
            status=401
        )

    user, _token = auth_result
    if not user or not user.is_active:
        return None, JsonResponse({"detail": "Invalid user."}, status=401)

    return user, None


@csrf_exempt
@require_POST
async def generate_flashcards(request):
    try:
        _user, auth_error = await _get_authenticated_user_async(request)
        if auth_error:
            return auth_error

        data, json_error = _parse_json_body(request)
        if json_error:
            return json_error

        serializer = GenerateFlashcardsRequestSerializer(data=data)
        if not serializer.is_valid():
            return _serializer_error_response(serializer)

        payload = serializer.validated_data

        limited = await over_ai_limit(AIGenerateThrottle, _user)
        if limited:
            return limited

        _t0 = perf_counter()
        result = await asyncio.wait_for(
            services.generate_flashcards(
                subject=payload["subject"],
                text=payload["text"],
                prompt=payload.get("prompt", ""),
                num_cards=payload["num_cards"],
                difficulty=payload["difficulty"],
            ),
            timeout=GENERATE_TIMEOUT_SECONDS,
        )
        asyncio.create_task(_record_ai_latency('flashcards', int((perf_counter() - _t0) * 1000)))

        return JsonResponse(result)

    except asyncio.TimeoutError:
        return JsonResponse({"error": "Flashcard generation timed out"}, status=504)
    except services.FlashcardGenerationError as exc:
        logger.warning("Flashcards provider returned invalid output: %s", exc)
        return JsonResponse({"error": str(exc)}, status=502)
    except APIIntegrationError as exc:
        logger.warning("Flashcards provider unavailable: %s", exc)
        return JsonResponse({"error": "Flashcard generation service is unavailable"}, status=503)
    except Exception:
        logger.exception("Unexpected error in generate_flashcards")
        return JsonResponse({"error": "Failed to generate flashcards"}, status=500)


@csrf_exempt
@require_POST
def save_flashcard_deck(request):
    user, auth_error = _get_authenticated_user(request)
    if auth_error:
        return auth_error

    data, json_error = _parse_json_body(request)
    if json_error:
        return json_error

    serializer = SaveDeckRequestSerializer(data=data)
    if not serializer.is_valid():
        return _serializer_error_response(serializer)

    payload = serializer.validated_data

    try:
        with transaction.atomic():
            deck = Deck.objects.create(
                user=user,
                title=payload["subject"],
                subject=payload["subject"],
            )

            cards = payload["cards"]
            objs = [
                Flashcard(
                    deck=deck,
                    question=c["question"],
                    answer=c["answer"],
                )
                for c in cards
            ]

            Flashcard.objects.bulk_create(objs)

        cache.delete_many([f'flash:hist:{user.id}', 'admin:stats'])
        return JsonResponse({"deck_id": deck.id}, status=201)
    except Exception:
        logger.exception("Failed to save flashcard deck for user_id=%s", user.id)
        return JsonResponse({"error": "Failed to save flashcard deck"}, status=500)
    

def get_decks(request):
    user, auth_error = _get_authenticated_user(request)
    if auth_error:
        return auth_error

    try:
        decks = Deck.objects.filter(user=user).annotate(
            card_count=Count("cards"),
            due_today=Count("cards", filter=Q(cards__next_review__lt=due_before())),
        ).order_by("-created_at")

        # Pagination support
        page = request.GET.get("page", 1)
        page_size = request.GET.get("page_size", 20)

        try:
            page = int(page)
            page_size = min(int(page_size), 100)  # Max 100 per page
        except (ValueError, TypeError):
            return JsonResponse({"error": "Invalid pagination parameters"}, status=400)

        paginator = Paginator(decks, page_size)

        try:
            page_obj = paginator.page(page)
        except PageNotAnInteger:
            page_obj = paginator.page(1)
        except EmptyPage:
            page_obj = paginator.page(paginator.num_pages)

        return JsonResponse(
            {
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
                }
            }
        )
    except Exception:
        logger.exception("Failed to fetch decks for user_id=%s", user.id)
        return JsonResponse({"error": "Failed to fetch decks"}, status=500)


def get_flashcards_history(request):
    user, auth_error = _get_authenticated_user(request)
    if auth_error:
        return auth_error

    cache_key = f'flash:hist:{user.id}'
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    try:
        decks = (
            Deck.objects.filter(user=user)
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
        return JsonResponse(result)
    except Exception:
        logger.exception("Failed to fetch flashcards history for user_id=%s", user.id)
        return JsonResponse({"error": "Failed to fetch flashcards history"}, status=500)
    
@csrf_exempt
@require_http_methods(["GET", "DELETE"])
def get_deck_cards(request, deck_id):
    user, auth_error = _get_authenticated_user(request)
    if auth_error:
        return auth_error

    deck = Deck.objects.filter(id=deck_id, user=user).first()

    if request.method == "DELETE":
        if not deck:
            return JsonResponse({"error": "Deck not found"}, status=404)

        try:
            deck.delete()
            return JsonResponse({"status": "deleted"})
        except Exception:
            logger.exception("Failed to delete deck_id=%s for user_id=%s", deck_id, user.id)
            return JsonResponse({"error": "Failed to delete deck"}, status=500)

    if not deck:
        return JsonResponse({"error": "Deck not found"}, status=404)

    try:
        cards = Flashcard.objects.filter(
            deck_id=deck_id,
            deck__user=user,
        ).order_by("next_review", "id").values("id", "question", "answer", "next_review")

        cutoff = due_before()
        return JsonResponse(
            {
                "title": deck.title,
                "cards": [{**card, "due": card.pop("next_review") < cutoff} for card in cards],
            }
        )
    except Exception:
        logger.exception("Failed to fetch deck cards for deck_id=%s user_id=%s", deck_id, user.id)
        return JsonResponse({"error": "Failed to fetch deck cards"}, status=500)
    
@csrf_exempt
@require_POST
def review_flashcard(request):
    user, auth_error = _get_authenticated_user(request)
    if auth_error:
        return auth_error

    try:
        data, json_error = _parse_json_body(request)
        if json_error:
            return json_error

        serializer = ReviewFlashcardRequestSerializer(data=data)
        if not serializer.is_valid():
            return _serializer_error_response(serializer)

        payload = serializer.validated_data

        card = Flashcard.objects.get(
            id=payload["card_id"],
            deck__user=user,
        )

        review(card, payload["quality"])
        return JsonResponse({"status": "updated"})
    except Flashcard.DoesNotExist:
        return JsonResponse({"error": "Flashcard not found"}, status=404)
    except Exception:
        logger.exception("Failed to review flashcard for user_id=%s", user.id)
        return JsonResponse({"error": "Failed to review flashcard"}, status=500)


@csrf_exempt
@require_POST
async def explain_flashcard(request):
    user, auth_error = await _get_authenticated_user_async(request)
    if auth_error:
        return auth_error

    try:
        data, json_error = _parse_json_body(request)
        if json_error:
            return json_error

        serializer = ExplainFlashcardRequestSerializer(data=data)
        if not serializer.is_valid():
            return _serializer_error_response(serializer)

        payload = serializer.validated_data
        card_id = payload.get("card_id")
        
        # If card_id is provided, check cache first
        if card_id:
            try:
                card = await sync_to_async(Flashcard.objects.get)(
                    id=card_id,
                    deck__user=user,
                )
                
                # Return cached explanation if available
                if card.explanation:
                    return JsonResponse({"explanation": card.explanation})
                
                # Use card's question and answer
                question = card.question
                answer = card.answer
            except Flashcard.DoesNotExist:
                return JsonResponse({"error": "Flashcard not found"}, status=404)
        else:
            # Use provided question and answer
            question = payload["question"]
            answer = payload["answer"]

        limited = await over_ai_limit(AIExplainThrottle, user)  # cached ones above are free
        if limited:
            return limited

        explanation = await asyncio.wait_for(
            services.explain_flashcard(question=question, answer=answer),
            timeout=EXPLAIN_TIMEOUT_SECONDS,
        )

        # Cache the explanation if card_id was provided
        if card_id:
            card.explanation = explanation
            await sync_to_async(card.save)(update_fields=["explanation"])

        return JsonResponse({"explanation": explanation, "fallback_used": False})
    except asyncio.TimeoutError:
        return JsonResponse({"error": "Flashcard explanation timed out"}, status=504)
    except services.FlashcardGenerationError as exc:
        logger.warning("Flashcards explain provider returned nothing: %s", exc)
        return JsonResponse({"error": str(exc)}, status=502)
    except APIIntegrationError as exc:
        logger.warning("Flashcards explain provider unavailable: %s", exc)
        return JsonResponse({"error": "Flashcard explanation service is unavailable"}, status=503)
    except Exception:
        logger.exception("Unexpected error in explain_flashcard")
        return JsonResponse({"error": "Failed to explain flashcard"}, status=500)


@csrf_exempt
@require_POST
def update_flashcard(request):
    """Update a flashcard's question and answer."""
    user, auth_error = _get_authenticated_user(request)
    if auth_error:
        return auth_error

    try:
        data, json_error = _parse_json_body(request)
        if json_error:
            return json_error

        serializer = UpdateFlashcardRequestSerializer(data=data)
        if not serializer.is_valid():
            return _serializer_error_response(serializer)

        payload = serializer.validated_data

        # select_for_update() only works inside a transaction.
        with transaction.atomic():
            card = Flashcard.objects.select_for_update().get(
                id=payload["card_id"],
                deck__user=user,
            )

            card.question = payload["question"]
            card.answer = payload["answer"]
            card.save(update_fields=["question", "answer"])

        return JsonResponse({
            "status": "updated",
            "card": {
                "id": card.id,
                "question": card.question,
                "answer": card.answer,
            }
        })
    except Flashcard.DoesNotExist:
        return JsonResponse({"error": "Flashcard not found"}, status=404)
    except Exception:
        logger.exception("Failed to update flashcard for user_id=%s", user.id)
        return JsonResponse({"error": "Failed to update flashcard"}, status=500)


@csrf_exempt
@require_http_methods(["DELETE", "POST"])
def delete_flashcard(request, card_id):
    """Delete a specific flashcard."""
    user, auth_error = _get_authenticated_user(request)
    if auth_error:
        return auth_error

    try:
        card = Flashcard.objects.get(
            id=card_id,
            deck__user=user,
        )

        deck_id = card.deck_id
        card.delete()

        return JsonResponse({
            "status": "deleted",
            "deck_id": deck_id,
        })
    except Flashcard.DoesNotExist:
        return JsonResponse({"error": "Flashcard not found"}, status=404)
    except Exception:
        logger.exception("Failed to delete flashcard card_id=%s for user_id=%s", card_id, user.id)
        return JsonResponse({"error": "Failed to delete flashcard"}, status=500)

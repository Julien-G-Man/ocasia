from django.db import models as dm
from django.db.models import Value
from django.db.models.functions import Coalesce


def _tokens_from_chars(char_count: int) -> int:
    """
    Approximate token count from character count.
    Rule of thumb: ~4 characters/token for English mixed text.
    """
    if not char_count:
        return 0
    return int(round(char_count / 4))


# Conservative blended rate across DeepSeek / Claude / GPT-4 (~$2 per 1M tokens).
# Update this constant when provider mix changes significantly.
_BLENDED_COST_PER_1K_TOKENS = 0.002


def _cost_from_tokens(tokens: int) -> float:
    """Estimated USD cost from token count at blended provider rate."""
    if not tokens:
        return 0.0
    return round((tokens / 1000) * _BLENDED_COST_PER_1K_TOKENS, 4)


def _safe_char_sum(qs, expression):
    result = qs.aggregate(total=Coalesce(dm.Sum(expression), Value(0)))
    return int(result.get("total") or 0)



def _admin_activity_actor(user_obj):
    if not user_obj:
        return "Unknown user"
    return getattr(user_obj, "username", None) or getattr(user_obj, "email", "User")

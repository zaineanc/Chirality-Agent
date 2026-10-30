import requests
from ..core.config import OPENROUTER_KEY, OPENROUTER_BASE_URL


def free_requests_left():
    """{"used", "limit", "remaining"} for today's free-model requests, or None if it can't be checked.
    Reading the key's info is not a model request, so it costs nothing against the limit."""
    if not OPENROUTER_KEY:
        return None
    try:
        response = requests.get(f"{OPENROUTER_BASE_URL}/key", headers={"Authorization": f"Bearer {OPENROUTER_KEY}"},
                                timeout=15)
        return response.json()["data"]["free_model_daily_requests"]
    except Exception:
        return None

import logging

import requests

from ..config import settings

logger = logging.getLogger(__name__)
URL = "https://api.hh.ru/vacancies"


def fetch_jobs(limit: int = 50) -> list[dict]:
    response = requests.get(
        URL,
        params={"text": "IT", "per_page": min(max(limit, 1), 50), "page": 0},
        headers={"HH-User-Agent": settings.hh_user_agent},
        timeout=(5, 20),
    )
    response.raise_for_status()
    payload = response.json()
    items = payload.get("items", []) if isinstance(payload, dict) else []
    if not isinstance(items, list):
        logger.warning("hh.ru returned an unexpected response shape")
        return []
    return items

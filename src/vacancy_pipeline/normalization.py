from datetime import datetime, timezone
from hashlib import sha256
import re
from typing import Any
from urllib.parse import urlparse


def _clean(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return " ".join(str(value).strip().split()) or default


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    raw = str(value).strip().replace(",", "")
    raw = re.sub(r"(?<=\d)\s+(?=\d)", "", raw)
    match = re.search(r"-?\d+(?:\.\d+)?", raw)
    if not match:
        return None
    try:
        parsed = float(match.group(0))
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _date(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _valid_url(value: Any) -> str | None:
    url = _clean(value)
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return url


def make_fingerprint(title: str, company: str, location: str, url: str) -> str:
    payload = "|".join(_clean(part).casefold() for part in (title, company, location, url))
    return sha256(payload.encode("utf-8")).hexdigest()


def validate_normalized(record: dict[str, Any]) -> list[str]:
    """Return contract violations suitable for a data-quality report."""
    issues: list[str] = []
    for field in ("source", "external_id", "title", "company", "url", "fingerprint"):
        if not _clean(record.get(field)):
            issues.append(f"{field}: обязательное значение отсутствует")
    if not isinstance(record.get("tags"), list) or any(not isinstance(tag, str) or not tag.strip() for tag in record.get("tags", [])):
        issues.append("tags: ожидался список непустых строк")
    for field in ("salary_from", "salary_to"):
        value = record.get(field)
        if value is not None and (not isinstance(value, (int, float)) or value < 0):
            issues.append(f"{field}: ожидается неотрицательное число")
    low, high = record.get("salary_from"), record.get("salary_to")
    if low is not None and high is not None and low > high:
        issues.append("salary_from: не может превышать salary_to")
    if record.get("url") and not _valid_url(record["url"]):
        issues.append("url: ожидается HTTP(S)-ссылка")
    return issues


def normalize_job(source: str, item: dict[str, Any]) -> dict[str, Any] | None:
    """Convert an upstream record to the internal vacancy contract."""
    if source == "hh.ru":
        salary = item.get("salary") or {}
        employer = item.get("employer") or {}
        area = item.get("area") or {}
        salary = salary if isinstance(salary, dict) else {}
        employer = employer if isinstance(employer, dict) else {}
        area = area if isinstance(area, dict) else {}
        title = _clean(item.get("name"))
        company = _clean(employer.get("name"), "Не указана")
        location = _clean(area.get("name"), "Не указано")
        raw_skills = item.get("key_skills", [])
        tags = [_clean(tag.get("name")) for tag in raw_skills if isinstance(tag, dict) and tag.get("name")] if isinstance(raw_skills, list) else []
        snippet = item.get("snippet") or {}
        snippet = snippet if isinstance(snippet, dict) else {}
        description_parts = [
            _clean(snippet.get("requirement")),
            _clean(snippet.get("responsibility")),
        ]
        url = _valid_url(item.get("alternate_url"))
        salary_from = _number(salary.get("from"))
        salary_to = _number(salary.get("to"))
        currency = _clean(salary.get("currency"), "") or None
        if currency == "RUR":
            currency = "RUB"
        published = _date(item.get("published_at"))
        schedule = item.get("schedule") or {}
        schedule = schedule if isinstance(schedule, dict) else {}
        remote = "удал" in _clean(schedule.get("name")).casefold()
        external_id = _clean(item.get("id"))
    elif source == "remoteok":
        title = _clean(item.get("position"))
        company = _clean(item.get("company"), "Не указана")
        location = _clean(item.get("location"), "Удалённо")
        raw_tags = item.get("tags") or []
        tags = [_clean(tag) for tag in raw_tags if _clean(tag)] if isinstance(raw_tags, list) else []
        description_parts = [_clean(item.get("description"))]
        url = _valid_url(item.get("url"))
        salary_from = _number(item.get("salary_min"))
        salary_to = _number(item.get("salary_max"))
        currency = _clean(item.get("salary_currency"), "USD") or "USD"
        published = _date(item.get("date"))
        remote = True
        external_id = _clean(item.get("id"))
    else:
        return None

    if not title or not company or not url or not external_id:
        return None
    if salary_from is not None and salary_to is not None and salary_from > salary_to:
        salary_from, salary_to = salary_to, salary_from
    description = "\n".join(part for part in description_parts if part)
    fingerprint = make_fingerprint(title, company, location, url)
    return {
        "source": source,
        "external_id": external_id,
        "title": title[:300],
        "company": company[:300],
        "location": location[:300],
        "tags": sorted({tag[:80] for tag in tags if tag})[:50],
        "salary_from": salary_from,
        "salary_to": salary_to,
        "currency": currency[:12] if currency else None,
        "published_at": published,
        "url": url[:1000],
        "remote": remote,
        "description": description[:20000],
        "fingerprint": fingerprint,
        "raw_json": item,
    }

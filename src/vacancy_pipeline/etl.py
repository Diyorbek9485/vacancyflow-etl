from datetime import datetime, timezone
import logging
from collections import Counter
from typing import Callable

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .connectors import hh, remoteok
from .models import ETLRun, Vacancy
from .normalization import normalize_job, validate_normalized

logger = logging.getLogger(__name__)
CONNECTORS: dict[str, Callable[[int], list[dict]]] = {
    "hh.ru": hh.fetch_jobs,
    "remoteok": remoteok.fetch_jobs,
}


def _upsert(db: Session, vacancy_data: dict) -> str:
    existing = db.scalar(
        select(Vacancy).where(
            or_(
                (Vacancy.source == vacancy_data["source"]) & (Vacancy.external_id == vacancy_data["external_id"]),
                Vacancy.fingerprint == vacancy_data["fingerprint"],
            )
        )
    )
    if existing is None:
        db.add(Vacancy(**vacancy_data))
        return "inserted"
    for key, value in vacancy_data.items():
        if key not in {"first_seen_at"}:
            setattr(existing, key, value)
    return "updated"


def run_etl(session_factory, limit: int = 50) -> dict:
    started = datetime.now(timezone.utc)
    inserted = updated = skipped = errors = 0
    notes: list[str] = []
    quality_issues: Counter[str] = Counter()
    db: Session = session_factory()
    run = ETLRun(status="running", started_at=started)
    db.add(run)
    db.commit()
    run_id = run.id

    for source, fetch in CONNECTORS.items():
        try:
            records = fetch(limit)
            for record in records:
                normalized = normalize_job(source, record)
                if normalized is None:
                    skipped += 1
                    continue
                violations = validate_normalized(normalized)
                if violations:
                    skipped += 1
                    quality_issues.update(issue.split(":", 1)[0] for issue in violations)
                    continue
                outcome = _upsert(db, normalized)
                inserted += outcome == "inserted"
                updated += outcome == "updated"
            db.commit()
            notes.append(f"{source}: получено {len(records)}")
        except Exception as exc:  # each source fails independently
            db.rollback()
            errors += 1
            note = f"{source}: {type(exc).__name__}: {exc}"
            notes.append(note[:500])
            logger.exception("ETL source failed: %s", source)

    run = db.get(ETLRun, run_id)
    run.finished_at = datetime.now(timezone.utc)
    run.inserted = inserted
    run.updated = updated
    run.skipped = skipped
    run.errors = errors
    run.status = "failed" if errors == len(CONNECTORS) else ("partial" if errors else "success")
    if quality_issues:
        summary = ", ".join(f"{field}={count}" for field, count in sorted(quality_issues.items()))
        notes.append(f"нарушения качества: {summary}")
    run.message = "; ".join(notes)
    db.commit()
    result = {
        "id": run.id,
        "status": run.status,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "errors": errors,
        "message": run.message,
    }
    db.close()
    return result


DEMO_JOBS = [
    ("Python Data Engineer", "Север Данные", "Москва", ["Python", "PostgreSQL", "ETL"], 220000, 320000, "RUB", True),
    ("Аналитик данных", "Лаборатория рынка", "Санкт-Петербург", ["SQL", "Power BI", "Python"], 140000, 200000, "RUB", False),
    ("Backend-разработчик Python", "ТехПоток", "Удалённо", ["Python", "FastAPI", "PostgreSQL"], 2000, 3500, "USD", True),
    ("Инженер данных", "Облако", "Казань", ["Airflow", "SQL", "Spark"], 180000, 270000, "RUB", True),
    ("Data Analyst", "Market Lab", "Удалённо", ["SQL", "Python", "Excel"], 1600, 2400, "USD", True),
    ("Разработчик Java", "Финтех Сервис", "Москва", ["Java", "Spring", "PostgreSQL"], 190000, 290000, "RUB", False),
    ("BI-разработчик", "Ритейл Аналитика", "Екатеринбург", ["Power BI", "SQL", "DAX"], 150000, 220000, "RUB", True),
    ("Data Engineer", "Northstar", "Удалённо", ["Python", "dbt", "BigQuery"], 2500, 4000, "USD", True),
    ("QA-инженер данных", "Точный Контроль", "Новосибирск", ["Python", "pytest", "SQL"], 130000, 190000, "RUB", False),
    ("Системный аналитик", "Цифровые решения", "Москва", ["SQL", "REST API", "BPMN"], 170000, 250000, "RUB", True),
]


def load_demo_data(session_factory) -> dict:
    db: Session = session_factory()
    inserted = 0
    for number, (title, company, location, tags, salary_from, salary_to, currency, remote) in enumerate(DEMO_JOBS, 1):
        raw = {"demo": True, "number": number}
        data = {
            "source": "demo",
            "external_id": f"demo-{number}",
            "title": title,
            "company": company,
            "location": location,
            "tags": tags,
            "salary_from": salary_from,
            "salary_to": salary_to,
            "currency": currency,
            "published_at": datetime.now(timezone.utc),
            "url": f"https://example.com/vacancies/demo-{number}",
            "remote": remote,
            "description": "Демонстрационная вакансия для проверки фильтров и аналитики.",
            "fingerprint": f"demo-fingerprint-{number}",
            "raw_json": raw,
        }
        if db.scalar(select(Vacancy.id).where(Vacancy.source == "demo", Vacancy.external_id == data["external_id"])):
            continue
        db.add(Vacancy(**data))
        inserted += 1
    run = ETLRun(
        status="success", finished_at=datetime.now(timezone.utc), inserted=inserted,
        message="Загружен автономный демонстрационный набор данных",
    )
    db.add(run)
    db.commit()
    run_id = run.id
    db.close()
    return {"id": run_id, "status": "success", "inserted": inserted, "updated": 0, "skipped": 0, "errors": 0, "message": run.message}

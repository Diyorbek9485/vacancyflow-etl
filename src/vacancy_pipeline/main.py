import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
import csv
import io
import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import String, func, select
from sqlalchemy.orm import Session

from .config import PROJECT_ROOT, settings
from .database import initialize, make_engine, make_session_factory
from .etl import load_demo_data, run_etl
from .models import ETLRun, Vacancy

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)
STATIC_DIR = PROJECT_ROOT / "static"


async def _daily_scheduler(session_factory) -> None:
    while True:
        now = datetime.now().astimezone()
        run_at = now.replace(
            hour=settings.etl_schedule_hour,
            minute=settings.etl_schedule_minute,
            second=0,
            microsecond=0,
        )
        if run_at <= now:
            from datetime import timedelta
            run_at += timedelta(days=1)
        await asyncio.sleep((run_at - now).total_seconds())
        try:
            await asyncio.to_thread(run_etl, session_factory)
        except Exception:
            logger.exception("Scheduled ETL run failed")


def create_app(database_url: str | None = None) -> FastAPI:
    database_engine = make_engine(database_url or settings.database_url)
    initialize(database_engine)
    session_factory = make_session_factory(database_engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        scheduler_task = None
        if settings.etl_schedule_enabled:
            scheduler_task = asyncio.create_task(_daily_scheduler(session_factory))
        yield
        if scheduler_task:
            scheduler_task.cancel()
            with suppress(asyncio.CancelledError):
                await scheduler_task
        database_engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Сбор, нормализация, дедупликация и аналитика вакансий из публичных API.",
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.state.session_factory = session_factory

    def get_db():
        db: Session = session_factory()
        try:
            yield db
        finally:
            db.close()

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    def health(db: Annotated[Session, Depends(get_db)]):
        db.execute(select(1))
        return {"status": "ok", "version": settings.app_version, "database": "connected"}

    @app.get("/api/jobs")
    def list_jobs(
        db: Annotated[Session, Depends(get_db)],
        q: str | None = None,
        location: str | None = None,
        skill: str | None = None,
        source: str | None = None,
        currency: str | None = None,
        salary_from: float | None = Query(default=None, ge=0),
        remote: bool | None = None,
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ):
        query = select(Vacancy)
        if q:
            needle = f"%{q.strip()}%"
            query = query.where(
                Vacancy.title.ilike(needle)
                | Vacancy.company.ilike(needle)
                | Vacancy.description.ilike(needle)
            )
        if location:
            query = query.where(Vacancy.location.ilike(f"%{location.strip()}%"))
        if skill:
            query = query.where(func.lower(Vacancy.tags.cast(String)).like(f"%{skill.strip().lower()}%"))
        if source:
            query = query.where(Vacancy.source == source)
        if currency:
            query = query.where(Vacancy.currency == currency.upper())
        if salary_from is not None:
            query = query.where(Vacancy.salary_from >= salary_from)
        if remote is not None:
            query = query.where(Vacancy.remote == remote)
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.order_by(Vacancy.published_at.desc().nullslast(), Vacancy.id.desc()).offset(offset).limit(limit)).all()
        return {"total": total, "items": [serialize_vacancy(item) for item in rows]}

    @app.get("/api/analytics")
    def analytics(db: Annotated[Session, Depends(get_db)]):
        rows = db.scalars(select(Vacancy)).all()
        skill_counts: dict[str, int] = {}
        location_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}
        rub_salary: list[float] = []
        today = datetime.now(timezone.utc).date()
        trend = {today - timedelta(days=day): 0 for day in range(6, -1, -1)}
        for item in rows:
            source_counts[item.source] = source_counts.get(item.source, 0) + 1
            location_counts[item.location] = location_counts.get(item.location, 0) + 1
            for tag in item.tags or []:
                skill_counts[tag] = skill_counts.get(tag, 0) + 1
            if item.currency == "RUB" and item.salary_from and item.salary_to:
                rub_salary.append((item.salary_from + item.salary_to) / 2)
            if item.published_at:
                published_day = item.published_at.date()
                if published_day in trend:
                    trend[published_day] += 1
        return {
            "vacancies": len(rows),
            "remote": sum(1 for item in rows if item.remote),
            "rub_salary_average": round(sum(rub_salary) / len(rub_salary), 2) if rub_salary else None,
            "salary_sample_size": len(rub_salary),
            "last_7_days": [{"day": day.isoformat(), "count": count} for day, count in trend.items()],
            "top_skills": sorted(skill_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:10],
            "top_locations": sorted(location_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:8],
            "by_source": source_counts,
        }

    @app.get("/api/etl/runs")
    def list_runs(db: Annotated[Session, Depends(get_db)], limit: int = Query(default=10, ge=1, le=50)):
        runs = db.scalars(select(ETLRun).order_by(ETLRun.id.desc()).limit(limit)).all()
        return [serialize_run(run) for run in runs]

    @app.post("/api/etl/run")
    def start_etl():
        return run_etl(session_factory)

    @app.post("/api/demo/load")
    def demo_data():
        return load_demo_data(session_factory)

    @app.get("/api/export.csv")
    def export_csv(db: Annotated[Session, Depends(get_db)]):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["id", "source", "title", "company", "location", "skills", "salary_from", "salary_to", "currency", "published_at", "url", "remote"])

        def safe_cell(value):
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
                return "'" + value
            return value

        for item in db.scalars(select(Vacancy).order_by(Vacancy.id)).all():
            writer.writerow([item.id, safe_cell(item.source), safe_cell(item.title), safe_cell(item.company), safe_cell(item.location), safe_cell(", ".join(item.tags or [])), item.salary_from, item.salary_to, safe_cell(item.currency), item.published_at.isoformat() if item.published_at else "", safe_cell(item.url), item.remote])
        return StreamingResponse(
            iter(["\ufeff" + buffer.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=vacancies.csv"},
        )

    return app


def serialize_vacancy(item: Vacancy) -> dict:
    return {
        "id": item.id,
        "source": item.source,
        "external_id": item.external_id,
        "title": item.title,
        "company": item.company,
        "location": item.location,
        "tags": item.tags or [],
        "salary_from": item.salary_from,
        "salary_to": item.salary_to,
        "currency": item.currency,
        "published_at": item.published_at.isoformat() if item.published_at else None,
        "url": item.url,
        "remote": item.remote,
        "description": item.description,
    }


def serialize_run(run: ETLRun) -> dict:
    return {
        "id": run.id,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "status": run.status,
        "inserted": run.inserted,
        "updated": run.updated,
        "skipped": run.skipped,
        "errors": run.errors,
        "message": run.message,
    }


app = create_app()

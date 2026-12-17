from vacancy_pipeline import etl
from vacancy_pipeline.database import make_engine, make_session_factory, initialize
from vacancy_pipeline.models import ETLRun, Vacancy
from sqlalchemy import select


def test_etl_records_partial_source_failure(monkeypatch):
    engine = make_engine("sqlite://")
    initialize(engine)
    session_factory = make_session_factory(engine)
    monkeypatch.setattr(etl, "CONNECTORS", {
        "hh.ru": lambda limit: [{
            "id": "x1", "name": "Data Engineer", "employer": {"name": "A"}, "area": {"name": "Moscow"},
            "alternate_url": "https://hh.ru/vacancy/x1", "salary": None, "key_skills": [],
        }],
        "remoteok": lambda limit: (_ for _ in ()).throw(TimeoutError("source unavailable")),
    })
    result = etl.run_etl(session_factory, limit=1)
    with session_factory() as db:
        rows = db.scalars(select(Vacancy)).all()
        runs = db.scalars(select(ETLRun)).all()
    assert result["status"] == "partial"
    assert result["inserted"] == 1
    assert result["errors"] == 1
    assert len(rows) == 1
    assert runs[0].status == "partial"
    engine.dispose()


def test_etl_updates_existing_source_id_without_creating_duplicate(monkeypatch):
    engine = make_engine("sqlite://")
    initialize(engine)
    session_factory = make_session_factory(engine)
    calls = 0

    def fetch(limit):
        nonlocal calls
        calls += 1
        return [{
            "id": "stable-1", "name": "Data Engineer" if calls == 1 else "Senior Data Engineer",
            "employer": {"name": "Example"}, "area": {"name": "Moscow"},
            "alternate_url": "https://hh.ru/vacancy/stable-1", "salary": None, "key_skills": [],
        }]

    monkeypatch.setattr(etl, "CONNECTORS", {"hh.ru": fetch})
    first = etl.run_etl(session_factory, limit=1)
    second = etl.run_etl(session_factory, limit=1)
    with session_factory() as db:
        rows = db.scalars(select(Vacancy)).all()
    assert first["inserted"] == 1
    assert second["inserted"] == 0
    assert second["updated"] == 1
    assert len(rows) == 1
    assert rows[0].title == "Senior Data Engineer"
    engine.dispose()

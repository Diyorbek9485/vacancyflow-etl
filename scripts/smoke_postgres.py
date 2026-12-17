"""Run an end-to-end app smoke check against the DATABASE_URL environment."""

import os

from fastapi.testclient import TestClient

from vacancy_pipeline.main import create_app


database_url = os.getenv("DATABASE_URL", "")
if not database_url.startswith("postgresql+"):
    raise SystemExit("Укажите PostgreSQL URL в DATABASE_URL перед запуском")

with TestClient(create_app(database_url)) as client:
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["database"] == "connected", health.text
    loaded = client.post("/api/demo/load")
    assert loaded.status_code == 200, loaded.text
    jobs = client.get("/api/jobs", params={"limit": 100})
    assert jobs.status_code == 200 and jobs.json()["total"] >= 10, jobs.text
    analytics = client.get("/api/analytics")
    assert analytics.status_code == 200 and analytics.json()["vacancies"] >= 10, analytics.text
    runs = client.get("/api/etl/runs")
    assert runs.status_code == 200 and runs.json(), runs.text

print("PostgreSQL smoke test passed: healthcheck, schema creation, demo load, API, analytics, ETL history.")

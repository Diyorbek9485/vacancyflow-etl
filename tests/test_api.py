import pytest
from fastapi.testclient import TestClient

from vacancy_pipeline.main import create_app


@pytest.fixture()
def client():
    app = create_app("sqlite://")
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint_reports_database(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_demo_load_is_idempotent(client):
    first = client.post("/api/demo/load").json()
    second = client.post("/api/demo/load").json()
    assert first["inserted"] == 10
    assert second["inserted"] == 0
    assert client.get("/api/jobs").json()["total"] == 10


def test_search_filters_by_keyword(client):
    client.post("/api/demo/load")
    response = client.get("/api/jobs", params={"q": "Java"})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["title"] == "Разработчик Java"


def test_search_filters_by_location(client):
    client.post("/api/demo/load")
    response = client.get("/api/jobs", params={"location": "Казань"})
    assert response.json()["total"] == 1


def test_search_filters_by_skill(client):
    client.post("/api/demo/load")
    response = client.get("/api/jobs", params={"skill": "airflow"})
    assert response.json()["total"] == 1
    assert "Airflow" in response.json()["items"][0]["tags"]


def test_search_filters_by_remote_flag(client):
    client.post("/api/demo/load")
    remote = client.get("/api/jobs", params={"remote": "true"}).json()
    assert remote["total"] == 7
    assert all(item["remote"] for item in remote["items"])


def test_analytics_returns_counts_and_top_skills(client):
    client.post("/api/demo/load")
    analytics = client.get("/api/analytics").json()
    assert analytics["vacancies"] == 10
    assert analytics["remote"] == 7
    assert analytics["top_skills"][0][0] == "Python"
    assert analytics["rub_salary_average"] is not None
    assert len(analytics["last_7_days"]) == 7
    assert sum(day["count"] for day in analytics["last_7_days"]) == 10


def test_csv_export_has_expected_header(client):
    client.post("/api/demo/load")
    response = client.get("/api/export.csv")
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "title" in response.text


def test_static_page_is_available(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Свежие вакансии" in response.text


def test_pagination_limits_results(client):
    client.post("/api/demo/load")
    response = client.get("/api/jobs", params={"limit": 3, "offset": 3}).json()
    assert response["total"] == 10
    assert len(response["items"]) == 3

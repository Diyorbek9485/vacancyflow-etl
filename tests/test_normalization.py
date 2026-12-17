import json
from pathlib import Path

from vacancy_pipeline.normalization import make_fingerprint, normalize_job, validate_normalized


def test_hh_record_is_mapped_to_internal_schema():
    result = normalize_job("hh.ru", {
        "id": "42", "name": "Инженер данных", "employer": {"name": "Команда"},
        "area": {"name": "Москва"}, "alternate_url": "https://hh.ru/vacancy/42",
        "salary": {"from": 100000, "to": 160000, "currency": "RUR"},
        "published_at": "2026-10-01T10:00:00+0300", "key_skills": [{"name": "SQL"}],
    })
    assert result is not None
    assert result["title"] == "Инженер данных"
    assert result["company"] == "Команда"
    assert result["location"] == "Москва"
    assert result["salary_from"] == 100000
    assert result["currency"] == "RUB"
    assert result["tags"] == ["SQL"]


def test_remoteok_salary_and_tags_are_normalized():
    result = normalize_job("remoteok", {
        "id": "abc", "position": "Python Engineer", "company": "Example",
        "location": "Worldwide", "url": "https://remoteok.com/remote-jobs/abc",
        "salary_min": "120000", "salary_max": "180000", "tags": ["python", "etl"],
    })
    assert result is not None
    assert result["salary_from"] == 120000
    assert result["salary_to"] == 180000
    assert result["currency"] == "USD"
    assert result["remote"] is True
    assert result["tags"] == ["etl", "python"]


def test_reversed_salary_bounds_are_corrected():
    result = normalize_job("remoteok", {
        "id": "rev", "position": "Data Analyst", "company": "Example",
        "url": "https://remoteok.com/jobs/rev", "salary_min": 200000, "salary_max": 100000,
    })
    assert result is not None
    assert (result["salary_from"], result["salary_to"]) == (100000, 200000)


def test_missing_title_is_rejected():
    assert normalize_job("remoteok", {"id": "1", "company": "X", "url": "https://example.com/1"}) is None


def test_missing_external_id_is_rejected():
    assert normalize_job("remoteok", {"position": "Engineer", "company": "X", "url": "https://example.com/1"}) is None


def test_invalid_url_is_rejected():
    assert normalize_job("remoteok", {"id": "1", "position": "Engineer", "company": "X", "url": "javascript:alert(1)"}) is None


def test_malformed_salary_is_treated_as_missing():
    result = normalize_job("remoteok", {
        "id": "bad-salary", "position": "Engineer", "company": "X",
        "url": "https://example.com/1", "salary_min": "договорная",
    })
    assert result is not None
    assert result["salary_from"] is None


def test_negative_salary_is_not_made_positive():
    result = normalize_job("remoteok", {
        "id": "negative", "position": "Engineer", "company": "X",
        "url": "https://example.com/negative", "salary_min": "-100000",
    })
    assert result is not None
    assert result["salary_from"] is None


def test_fingerprint_ignores_case_and_extra_whitespace():
    first = make_fingerprint("Python Engineer", "Example Ltd", "Moscow", "https://example.com/job")
    second = make_fingerprint(" python   engineer ", "EXAMPLE LTD", "moscow", " https://example.com/job ")
    assert first == second


def test_unknown_source_is_rejected():
    assert normalize_job("unknown", {"id": "1"}) is None


def test_valid_quality_fixture_passes_contract():
    path = Path(__file__).parent / "fixtures" / "valid_normalized.json"
    record = json.loads(path.read_text(encoding="utf-8"))[0]
    assert validate_normalized(record) == []


def test_invalid_quality_fixture_reports_contract_violations():
    path = Path(__file__).parent / "fixtures" / "invalid_normalized.json"
    record = json.loads(path.read_text(encoding="utf-8"))[0]
    issues = validate_normalized(record)
    assert any("title" in issue for issue in issues)
    assert any("url" in issue for issue in issues)
    assert any("tags" in issue for issue in issues)
    assert any("salary_from" in issue for issue in issues)

import requests

URL = "https://remoteok.com/api"


def fetch_jobs(limit: int = 50) -> list[dict]:
    response = requests.get(
        URL,
        headers={"User-Agent": "VacancyETL/0.5 educational data project"},
        timeout=(5, 20),
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        return []
    jobs = [item for item in payload if isinstance(item, dict) and item.get("id")]
    return jobs[: min(max(limit, 1), 100)]

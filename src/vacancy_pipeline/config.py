from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

_PACKAGE_PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = _PACKAGE_PROJECT_ROOT if (_PACKAGE_PROJECT_ROOT / "pyproject.toml").is_file() else Path.cwd()


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Вакансии ETL")
    app_version: str = os.getenv("APP_VERSION", "0.5.0")
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{(PROJECT_ROOT / 'vacancies.db').as_posix()}")
    hh_user_agent: str = os.getenv(
        "HH_USER_AGENT", "VacancyETL/0.5 (educational project; contact: team@example.com)"
    )
    etl_schedule_enabled: bool = os.getenv("ETL_SCHEDULE_ENABLED", "false").lower() in {
        "1", "true", "yes", "on"
    }
    etl_schedule_hour: int = int(os.getenv("ETL_SCHEDULE_HOUR", "3"))
    etl_schedule_minute: int = int(os.getenv("ETL_SCHEDULE_MINUTE", "0"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()

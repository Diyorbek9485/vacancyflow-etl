import json
from pathlib import Path

from vacancy_pipeline.normalization import validate_normalized

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"

valid = json.loads((FIXTURES / "valid_normalized.json").read_text(encoding="utf-8"))
invalid = json.loads((FIXTURES / "invalid_normalized.json").read_text(encoding="utf-8"))

if not valid or not invalid:
    raise SystemExit("Оба набора должны содержать минимум одну запись")

valid_errors = [issue for record in valid for issue in validate_normalized(record)]
invalid_errors = [issue for record in invalid for issue in validate_normalized(record)]
if valid_errors:
    raise SystemExit(f"Корректный набор не прошёл проверку: {valid_errors}")
if not invalid_errors:
    raise SystemExit("Некорректный набор ошибочно прошёл проверку")

print(f"Проверено: {len(valid)} корректных и {len(invalid)} некорректных записей; выявлено {len(invalid_errors)} нарушений.")

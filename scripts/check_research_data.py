"""Проверка целостности и воспроизводимости основного исследования."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.research_report import create_report


def main() -> int:
    root = Path(__file__).resolve().parents[1]

    print("[1/3] Проверяем основные исследовательские данные...")

    with tempfile.TemporaryDirectory(prefix="llm-research-quality-") as temp:
        report = create_report(
            root / "data/cases.jsonl",
            root / "data/responses.jsonl",
            root / "data/traces.jsonl",
            Path(temp) / "report",
        )

    print("[2/3] Проверяем контрольные результаты...")

    expected = {
        "baseline": 31,
        "cot": 244,
        "cot_self_check": 220,
    }
    conditions = report["summary"]["conditions"]

    if report["case_count"] != 334:
        raise SystemExit(
            f"[FAIL] Ожидалось 334 задания, получено {report['case_count']}"
        )

    if report["summary"]["total_observations"] != 1002:
        raise SystemExit("[FAIL] Ожидалось ровно 1002 наблюдения")

    if set(conditions) != set(expected):
        raise SystemExit(f"[FAIL] Набор условий изменился: {sorted(conditions)}")

    for condition, expected_correct in expected.items():
        actual = conditions[condition]
        if actual["total"] != 334:
            raise SystemExit(
                f"[FAIL] {condition}: ожидалось 334 ответа, получено {actual['total']}"
            )
        if actual["correct"] != expected_correct:
            raise SystemExit(
                f"[FAIL] {condition}: ожидалось {expected_correct} правильных, "
                f"получено {actual['correct']}"
            )
        print(
            f"[OK] {condition}: {actual['correct']}/{actual['total']} "
            f"({actual['accuracy']:.3f}%)"
        )

    print("[3/3] Проверяем завершённость генераций...")

    truncated = sum(item["truncated"] for item in conditions.values())
    completed = sum(item["completed"] for item in conditions.values())

    if truncated != 16 or completed != 986:
        raise SystemExit(
            f"[FAIL] Ожидалось 16 оборванных и 986 завершённых, "
            f"получено {truncated} и {completed}"
        )

    print(f"[OK] Завершено: {completed}; оборвано: {truncated}")
    print("[PASS] Исследовательские данные целостны, результаты воспроизводятся.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

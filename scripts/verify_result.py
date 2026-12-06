"""Проверка исследовательского отчёта, полученного из другого CI job."""

import json
import sys
from pathlib import Path

EXPECTED_FILES = {
    "report.json",
    "report.md",
    "scored.jsonl",
    "index.html",
}

EXPECTED_CORRECT = {
    "baseline": 31,
    "cot": 244,
    "cot_self_check": 220,
}


def verify(directory: Path) -> None:
    print("[1/4] Проверяем манифест...")

    manifest_file = directory / "manifest.json"
    if not manifest_file.is_file():
        raise ValueError("Отсутствует manifest.json")

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

    if manifest.get("schema_version") != 1:
        raise ValueError("Неизвестная версия схемы манифеста")

    if manifest.get("project") != (
        "Small LLM Research Lab — Reproducible Evaluation Report"
    ):
        raise ValueError("Манифест относится к другому проекту")

    files = manifest.get("files")
    if not isinstance(files, list) or set(files) != EXPECTED_FILES:
        raise ValueError("Список файлов в манифесте не соответствует проекту")

    if len(files) != len(set(files)):
        raise ValueError("В манифесте есть повторяющиеся файлы")

    for name in files:
        if not isinstance(name, str) or Path(name).name != name:
            raise ValueError(f"Небезопасное имя файла: {name!r}")
        if not (directory / name).is_file():
            raise ValueError(f"Отсутствует файл артефакта: {name}")

    print("[OK] Манифест и четыре основных файла найдены")

    print("[2/4] Проверяем исследовательские метрики...")

    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))

    if report.get("schema_version") != 1:
        raise ValueError("Неизвестная версия схемы отчёта")

    summary = report.get("summary", {})
    conditions = summary.get("conditions", {})

    if manifest.get("case_count") != 334 or report.get("case_count") != 334:
        raise ValueError("Количество заданий не равно 334")

    if manifest.get("record_count") != 1002:
        raise ValueError("В манифесте указано неверное число наблюдений")

    if summary.get("total_observations") != 1002:
        raise ValueError("В отчёте указано неверное число наблюдений")

    if set(conditions) != set(EXPECTED_CORRECT):
        raise ValueError("Набор экспериментальных условий изменился")

    for name, expected_correct in EXPECTED_CORRECT.items():
        metrics = conditions[name]

        if metrics.get("total") != 334:
            raise ValueError(f"{name}: ожидалось 334 наблюдения")

        if metrics.get("correct") != expected_correct:
            raise ValueError(f"{name}: ожидалось {expected_correct} правильных ответов")

        print(
            f"[OK] {name}: {metrics['correct']}/{metrics['total']}, "
            f"точность {metrics['accuracy']:.3f}%"
        )

    truncated = sum(item["truncated"] for item in conditions.values())
    completed = sum(item["completed"] for item in conditions.values())

    if truncated != 16 or completed != 986:
        raise ValueError(
            f"Неверная завершённость: завершено {completed}, оборвано {truncated}"
        )

    print("[OK] Завершено 986 генераций, оборвано 16")

    print("[3/4] Проверяем scored.jsonl...")

    scored_file = directory / "scored.jsonl"
    count = 0

    with scored_file.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Некорректный JSON в scored.jsonl, строка {line_number}"
                ) from error

            if not isinstance(record, dict):
                raise ValueError(f"Строка {line_number} не содержит JSON-объект")

            count += 1

    if count != 1002:
        raise ValueError(f"Ожидалось 1002 оценённых ответа, получено {count}")

    for name in ("report.md", "index.html"):
        if (directory / name).stat().st_size == 0:
            raise ValueError(f"Файл {name} пуст")

    print(f"[OK] Проверено JSONL-записей: {count}")

    print("[4/4] Итоговая проверка...")
    print("[PASS] Артефакт передан между jobs и успешно проверен.")
    print(f"Проект: {manifest['project']}")
    print(f"Файлы: {', '.join(files)}")


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("Укажите путь к каталогу с артефактом")
        verify(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"[FAIL] Ошибка проверки артефакта: {error}", file=sys.stderr)
        raise SystemExit(1) from error

"""Проверка данных и воспроизводимая оценка эксперимента Small LLM Research Lab."""

import argparse
import hashlib
import html
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from experiments.evaluate import score


def load_jsonl(path: Path) -> list[dict]:
    """Загрузить JSONL и сообщить номер некорректной строки."""
    records = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"{path}:{line_number}: некорректный JSON: {error}"
                ) from error
            if not isinstance(record, dict):
                raise ValueError(f"{path}:{line_number}: ожидался JSON-объект")
            records.append(record)
    return records


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_dataset(
    cases: list[dict],
    responses: list[dict],
    traces: list[dict],
) -> list[dict]:
    """Проверить структуру, связи и контрольные хеши исследовательских данных."""
    if not cases or not responses or not traces:
        raise ValueError("Один или несколько основных файлов данных пусты")

    case_ids = [item.get("case_id") for item in cases]
    observation_ids = [item.get("observation_id") for item in responses]
    trace_observation_ids = [item.get("observation_id") for item in traces]

    for label, values in (
        ("case_id", case_ids),
        ("observation_id ответов", observation_ids),
        ("observation_id трассировок", trace_observation_ids),
    ):
        if any(value is None for value in values):
            raise ValueError(f"Обнаружен отсутствующий {label}")
        if len(values) != len(set(values)):
            raise ValueError(f"Обнаружены повторяющиеся значения {label}")

    case_by_id = {item["case_id"]: item for item in cases}
    trace_by_observation = {item["observation_id"]: item for item in traces}

    if set(observation_ids) != set(trace_observation_ids):
        missing = set(observation_ids) - set(trace_observation_ids)
        extra = set(trace_observation_ids) - set(observation_ids)
        raise ValueError(
            "Наборы ответов и трассировок различаются: "
            f"без трассировки={len(missing)}, без ответа={len(extra)}"
        )

    scored_records = []
    seen_pairs = set()

    for response in responses:
        case_id = response.get("case_id")
        case = case_by_id.get(case_id)
        if case is None:
            raise ValueError(
                f"Ответ {response['observation_id']} ссылается "
                f"на неизвестное задание {case_id}"
            )

        for field in ("question", "expected", "category"):
            if response.get(field) != case.get(field):
                raise ValueError(
                    f"Несовпадение {field} у ответа {response['observation_id']}"
                )

        condition = response.get("condition")
        if not condition:
            raise ValueError(
                f"У ответа {response['observation_id']} отсутствует condition"
            )

        pair = (case_id, condition)
        if pair in seen_pairs:
            raise ValueError(f"Повтор задания {case_id} в условии {condition}")
        seen_pairs.add(pair)

        trace = trace_by_observation[response["observation_id"]]

        if response.get("trace_id") != trace.get("trace_id"):
            raise ValueError(f"Несовпадение trace_id у {response['observation_id']}")

        for field in ("model_id", "origin"):
            if response.get(field) != trace.get(field):
                raise ValueError(f"Несовпадение {field} у {response['observation_id']}")

        answer = response.get("answer")
        prompt = response.get("prompt")
        if not isinstance(answer, str) or not isinstance(prompt, str):
            raise ValueError(
                f"Ответ или prompt не являются строками: {response['observation_id']}"
            )

        if sha256_text(answer) != trace.get("answer_sha256"):
            raise ValueError(
                f"SHA-256 ответа не совпадает: {response['observation_id']}"
            )
        if sha256_text(prompt) != trace.get("prompt_sha256"):
            raise ValueError(
                f"SHA-256 prompt не совпадает: {response['observation_id']}"
            )

        evaluated = dict(response)
        evaluated["done_reason"] = trace.get("done_reason")
        result = score(evaluated)

        scored_records.append(
            {
                **response,
                "done_reason": trace.get("done_reason"),
                "score": result["score"],
                "format_compliant": result["format_compliant"],
                "extraction_method": result["extraction_method"],
                "reason": result["reason"],
            }
        )

    if len(seen_pairs) != len(cases) * len(
        {item.get("condition") for item in responses}
    ):
        raise ValueError(
            "Не для каждого задания имеется ровно по одному ответу в каждом условии"
        )

    return scored_records


def summarize(records: list[dict]) -> dict:
    """Рассчитать метрики по условиям и категориям."""
    by_condition = defaultdict(list)
    by_category = defaultdict(list)

    for record in records:
        by_condition[record["condition"]].append(record)
        by_category[(record["condition"], record["category"])].append(record)

    def metrics(items: list[dict]) -> dict:
        total = len(items)
        correct = sum(item["score"] == 1.0 for item in items)
        formatted = sum(item["format_compliant"] for item in items)
        truncated = sum(item["done_reason"] == "length" for item in items)
        completed = total - truncated
        extraction = Counter(item["extraction_method"] or "not_found" for item in items)
        return {
            "total": total,
            "correct": correct,
            "accuracy": round(correct / total * 100, 3) if total else 0.0,
            "format_compliant": formatted,
            "format_compliance_pct": (
                round(formatted / total * 100, 3) if total else 0.0
            ),
            "completed": completed,
            "truncated": truncated,
            "completion_pct": (round(completed / total * 100, 3) if total else 0.0),
            "extraction_methods": dict(sorted(extraction.items())),
        }

    conditions = {name: metrics(items) for name, items in sorted(by_condition.items())}
    categories = {
        f"{condition}/{category}": metrics(items)
        for (condition, category), items in sorted(by_category.items())
    }

    return {
        "total_observations": len(records),
        "conditions": conditions,
        "categories": categories,
    }


def build_markdown(report: dict) -> str:
    """Создать читаемый исследовательский отчёт."""
    summary = report["summary"]
    lines = [
        "# Small LLM Research Lab",
        "",
        "## Воспроизводимый отчёт оценки сохранённых ответов",
        "",
        "### Данные",
        "",
        f"- Заданий: **{report['case_count']}**",
        f"- Наблюдений: **{summary['total_observations']}**",
        f"- Модель: **{', '.join(report['models'])}**",
        f"- Источник генераций: **{', '.join(report['origins'])}**",
        "- Диагностические ответы старого промпта в расчёт не включены.",
        "- Повторная генерация модели не выполнялась: оценивались сохранённые ответы.",
        "",
        "### Результаты по условиям",
        "",
        "| Условие | Правильные ответы | Точность | Формат FINAL | Завершено | Оборвано |",
        "|---|---:|---:|---:|---:|---:|",
    ]

    for condition, item in summary["conditions"].items():
        lines.append(
            f"| {condition} | {item['correct']}/{item['total']} "
            f"| {item['accuracy']:.3f}% "
            f"| {item['format_compliance_pct']:.3f}% "
            f"| {item['completed']} | {item['truncated']} |"
        )

    lines.extend(
        [
            "",
            "### Способы извлечения числового ответа",
            "",
            "| Условие | Метод | Количество |",
            "|---|---|---:|",
        ]
    )
    for condition, item in summary["conditions"].items():
        for method, count in item["extraction_methods"].items():
            lines.append(f"| {condition} | {method} | {count} |")

    lines.extend(
        [
            "",
            "### Результаты по категориям",
            "",
            "| Условие / категория | Правильные | Всего | Точность |",
            "|---|---:|---:|---:|",
        ]
    )
    for name, item in summary["categories"].items():
        lines.append(
            f"| {name} | {item['correct']} | {item['total']} "
            f"| {item['accuracy']:.3f}% |"
        )

    lines.extend(
        [
            "",
            "### Методика и ограничения",
            "",
            "- Числовая точность и соблюдение формата `FINAL:` — разные метрики.",
            "- Ответ с `done_reason=length` учитывается как оборванная генерация "
            "и получает нулевую точность.",
            "- Если строка `FINAL:` отсутствует, оценщик может извлечь число "
            "из последней непустой строки; такой ответ не становится "
            "форматно корректным.",
            "- Оценка основана на сохранённых ответах и эталонных значениях.",
            "- Данный отчёт не является повторным запуском эксперимента.",
            "",
            "### Проверка целостности",
            "",
            "- SHA-256 файлов исходных данных рассчитаны и сохранены в `report.json`.",
            f"- Проверено наблюдений: {summary['total_observations']}.",
            "- Проверены связи заданий, ответов и трассировок.",
            "- Проверены SHA-256 prompt и answer.",
            "",
        ]
    )
    return "\n".join(lines)


def build_html(markdown: str, report: dict) -> str:
    """Создать автономную HTML-страницу без внешних зависимостей."""
    rows = []
    for condition, item in report["summary"]["conditions"].items():
        rows.append(
            "<tr>"
            f"<th>{html.escape(condition)}</th>"
            f"<td>{item['correct']}/{item['total']}</td>"
            f"<td>{item['accuracy']:.3f}%</td>"
            f"<td>{item['format_compliance_pct']:.3f}%</td>"
            f"<td>{item['completed']}</td>"
            f"<td>{item['truncated']}</td>"
            "</tr>"
        )

    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Small LLM Research Lab — отчёт</title>
<style>
body {{ max-width: 1000px; margin: 40px auto; padding: 0 20px;
font: 16px/1.6 system-ui, sans-serif; color: #202124; }}
h1, h2 {{ line-height: 1.25; }}
table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
th, td {{ border: 1px solid #bbb; padding: 9px; text-align: left; }}
th {{ background: #f1f3f4; }}
.note {{ color: #555; }}
</style>
</head>
<body>
<h1>Small LLM Research Lab</h1>
<p class="note">Воспроизводимая оценка сохранённых ответов Qwen2.5 1.5B</p>
<h2>Сравнение условий</h2>
<table>
<thead><tr><th>Условие</th><th>Правильно</th><th>Точность</th>
<th>Формат FINAL</th><th>Завершено</th><th>Оборвано</th></tr></thead>
<tbody>{"".join(rows)}</tbody>
</table>
<p>Всего заданий: {report["case_count"]}.
Всего наблюдений: {report["summary"]["total_observations"]}.</p>
<p>Полный отчёт и машинные данные находятся в соседних файлах артефакта.</p>
</body>
</html>
"""


def create_report(
    cases_path: Path,
    responses_path: Path,
    traces_path: Path,
    output: Path,
) -> dict:
    """Проверить данные, оценить ответы и записать комплект отчётов."""
    cases = load_jsonl(cases_path)
    responses = load_jsonl(responses_path)
    traces = load_jsonl(traces_path)

    scored = validate_dataset(cases, responses, traces)
    summary = summarize(scored)

    report = {
        "project": "Small LLM Research Lab",
        "schema_version": 1,
        "case_count": len(cases),
        "models": sorted({item["model_id"] for item in responses}),
        "origins": sorted({item["origin"] for item in responses}),
        "source_files": {
            "cases": {
                "path": str(cases_path),
                "sha256": sha256_file(cases_path),
            },
            "responses": {
                "path": str(responses_path),
                "sha256": sha256_file(responses_path),
            },
            "traces": {
                "path": str(traces_path),
                "sha256": sha256_file(traces_path),
            },
        },
        "summary": summary,
    }

    output.mkdir(parents=True, exist_ok=True)
    (output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output / "report.md").write_text(build_markdown(report), encoding="utf-8")
    with (output / "scored.jsonl").open("w", encoding="utf-8") as handle:
        for record in scored:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    (output / "index.html").write_text(
        build_html(build_markdown(report), report), encoding="utf-8"
    )

    files = ["report.json", "report.md", "scored.jsonl", "index.html"]
    manifest = {
        "project": "Small LLM Research Lab — Reproducible Evaluation Report",
        "schema_version": 1,
        "files": files,
        "record_count": len(scored),
        "case_count": len(cases),
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Проверить данные эксперимента и построить отчёт"
    )
    parser.add_argument("--cases", type=Path, default=Path("data/cases.jsonl"))
    parser.add_argument("--responses", type=Path, default=Path("data/responses.jsonl"))
    parser.add_argument("--traces", type=Path, default=Path("data/traces.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()

    try:
        report = create_report(args.cases, args.responses, args.traces, args.output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"[ERROR] Исследовательский отчёт не создан: {error}", file=sys.stderr)
        return 1

    print("[OK] Данные проверены, отчёт создан.")
    print(f"Заданий: {report['case_count']}")
    print(f"Наблюдений: {report['summary']['total_observations']}")
    for condition, item in report["summary"]["conditions"].items():
        print(
            f"{condition}: {item['correct']}/{item['total']} "
            f"({item['accuracy']:.3f}%), "
            f"оборвано: {item['truncated']}"
        )
    print(f"Результаты: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

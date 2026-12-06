"""Тесты оценщика, целостности данных и полного исследовательского отчёта."""

import json
from pathlib import Path

import pytest

from experiments.evaluate import score
from src.research_report import create_report, validate_dataset


def make_records(answer="FINAL: 2", done_reason="stop"):
    """Создать минимальный согласованный набор задания, ответа и трассировки."""
    case = {
        "case_id": "case-1",
        "category": "arithmetic",
        "dataset": "test",
        "expected": "2",
        "question": "Сколько будет 1 + 1?",
    }
    response = {
        "observation_id": "obs-1",
        "case_id": "case-1",
        "category": "arithmetic",
        "condition": "baseline",
        "expected": "2",
        "question": "Сколько будет 1 + 1?",
        "answer": answer,
        "prompt": "Реши задачу.",
        "trace_id": "trace-1",
        "model_id": "test-model",
        "origin": "test",
    }

    import hashlib

    def digest(value):
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    trace = {
        "observation_id": "obs-1",
        "trace_id": "trace-1",
        "model_id": "test-model",
        "origin": "test",
        "done_reason": done_reason,
        "answer_sha256": digest(answer),
        "prompt_sha256": digest(response["prompt"]),
    }
    return [case], [response], [trace]


def test_correct_answer_without_final_is_still_numerically_correct():
    result = score({"answer": "Ответ: 2", "expected": "2"})
    assert result["score"] == 1.0
    assert result["format_compliant"] is False
    assert result["extraction_method"] == "last_line"


def test_final_format_is_detected():
    result = score({"answer": "FINAL: 2", "expected": "2"})
    assert result["score"] == 1.0
    assert result["format_compliant"] is True
    assert result["extraction_method"] == "FINAL"


def test_truncated_generation_is_not_scored_as_correct():
    result = score({"answer": "FINAL: 2", "expected": "2", "done_reason": "length"})
    assert result["score"] == 0.0
    assert result["format_compliant"] is False
    assert result["extraction_method"] == "truncated"


def test_dataset_validator_accepts_consistent_records():
    cases, responses, traces = make_records()
    scored = validate_dataset(cases, responses, traces)
    assert len(scored) == 1
    assert scored[0]["score"] == 1.0


def test_dataset_validator_rejects_changed_answer():
    cases, responses, traces = make_records()
    responses[0]["answer"] = "FINAL: 999"
    with pytest.raises(ValueError, match="SHA-256 ответа"):
        validate_dataset(cases, responses, traces)


def test_full_research_dataset_reproduces_known_results(tmp_path: Path):
    root = Path(__file__).resolve().parents[1]
    report = create_report(
        root / "data/cases.jsonl",
        root / "data/responses.jsonl",
        root / "data/traces.jsonl",
        tmp_path / "report",
    )

    conditions = report["summary"]["conditions"]

    assert report["case_count"] == 334
    assert report["summary"]["total_observations"] == 1002
    assert conditions["baseline"]["correct"] == 31
    assert conditions["cot"]["correct"] == 244
    assert conditions["cot_self_check"]["correct"] == 220

    assert sum(item["truncated"] for item in conditions.values()) == 16
    assert sum(item["completed"] for item in conditions.values()) == 986

    output = tmp_path / "report"
    for filename in (
        "report.md",
        "report.json",
        "scored.jsonl",
        "index.html",
        "manifest.json",
    ):
        assert (output / filename).is_file()

    machine_report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert machine_report["summary"]["total_observations"] == 1002

    scored_lines = (output / "scored.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(scored_lines) == 1002

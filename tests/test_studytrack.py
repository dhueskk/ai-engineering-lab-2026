import json

import pytest

from src.report import generate_report, render_report
from src.studytrack import analyze, load_data


def test_load_data(tmp_path):
    path = tmp_path / "students.csv"
    path.write_text(
        "student_id,subject,score\n"
        "S001,Python,90\n"
        "S002,Python,50\n",
        encoding="utf-8",
    )

    records = load_data(path)

    assert len(records) == 2
    assert records[0]["score"] == 90
    assert records[1]["student_id"] == "S002"


def test_analyze():
    records = [
        {"student_id": "S001", "subject": "Python", "score": 90},
        {"student_id": "S002", "subject": "Python", "score": 50},
    ]

    result = analyze(records)

    assert result["total_students"] == 2
    assert result["total_records"] == 2
    assert result["average_score"] == 70
    assert result["passed_students"] == 1
    assert result["retake_students"] == 1
    assert result["pass_rate"] == 50
    assert result["subjects"]["Python"] == 70


@pytest.mark.parametrize("score", [-1, 101])
def test_invalid_score(tmp_path, score):
    path = tmp_path / "invalid.csv"
    path.write_text(
        f"student_id,subject,score\nS001,Python,{score}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        load_data(path)


def test_empty_dataset(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text(
        "student_id,subject,score\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        load_data(path)


def test_duplicate_records(tmp_path):
    path = tmp_path / "duplicate.csv"
    path.write_text(
        "student_id,subject,score\n"
        "S001,Python,90\n"
        "S001,Python,80\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        load_data(path)


def test_pass_boundary():
    records = [
        {"student_id": "S001", "subject": "Python", "score": 60},
        {"student_id": "S002", "subject": "Python", "score": 59},
    ]

    result = analyze(records)

    assert result["passed_students"] == 1
    assert result["retake_students"] == 1


def test_render_report():
    records = [
        {"student_id": "S001", "subject": "Python", "score": 90},
    ]

    html = render_report(analyze(records))

    assert "StudyTrack" in html
    assert "S001" in html
    assert "Python" in html
    assert "90" in html


def test_generate_report(tmp_path):
    path = tmp_path / "students.csv"
    path.write_text(
        "student_id,subject,score\n"
        "S001,Python,90\n",
        encoding="utf-8",
    )

    output = tmp_path / "outputs"

    generate_report(path, output)

    assert (output / "report.html").is_file()
    assert (output / "summary.json").is_file()

    summary = json.loads(
        (output / "summary.json").read_text(encoding="utf-8")
    )

    assert summary["total_students"] == 1
    assert summary["average_score"] == 90
    assert summary["pass_rate"] == 100

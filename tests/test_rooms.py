import json
import subprocess
import sys
from itertools import combinations_with_replacement
from pathlib import Path

import pytest

from src.rooms import free_slots, report


def test_free_slots_match_minute_by_minute_reference():
    # Перебираем пары занятий, включая вложенные, смежные и выходящие за день.
    intervals = [(a, b) for a in range(7) for b in range(a + 1, 8)]
    for busy in combinations_with_replacement(intervals, 2):
        for minimum in (1, 2, 4):
            expected = []
            start = None
            for minute in range(1, 7):
                free = minute < 6 and all(not a <= minute < b for a, b in busy)
                if free and start is None:
                    start = minute
                if not free and start is not None:
                    if minute - start >= minimum:
                        expected.append((start, minute))
                    start = None
            assert list(free_slots(1, 6, list(reversed(busy)), minimum)) == expected


def timetable(rooms):
    return {"date": "2026-12-07", "opens": "09:00", "closes": "12:00", "rooms": rooms}


@pytest.mark.parametrize(
    "bad", [["25:00", "10:00"], ["10:00", "10:00"], ["09:00"], None]
)
def test_bad_booking_identifies_room_and_booking(bad):
    with pytest.raises(ValueError, match="А-101, занятие 2"):
        report(timetable({"А-101": [["09:00", "10:00"], bad]}), 45)


def test_cli_creates_report_and_preserves_it_on_invalid_input(tmp_path):
    source = tmp_path / "input.json"
    output = tmp_path / "results" / "rooms.txt"
    data = timetable({"A": [["09:45", "10:30"]], "B": [], "C": [["08:00", "13:00"]]})
    source.write_text(json.dumps(data), encoding="utf-8")
    command = [
        sys.executable,
        "-m",
        "src.rooms",
        "--input",
        str(source),
        "--output",
        str(output),
    ]
    subprocess.run(command, check=True)
    expected = """Свободные аудитории на 2026-12-07
09:00–12:00, окна от 45 мин.

A
  09:00–09:45  (45 мин.)
  10:30–12:00  (90 мин.)

B
  09:00–12:00  (180 мин.)

C
  Подходящих окон нет
"""
    assert output.read_text(encoding="utf-8") == expected
    source.write_text("{", encoding="utf-8")
    failed = subprocess.run(command, capture_output=True)
    assert failed.returncode == 1
    assert failed.stderr
    assert output.read_text(encoding="utf-8") == expected


def test_reference_schedule():
    data = json.loads(Path("data/timetable.json").read_text(encoding="utf-8"))
    result = report(data, 45)
    assert "А-101\n  11:00–13:30  (150 мин.)\n  15:00–18:00  (180 мин.)" in result
    assert "А-102\n  12:10–13:00  (50 мин.)\n  14:30–16:00  (90 мин.)" in result

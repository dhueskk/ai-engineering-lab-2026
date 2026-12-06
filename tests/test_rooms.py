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
    sections = result.split("\n\n")
    assert sections[1].startswith("А-101\n")
    assert sections[1].endswith("11:00–13:30  (150 мин.)\n  15:00–18:00  (180 мин.)")
    assert sections[2].startswith("А-102\n")
    assert sections[2].endswith("12:10–13:00  (50 мин.)\n  14:30–16:00  (90 мин.)")


@pytest.mark.parametrize(
    ("criteria", "names"),
    [
        ({"seats": 40}, ["Б-201", "Б-202"]),
        ({"desks": 9}, ["А-101", "А-102"]),
        ({"projector": True}, ["А-101", "Б-201", "Б-202"]),
        ({"internet": True}, ["А-101", "А-102", "Б-201"]),
        ({"kind": "hall", "internet": True}, ["Б-201"]),
        ({"seats": 30, "desks": 15, "projector": True, "internet": True}, ["А-101"]),
        ({"kind": "hall", "desks": 15}, []),
    ],
)
def test_room_filters(criteria, names):
    data = json.loads(Path("data/timetable.json").read_text(encoding="utf-8"))
    result = report(data, 45, **criteria)
    assert [r for r in data["rooms"] if r in result.splitlines()] == names
    assert ("Нет помещений" in result) == (not names)


def test_coworking_cli(tmp_path):
    output = tmp_path / "creative.txt"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "src.rooms",
            "--input",
            "data/coworkings.json",
            "--min-minutes",
            "90",
            "--seats",
            "16",
            "--desks",
            "8",
            "--kind",
            "coworking",
            "--projector",
            "--internet",
            "--output",
            str(output),
        ],
        check=True,
    )
    result = output.read_text(encoding="utf-8")
    assert "Творческие коворкинги на 2026-12-07" in result
    assert "Макетная мастерская" not in result
    assert "Медиастудия" in result
    assert "Брони: 10:00–12:00, 14:30–17:00" in result
    assert "12:00–14:30  (150 мин.)\n  17:00–20:00  (180 мин.)" in result


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("desks", -1),
        ("capacity", True),
        ("internet", "нет"),
        ("projector", 0),
        ("kind", "other"),
    ],
)
def test_invalid_profile_even_when_filtered_out(field, value):
    data = json.loads(Path("data/timetable.json").read_text(encoding="utf-8"))
    data["rooms"]["А-101"][field] = value
    with pytest.raises(ValueError, match="А-101"):
        report(data, 45, seats=1000)


def test_old_schedule_cannot_promise_equipment():
    assert "Нет помещений" in report(timetable({"A": []}), 45, projector=True)

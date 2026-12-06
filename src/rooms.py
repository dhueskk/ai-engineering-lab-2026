"""Подбор свободных аудиторий по дневному расписанию."""

import argparse
import json
import re
from datetime import date
from pathlib import Path


def minutes(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value
    ):
        raise ValueError(f"ожидалось время ЧЧ:ММ, получено {value!r}")
    hours, minute = map(int, value.split(":"))
    return hours * 60 + minute


def interval(start: str, end: str) -> tuple[int, int]:
    left, right = minutes(start), minutes(end)
    if left >= right:
        raise ValueError(f"начало {start} должно предшествовать концу {end}")
    return left, right


def free_slots(opens: int, closes: int, busy: list[tuple[int, int]], minimum: int):
    cursor = opens
    for start, end in sorted(busy):
        if start >= closes:
            break
        if start - cursor >= minimum:
            yield cursor, start
        cursor = max(cursor, end)
    if closes - cursor >= minimum:
        yield cursor, closes


def clock(value: int) -> str:
    return f"{value // 60:02}:{value % 60:02}"


def report(schedule: dict, minimum: int) -> str:
    if minimum < 1:
        raise ValueError("минимальная длительность должна быть положительной")
    if (
        not isinstance(schedule, dict)
        or not {"date", "opens", "closes", "rooms"} <= schedule.keys()
    ):
        raise ValueError("в расписании обязательны поля date, opens, closes и rooms")
    day = schedule["date"]
    if not isinstance(day, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise ValueError("ожидалась дата ГГГГ-ММ-ДД")
    date.fromisoformat(day)
    opens, closes = interval(schedule["opens"], schedule["closes"])
    rooms = schedule["rooms"]
    if not isinstance(rooms, dict) or not rooms:
        raise ValueError("rooms должен содержать хотя бы одну аудиторию")
    lines = [
        f"Свободные аудитории на {day}",
        f"{clock(opens)}–{clock(closes)}, окна от {minimum} мин.",
    ]
    for room, bookings in sorted(rooms.items()):
        if not room.strip() or not room.isprintable() or not isinstance(bookings, list):
            raise ValueError(f"нужны название аудитории и список занятий: {room!r}")
        busy = []
        for number, booking in enumerate(bookings, 1):
            try:
                if not isinstance(booking, list) or len(booking) != 2:
                    raise ValueError("ожидалась пара [начало, конец]")
                busy.append(interval(*booking))
            except ValueError as error:
                raise ValueError(f"{room}, занятие {number}: {error}") from error
        lines.extend(["", room])
        slots = [
            f"  {clock(a)}–{clock(b)}  ({b - a} мин.)"
            for a, b in free_slots(opens, closes, busy, minimum)
        ]
        lines.extend(slots or ["  Подходящих окон нет"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-minutes", type=int, default=45)
    args = parser.parse_args()
    try:
        if args.input.resolve() == args.output.resolve():
            raise ValueError("для отчёта нужен отдельный файл")
        schedule = json.loads(args.input.read_text(encoding="utf-8-sig"))
        result = report(schedule, args.min_minutes)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(result, encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Ошибка: {error}\n")
    print(f"Отчёт за {schedule['date']} записан в {args.output}")


if __name__ == "__main__":
    main()

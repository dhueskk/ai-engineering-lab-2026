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


KINDS = {"classroom": "учебная аудитория", "hall": "зал", "coworking": "коворкинг"}


def describe_room(room: str, entry: dict) -> str:
    kind = entry.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValueError(f"{room}: неизвестный тип помещения")
    for field, lower in (("capacity", 1), ("desks", 0)):
        value = entry.get(field)
        if type(value) is not int or value < lower:
            raise ValueError(f"{room}: {field} должно быть целым числом от {lower}")
    for field in ("projector", "internet"):
        if not isinstance(entry.get(field), bool):
            raise ValueError(f"{room}: для {field} требуется true или false")
    return (
        f"  {KINDS[entry['kind']]} · мест: {entry['capacity']} · парт: {entry['desks']} · "
        f"проектор: {'есть' if entry['projector'] else 'нет'} · "
        f"интернет: {'есть' if entry['internet'] else 'нет'}"
    )


def report(
    schedule: dict,
    minimum: int,
    *,
    seats=0,
    desks=0,
    kind=None,
    projector=False,
    internet=False,
) -> str:
    if minimum < 1:
        raise ValueError("минимальная длительность должна быть положительной")
    if (
        not isinstance(schedule, dict)
        or not {"date", "opens", "closes"} <= schedule.keys()
        or len({"rooms", "coworkings"} & schedule.keys()) != 1
    ):
        raise ValueError(
            "нужны date, opens, closes и ровно один раздел rooms или coworkings"
        )
    if seats < 0 or desks < 0:
        raise ValueError("число мест и парт должно быть неотрицательным")
    day = schedule["date"]
    if not isinstance(day, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise ValueError("ожидалась дата ГГГГ-ММ-ДД")
    date.fromisoformat(day)
    opens, closes = interval(schedule["opens"], schedule["closes"])
    creative = "coworkings" in schedule
    rooms = schedule["coworkings" if creative else "rooms"]
    if not isinstance(rooms, dict) or not rooms:
        raise ValueError("в расписании требуется хотя бы одно помещение")
    lines = [
        f"Творческие коворкинги на {day}"
        if creative
        else f"Свободные аудитории на {day}",
        f"{clock(opens)}–{clock(closes)}, окна от {minimum} мин.",
    ]
    matched = 0
    for room, entry in sorted(rooms.items()):
        profile = entry if isinstance(entry, dict) else None
        description = describe_room(room, profile) if profile is not None else None
        if creative and (profile is None or profile["kind"] != "coworking"):
            raise ValueError(
                f"{room}: в разделе coworkings требуется карточка коворкинга"
            )
        bookings = profile.get("bookings") if profile is not None else entry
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
        if profile is None:
            if seats or desks or kind or projector or internet:
                continue
        elif (
            profile["capacity"] < seats
            or profile["desks"] < desks
            or (kind and kind != profile["kind"])
            or (projector and not profile["projector"])
            or (internet and not profile["internet"])
        ):
            continue
        matched += 1
        lines.extend(["", room])
        if description:
            lines.append(description)
        if creative:
            booked = ", ".join(f"{clock(a)}–{clock(b)}" for a, b in sorted(busy))
            lines.append(f"  Брони: {booked or 'нет'}")
            lines.append("  Свободные окна:")
        slots = [
            f"  {clock(a)}–{clock(b)}  ({b - a} мин.)"
            for a, b in free_slots(opens, closes, busy, minimum)
        ]
        lines.extend(slots or ["  Подходящих окон нет"])
    if not matched:
        lines.append("Нет помещений с запрошенными характеристиками.")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-minutes", type=int, default=45)
    parser.add_argument("--seats", type=int, default=0, help="минимальная вместимость")
    parser.add_argument("--desks", type=int, default=0, help="минимальное число парт")
    parser.add_argument("--kind", choices=KINDS, help="тип помещения")
    parser.add_argument("--projector", action="store_true", help="требуется проектор")
    parser.add_argument("--internet", action="store_true", help="требуется интернет")
    args = parser.parse_args()
    try:
        if args.input.resolve() == args.output.resolve():
            raise ValueError("для отчёта нужен отдельный файл")
        schedule = json.loads(args.input.read_text(encoding="utf-8-sig"))
        result = report(
            schedule,
            args.min_minutes,
            seats=args.seats,
            desks=args.desks,
            kind=args.kind,
            projector=args.projector,
            internet=args.internet,
        )
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(result, encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Ошибка: {error}\n")
    print(f"Отчёт за {schedule['date']} записан в {args.output}")


if __name__ == "__main__":
    main()

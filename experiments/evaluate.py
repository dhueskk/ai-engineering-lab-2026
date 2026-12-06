"""Офлайн-оценка числовых ответов GSM8K."""

import re
from decimal import Decimal, InvalidOperation

NUMBER_PATTERN = re.compile(
    r"(?<![\w.])\$?\s*[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
)

FINAL_PATTERN = re.compile(
    r"(?i)\bFINAL\s*:\s*"
    r"(\$?\s*[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
)

FINAL_LINE_PATTERN = re.compile(
    r"(?im)^\s*FINAL\s*:\s*"
    r"\$?\s*[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*$"
)


def parse_number(value):
    """Преобразует строковое представление числа в Decimal."""
    if value is None:
        return None

    normalized = str(value).strip()
    normalized = normalized.replace("$", "").replace(",", "").strip()

    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def score(record):
    """
    Оценивает числовую точность и соблюдение формата отдельно.

    score:
        1.0 — числовой ответ правильный;
        0.0 — числовой ответ неправильный или не найден.

    format_compliant:
        True — отдельная строка FINAL: число оформлена правильно;
        False — формат нарушен.
    """
    answer = str(record.get("answer", ""))
    expected = parse_number(record.get("expected"))

    if record.get("done_reason") == "length":
        return {
            "score": 0.0,
            "format_compliant": False,
            "extraction_method": "truncated",
            "reason": "Генерация оборвалась на лимите токенов; ответ не завершён.",
        }

    format_compliant = bool(FINAL_LINE_PATTERN.search(answer))

    if expected is None:
        return {
            "score": 0.0,
            "format_compliant": format_compliant,
            "extraction_method": None,
            "reason": "Некорректный эталонный ответ.",
        }

    matches = list(FINAL_PATTERN.finditer(answer))

    if matches:
        raw_predicted = matches[-1].group(1)
        extraction_method = "FINAL"
    else:
        lines = [line.strip() for line in answer.splitlines() if line.strip()]

        if not lines:
            return {
                "score": 0.0,
                "format_compliant": False,
                "extraction_method": None,
                "reason": "Ответ пустой, числовое значение не найдено.",
            }

        last_line_numbers = list(NUMBER_PATTERN.finditer(lines[-1]))

        if not last_line_numbers:
            return {
                "score": 0.0,
                "format_compliant": False,
                "extraction_method": None,
                "reason": "В последней строке не найден числовой ответ.",
            }

        raw_predicted = last_line_numbers[-1].group(0)
        extraction_method = "last_line"

    predicted = parse_number(raw_predicted)

    if predicted is None:
        return {
            "score": 0.0,
            "format_compliant": format_compliant,
            "extraction_method": extraction_method,
            "reason": "Не удалось преобразовать ответ в число.",
        }

    if predicted == expected:
        reason = f"Правильно: {predicted}."
        result = 1.0
    else:
        reason = f"Неправильно: получено {predicted}, ожидалось {expected}."
        result = 0.0

    return {
        "score": result,
        "format_compliant": format_compliant,
        "extraction_method": extraction_method,
        "reason": reason,
    }

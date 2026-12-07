"""Validate saved demo artifacts against the fixed examples in data/demo.md."""

import argparse
import json
import sys
from html.parser import HTMLParser
from math import isclose
from pathlib import Path


class ReportHTML(HTMLParser):
    """Read visible metric values and table cells from the saved report."""

    def __init__(self) -> None:
        super().__init__()
        self.metrics: dict[str, str] = {}
        self.sections: dict[str, list[list[str]]] = {}
        self._section = None
        self._metric = None
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        identifier = dict(attrs).get("id", "")
        if tag == "section":
            self._section = self.sections.setdefault(identifier, [])
        if tag in {"dd", "strong"} and identifier.startswith("metric-"):
            self._metric = identifier
            self.metrics[identifier] = ""
        if tag == "tr":
            self._row = []
        if tag in {"td", "th"} and self._row is not None:
            self._cell = ""

    def handle_data(self, data):
        if self._metric is not None:
            self.metrics[self._metric] += data
        if self._cell is not None:
            self._cell += data

    def handle_endtag(self, tag):
        if tag in {"dd", "strong"}:
            self._metric = None
        if tag in {"td", "th"} and self._cell is not None:
            self._row.append(self._cell.strip())
            self._cell = None
        if tag == "tr" and self._section is not None and self._row:
            self._section.append(self._row)
            self._row = None
        if tag == "section":
            self._section = None


def _invalid_constant(token: str) -> None:
    raise ValueError(f"Nonstandard JSON value: {token}")


def _expect(label: str, actual: object, expected: object) -> None:
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def _expect_subset(label: str, actual: dict, expected: dict) -> None:
    for key, value in expected.items():
        _expect(f"{label}.{key}", actual[key], value)


def _check_json(report: dict) -> None:
    _expect_subset(
        "overview",
        report,
        {"schema_version": 1, "row_count": 13, "column_count": 7, "cell_count": 91},
    )
    _expect(
        "source",
        report["source"],
        {"filename": "demo.csv", "format": "csv", "sheet": None},
    )
    _expect("missing count", report["missing"]["count"], 3)
    _expect("missing fraction", isclose(report["missing"]["fraction"], 3 / 91), True)
    _expect_subset(
        "duplicates", report["duplicates"], {"rows_in_groups": 2, "repeated_rows": 1}
    )
    columns = {column["name"]: column for column in report["columns"]}
    _expect(
        "missing by column",
        {name: column["missing"]["count"] for name, column in columns.items()},
        {
            "order_id": 0,
            "category": 0,
            "units": 0,
            "unit_price": 0,
            "order_value": 0,
            "discount_code": 2,
            "status": 1,
        },
    )
    _expect_subset(
        "order_id", columns["order_id"], {"kind": "text", "unique_count": 12}
    )
    _expect("order_value total", columns["order_value"]["numeric"]["total"], 3020)
    for name, q1, q3, width, lower, upper in (
        ("units", 4, 9, 5, -3.5, 16.5),
        ("order_value", 80, 180, 100, -70, 330),
    ):
        _expect_subset(name, columns[name]["numeric"], {"q1": q1, "q3": q3})
        _expect_subset(
            name,
            columns[name]["outliers"],
            {
                "iqr": width,
                "lower_bound": lower,
                "upper_bound": upper,
                "candidate_count": 1,
            },
        )
    price = columns["unit_price"]
    _expect_subset("unit_price", price["numeric"], {"q1": 20, "q3": 20})
    _expect_subset(
        "unit_price",
        price["outliers"],
        {"iqr": 0, "candidate_count": None, "reason": "zero_iqr"},
    )
    pairs = {
        frozenset((item["left"], item["right"])): item
        for item in report["correlations"]
    }
    pair = pairs[frozenset(("units", "order_value"))]
    _expect("correlation pair count", pair["pair_count"], 13)
    _expect("Pearson r", isclose(pair["coefficient"], 1), True)
    for other in ("units", "order_value"):
        _expect_subset(
            f"unit_price correlation with {other}",
            pairs[frozenset(("unit_price", other))],
            {"pair_count": 13, "coefficient": None, "reason": "constant_input"},
        )


def _check_html(contents: str) -> None:
    report = ReportHTML()
    report.feed(contents)
    report.close()
    _expect_subset(
        "HTML overview",
        report.metrics,
        {
            "metric-rows": "13",
            "metric-columns": "7",
            "metric-cells": "91",
            "metric-missing": "3",
            "metric-missing-share": "3.30%",
            "metric-duplicates": "1",
            "metric-duplicate-group-rows": "2",
        },
    )
    _expect(
        "HTML sections",
        set(report.sections),
        {
            "summary",
            "profile",
            "statistics",
            "outliers",
            "correlations",
            "recommendations",
        },
    )
    expected_rows = {
        "profile": [
            ["order_id", "text", "13", "12", "0", "0.00%"],
            ["discount_code", "text", "11", "3", "2", "15.38%"],
            ["status", "text", "12", "2", "1", "7.69%"],
        ],
        "outliers": [
            ["units", "5", "-3.5", "16.5", "1", "Evaluated"],
            ["order_value", "100", "-70", "330", "1", "Evaluated"],
            ["unit_price", "0", "—", "—", "—", "Zero interquartile range"],
        ],
        "correlations": [
            ["units", "order_value", "13", "1", "Evaluated"],
            ["units", "unit_price", "13", "—", "Constant input on the paired rows"],
            [
                "unit_price",
                "order_value",
                "13",
                "—",
                "Constant input on the paired rows",
            ],
        ],
    }
    for section, rows in expected_rows.items():
        for row in rows:
            if row not in report.sections[section]:
                raise ValueError(f"HTML {section} is missing the expected row {row!r}")
    stats = {row[0]: row for row in report.sections["statistics"]}
    _expect("HTML order_value total", stats["order_value"][5], "3020")
    for name, quartiles in (
        ("units", ["4", "9"]),
        ("unit_price", ["20", "20"]),
        ("order_value", ["80", "180"]),
    ):
        _expect(f"HTML {name} quartiles", stats[name][-2:], quartiles)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "report_dir", type=Path, help="Directory containing both reports."
    )
    args = parser.parse_args()
    try:
        json_text = (args.report_dir / "report.json").read_text(encoding="utf-8")
        html_text = (args.report_dir / "report.html").read_text(encoding="utf-8")
        _check_json(json.loads(json_text, parse_constant=_invalid_constant))
        _check_html(html_text)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        print(f"Demo report check failed: {error}", file=sys.stderr)
        return 1
    print("Verified report.json and report.html against data/demo.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

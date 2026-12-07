import json
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from datadoctor.analysis import analyze
from datadoctor.loading import LoadedTable
from datadoctor.reports import render_html, render_json, write_reports


def test_html_and_json_show_the_same_profile_and_statistics(tmp_path: Path) -> None:
    frame = pd.DataFrame({"Price": [4, 4, None, 12], "Units": [1, 1, 3, 4]})
    table = LoadedTable(frame, "orders.csv", "csv")
    html_path, json_path = write_reports(analyze(frame), table, tmp_path)
    report = json.loads(json_path.read_text(encoding="utf-8"))
    html = html_path.read_text(encoding="utf-8")

    assert report["schema_version"] == 1
    assert report["source"]["filename"] == "orders.csv"
    for metric, value in {
        "rows": report["row_count"],
        "columns": report["column_count"],
        "cells": report["cell_count"],
        "missing": report["missing"]["count"],
        "duplicate-group-rows": report["duplicates"]["rows_in_groups"],
        "duplicates": report["duplicates"]["repeated_rows"],
    }.items():
        assert f'id="metric-{metric}">{value}<' in html
    price = report["columns"][0]
    assert price["numeric"]["total"] == 20
    assert '<th scope="row">Price</th><td>numeric</td><td>3</td><td>2</td>' in html
    assert (
        '<th scope="row">Price</th><td>3</td><td>0</td><td>4</td><td>12</td><td>20</td>'
        in html
    )
    assert 'value="0.25"' in html
    assert "25.00%" in html
    assert "Too few observations" in html
    assert "<style>" in html
    assert "<script" not in html
    assert "http://" not in html and "https://" not in html


def test_html_escapes_names_and_reports_omit_paths_and_raw_rows() -> None:
    name = '<img src=x onerror="alert(1)">'
    frame = pd.DataFrame({name: ["private raw value", None], "Сумма": [1, 2]})
    table = LoadedTable(frame, r"C:\private-folder\file&name.xlsx", "xlsx", "<sheet>")
    result = analyze(frame)
    html = render_html(result, table)
    raw_json = render_json(result, table)

    assert "<img" not in html
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html
    assert "file&amp;name.xlsx" in html
    assert "&lt;sheet&gt;" in html
    assert "Сумма" in raw_json
    assert json.loads(raw_json)["source"]["filename"] == "file&name.xlsx"
    for content in (html, raw_json):
        assert "private-folder" not in content
        assert "private raw value" not in content


def test_empty_table_uses_null_in_json_and_explains_empty_sections() -> None:
    frame = pd.DataFrame(columns=["units"])
    table = LoadedTable(frame, "empty.csv", "csv")
    result = analyze(frame)

    def reject(token: str) -> None:
        pytest.fail(f"Found a nonstandard JSON value: {token}")

    report = json.loads(render_json(result, table), parse_constant=reject)
    html = render_html(result, table)

    assert report["missing"]["fraction"] is None
    assert report["columns"][0]["numeric"] is None
    assert 'id="metric-rows">0<' in html
    assert "Missing fractions require at least one row." in html
    assert "No applicable results." in html


def test_json_rejects_nonfinite_result_instead_of_writing_invalid_json() -> None:
    frame = pd.DataFrame({"a": [1]})
    result = analyze(frame)
    table = LoadedTable(frame, "one.csv", "csv")

    for value in [float("nan"), float("inf"), -float("inf")]:
        invalid = replace(result, missing=replace(result.missing, fraction=value))
        with pytest.raises(ValueError, match="Out of range"):
            render_json(invalid, table)

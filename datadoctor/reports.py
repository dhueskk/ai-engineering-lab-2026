"""Render one analysis as offline HTML and strict UTF-8 JSON."""

import json
from collections.abc import Iterable, Sequence
from html import escape
from importlib.resources import files
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory

from datadoctor.loading import LoadedTable
from datadoctor.models import AnalysisResult

_REASONS = {
    "insufficient_observations": "Too few observations",
    "zero_iqr": "Zero interquartile range",
    "constant_input": "Constant input on the paired rows",
    "arithmetic_overflow": "Outside the supported numeric range",
}


def _source(table: LoadedTable) -> dict[str, str | None]:
    return {
        "filename": PureWindowsPath(table.filename).name,
        "format": table.format,
        "sheet": table.sheet,
    }


def render_json(result: AnalysisResult, table: LoadedTable) -> str:
    payload = result.to_dict()
    payload["source"] = _source(table)
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def _value(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return format(value, ".12g")
    return str(value)


def _table(
    section: str, headers: Sequence[str], rows: Iterable[Sequence[object]]
) -> str:
    heading = "".join(f'<th scope="col">{escape(header)}</th>' for header in headers)
    body = []
    for name, *values in rows:
        cells = "".join(f"<td>{escape(_value(value))}</td>" for value in values)
        body.append(f'<tr><th scope="row">{escape(str(name))}</th>{cells}</tr>')
    if not body:
        return '<p class="note">No applicable results.</p>'
    return (
        f'<div class="table-wrap" tabindex="0" role="region" aria-labelledby="{section}-title">'
        f"<table><thead><tr>{heading}</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table></div>"
    )


def _missing_chart(result: AnalysisResult) -> str:
    rows = []
    for column in result.columns:
        fraction = column.missing.fraction
        if fraction is None:
            continue
        name = escape(column.name)
        rows.append(
            f'<li><span>{name}</span><meter min="0" max="1" value="{fraction}" '
            f'aria-label="Missing fraction for {name}"></meter>'
            f"<span>{fraction:.2%}</span></li>"
        )
    if not rows:
        return '<p class="note">Missing fractions require at least one row.</p>'
    return '<ul class="missing-chart">' + "".join(rows) + "</ul>"


def render_html(result: AnalysisResult, table: LoadedTable) -> str:
    source = _source(table)
    source_label = escape(source["filename"] or "")
    if source["sheet"] is not None:
        source_label += f" · Sheet {escape(source['sheet'])}"

    metrics = {
        "rows": ("Rows", result.row_count),
        "columns": ("Columns", result.column_count),
        "cells": ("Cells", result.cell_count),
        "missing": ("Missing cells", result.missing.count),
        "duplicates": ("Repeated rows", result.duplicates.repeated_rows),
    }
    cards = "".join(
        f'<div><dt>{label}</dt><dd id="metric-{key}">{value}</dd></div>'
        for key, (label, value) in metrics.items()
    )
    missing_fraction = result.missing.fraction
    missing_display = "—" if missing_fraction is None else f"{missing_fraction:.2%}"
    profile = _table(
        "profile",
        ("Column", "Type", "Filled", "Unique", "Missing", "Missing %"),
        (
            (
                col.name,
                col.kind,
                col.filled_count,
                col.unique_count,
                col.missing.count,
                None if col.missing.fraction is None else f"{col.missing.fraction:.2%}",
            )
            for col in result.columns
        ),
    )
    statistics = _table(
        "statistics",
        (
            "Column",
            "Finite",
            "Infinite",
            "Min",
            "Max",
            "Total",
            "Mean",
            "Median",
            "Sample SD",
            "Q1",
            "Q3",
        ),
        (
            (
                col.name,
                stats.finite_count,
                stats.nonfinite_count,
                stats.minimum,
                stats.maximum,
                stats.total,
                stats.mean,
                stats.median,
                stats.sample_std,
                stats.q1,
                stats.q3,
            )
            for col in result.columns
            if (stats := col.numeric) is not None
        ),
    )
    iqr = _table(
        "outliers",
        ("Column", "IQR", "Lower fence", "Upper fence", "Candidates", "Status"),
        (
            (
                col.name,
                item.iqr,
                item.lower_bound,
                item.upper_bound,
                item.candidate_count,
                _REASONS.get(item.reason, "Evaluated"),
            )
            for col in result.columns
            if (item := col.outliers) is not None
        ),
    )
    correlations = _table(
        "correlations",
        ("First column", "Second column", "Pairs", "Pearson r", "Status"),
        (
            (
                pair.left,
                pair.right,
                pair.pair_count,
                pair.coefficient,
                _REASONS.get(pair.reason, "Evaluated"),
            )
            for pair in result.correlations
        ),
    )
    suggestions = "".join(
        f"<li><strong>{escape(item.column if item.column is not None else 'Table')}"
        f"</strong> · {escape(item.observation)} {escape(item.action)}</li>"
        for item in result.recommendations
    )
    recommendations = (
        f"<ul>{suggestions}</ul>" if suggestions else "<p>No recommendations.</p>"
    )

    styles = files("datadoctor").joinpath("report.css").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>DataDoctor report</title>
<style>{styles}</style>
</head>
<body>
<header><div class="wrap">
<h1>DataDoctor report</h1>
<p class="source">{source_label}</p>
<nav aria-label="Report sections">
<a href="#profile">Column profile</a><a href="#statistics">Statistics</a>
<a href="#outliers">IQR</a><a href="#correlations">Correlations</a>
<a href="#recommendations">Recommendations</a>
</nav>
</div></header>
<main>
<section id="summary" aria-labelledby="summary-title">
<h2 id="summary-title">Overview</h2>
<dl class="metrics">{cards}</dl>
<p>Share of missing cells <strong id="metric-missing-share">{missing_display}</strong>
 · Rows in duplicate groups
 <strong id="metric-duplicate-group-rows">{result.duplicates.rows_in_groups}</strong></p>
</section>
<section id="profile" aria-labelledby="profile-title">
<h2 id="profile-title">Column profile</h2>{profile}
<h3>Missing values by column</h3>{_missing_chart(result)}
</section>
<section id="statistics" aria-labelledby="statistics-title">
<h2 id="statistics-title">Descriptive statistics</h2>{statistics}
<p class="note">Statistics use finite values. Sample SD requires at least two.
 A dash indicates an unavailable value, including results outside numeric range.</p>
</section>
<section id="outliers" aria-labelledby="outliers-title">
<h2 id="outliers-title">Potential outliers · IQR</h2>{iqr}
<p class="note">Candidates fall outside the 1.5 × IQR fences and warrant review in context.</p>
</section>
<section id="correlations" aria-labelledby="correlations-title">
<h2 id="correlations-title">Pearson correlations</h2>{correlations}
<p class="note">Each coefficient describes linear association among its paired observations.</p>
</section>
<section id="recommendations" aria-labelledby="recommendations-title">
<h2 id="recommendations-title">Recommendations</h2>{recommendations}
</section>
</main>
</body>
</html>
"""


def write_reports(
    result: AnalysisResult, table: LoadedTable, output_dir: Path
) -> tuple[Path, Path]:
    html_path = output_dir / "report.html"
    json_path = output_dir / "report.json"
    contents = (render_html(result, table), render_json(result, table))
    output_dir.mkdir(parents=True, exist_ok=True)
    for destination in (html_path, json_path):
        if destination.is_dir():
            raise IsADirectoryError(f"Report destination is a directory: {destination}")

    # Finish both writes before replacing either destination.
    with TemporaryDirectory(prefix=".datadoctor-", dir=output_dir) as temporary:
        staged_paths = (
            Path(temporary) / html_path.name,
            Path(temporary) / json_path.name,
        )
        for staged, content in zip(staged_paths, contents, strict=True):
            staged.write_text(content, encoding="utf-8", newline="\n")
        staged_paths[0].replace(html_path)
        staged_paths[1].replace(json_path)
    return html_path, json_path

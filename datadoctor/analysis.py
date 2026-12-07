"""Compute descriptive profiles for a table without modifying its input."""

from itertools import combinations
from math import isfinite

import numpy as np
import pandas as pd
from pandas.api.types import infer_dtype

from datadoctor.models import (
    AnalysisResult,
    ColumnKind,
    ColumnProfile,
    Correlation,
    DuplicateRows,
    IQRResult,
    MissingValues,
    NumericStatistics,
)
from datadoctor.recommendations import build_recommendations


def _missing(count: int, size: int) -> MissingValues:
    return MissingValues(count, count / size if size else None)


def _kind(filled: pd.Series) -> ColumnKind:
    if filled.empty:
        return "empty"
    inferred = infer_dtype(filled, skipna=True)
    if inferred in {"integer", "floating", "mixed-integer-float", "decimal"}:
        return "numeric"
    if inferred == "boolean":
        return "boolean"
    if inferred in {"date", "datetime", "datetime64"}:
        return "datetime"
    return "text"


def _finite_float(value: float) -> float | None:
    return float(value) if isfinite(value) else None


def _statistics(values: np.ndarray, nonfinite_count: int) -> NumericStatistics:
    size = int(values.size)
    if not size:
        return NumericStatistics(
            finite_count=0,
            nonfinite_count=nonfinite_count,
            minimum=None,
            maximum=None,
            total=None,
            mean=None,
            median=None,
            sample_std=None,
            q1=None,
            q3=None,
        )

    with np.errstate(over="ignore", invalid="ignore"):
        q1, median, q3 = np.quantile(values, [0.25, 0.5, 0.75], method="linear")
        # Scaling avoids intermediate overflow in the mean and standard deviation.
        scale = float(np.max(np.abs(values))) or 1.0
        scaled = values / scale
        sample_std = _finite_float(np.std(scaled, ddof=1) * scale) if size > 1 else None
        return NumericStatistics(
            finite_count=size,
            nonfinite_count=nonfinite_count,
            minimum=float(values.min()),
            maximum=float(values.max()),
            total=_finite_float(np.sum(values)),
            mean=_finite_float(np.mean(scaled) * scale),
            median=_finite_float(median),
            sample_std=sample_std,
            q1=_finite_float(q1),
            q3=_finite_float(q3),
        )


def _iqr(values: np.ndarray, statistics: NumericStatistics) -> IQRResult:
    q1, q3 = statistics.q1, statistics.q3
    width = _finite_float(q3 - q1) if q1 is not None and q3 is not None else None
    if values.size < 4:
        return IQRResult(width, None, None, None, "insufficient_observations")
    if width == 0:
        return IQRResult(width, None, None, None, "zero_iqr")
    if width is None or q1 is None or q3 is None:
        return IQRResult(None, None, None, None, "arithmetic_overflow")
    lower = _finite_float(q1 - 1.5 * width)
    upper = _finite_float(q3 + 1.5 * width)
    if lower is None or upper is None:
        return IQRResult(width, None, None, None, "arithmetic_overflow")
    count = int(np.count_nonzero((values < lower) | (values > upper)))
    return IQRResult(width, lower, upper, count)


def _correlation(left: str, right: str, x: np.ndarray, y: np.ndarray) -> Correlation:
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    size = int(x.size)
    if size < 3:
        return Correlation(left, right, size, None, "insufficient_observations")
    if np.all(x == x[0]) or np.all(y == y[0]):
        return Correlation(left, right, size, None, "constant_input")
    x = x / np.max(np.abs(x))
    y = y / np.max(np.abs(y))
    with np.errstate(invalid="ignore", divide="ignore"):
        coefficient = _finite_float(np.corrcoef(x, y)[0, 1])
    reason = "arithmetic_overflow" if coefficient is None else None
    return Correlation(left, right, size, coefficient, reason)


def analyze(data: pd.DataFrame) -> AnalysisResult:
    """Analyze a DataDoctor table whose columns have unique string names."""
    row_count, column_count = data.shape
    if not data.columns.is_unique or any(
        not isinstance(name, str) or not name.strip() for name in data.columns
    ):
        raise ValueError("Analysis requires unique, nonempty string column names.")

    columns = []
    numeric_columns = {}
    for name, series in data.items():
        filled = series.dropna()
        kind = _kind(filled)
        statistics = outliers = None
        if kind == "numeric":
            values = series.to_numpy(dtype=np.float64, na_value=np.nan)
            numeric_columns[name] = values
            finite = values[np.isfinite(values)]
            statistics = _statistics(finite, len(filled) - finite.size)
            outliers = _iqr(finite, statistics)
        columns.append(
            ColumnProfile(
                name=name,
                kind=kind,
                missing=_missing(row_count - len(filled), row_count),
                filled_count=len(filled),
                unique_count=int(filled.nunique()),
                numeric=statistics,
                outliers=outliers,
            )
        )

    duplicates = DuplicateRows(0, 0)
    if row_count and column_count:
        # Use one missing sentinel so that None, NaN and NA compare alike.
        normalized = data.mask(data.isna(), pd.NA)
        duplicates = DuplicateRows(
            rows_in_groups=int(normalized.duplicated(keep=False).sum()),
            repeated_rows=int(normalized.duplicated().sum()),
        )
    correlations = [
        _correlation(left, right, numeric_columns[left], numeric_columns[right])
        for left, right in combinations(numeric_columns, 2)
    ]
    cell_count = row_count * column_count
    return AnalysisResult(
        row_count=row_count,
        column_count=column_count,
        cell_count=cell_count,
        missing=_missing(sum(column.missing.count for column in columns), cell_count),
        duplicates=duplicates,
        columns=columns,
        correlations=correlations,
        recommendations=build_recommendations(columns, duplicates),
    )

import json
from datetime import datetime
from math import sqrt
from pathlib import Path

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from datadoctor.analysis import analyze
from datadoctor.loading import load_table


def test_numeric_statistics_use_finite_values_and_sample_std() -> None:
    data = pd.DataFrame({"amount": [1, 2, 3, 4, None, float("inf"), -float("inf")]})
    original = data.copy(deep=True)

    result = analyze(data)
    column = result.columns[0]
    stats = column.numeric

    assert (result.row_count, result.column_count, result.cell_count) == (7, 1, 7)
    assert result.missing.count == column.missing.count == 1
    assert result.missing.fraction == column.missing.fraction == pytest.approx(1 / 7)
    assert column.kind == "numeric"
    assert column.filled_count == column.unique_count == 6
    assert stats.finite_count == 4
    assert stats.nonfinite_count == 2
    assert (stats.minimum, stats.maximum, stats.total) == (1, 4, 10)
    assert stats.mean == stats.median == 2.5
    # Sum of squared deviations from 2.5 is 5, with n - 1 = 3.
    assert stats.sample_std == pytest.approx(sqrt(5 / 3))
    assert (stats.q1, stats.q3) == (1.75, 3.25)
    assert_frame_equal(data, original)
    assert json.loads(json.dumps(result.to_dict(), allow_nan=False)) == result.to_dict()
    assert result.schema_version == 1


def test_iqr_counts_values_strictly_outside_both_fences() -> None:
    data = pd.DataFrame({"amount": [-4, -3, 0, 0, 1, 2, 2, 5, 6]})

    outliers = analyze(data).columns[0].outliers

    assert (outliers.iqr, outliers.lower_bound, outliers.upper_bound) == (2, -3, 5)
    assert outliers.candidate_count == 2
    assert outliers.reason is None


def test_types_and_duplicates_use_complete_rows_and_equivalent_missing_values():
    data = pd.DataFrame(
        {
            "mixed": [1, 1, 1, "1", "NA"],
            "note": pd.Series([None, pd.NA, float("nan"), None, "NA"], dtype=object),
            "approved": [True] * 5,
            "date": [datetime(2026, 1, 1)] * 5,
            "empty": [None] * 5,
        }
    )

    result = analyze(data)

    assert [column.kind for column in result.columns] == [
        "text",
        "text",
        "boolean",
        "datetime",
        "empty",
    ]
    assert result.columns[0].numeric is None
    assert result.columns[1].unique_count == 1
    assert result.columns[4].missing.fraction == 1
    assert result.missing.count == 9
    assert result.duplicates.rows_in_groups == 3
    assert result.duplicates.repeated_rows == 2


def test_pearson_uses_pairwise_finite_rows_and_handles_constant_overlap() -> None:
    data = pd.DataFrame(
        {
            "x": [1, 2, 3, None, 10, None],
            "ascending": [2, 4, 6, 8, float("inf"), None],
            "descending": [6, 4, 2, 0, None, None],
            "constant_on_overlap": [9, 9, 9, 7, 9, 8],
            "sparse": [1, None, None, None, 2, None],
        }
    )

    correlations = {(c.left, c.right): c for c in analyze(data).correlations}

    for name, expected in [("ascending", 1), ("descending", -1)]:
        pair = correlations["x", name]
        assert pair.pair_count == 3
        assert pair.coefficient == pytest.approx(expected)
        assert pair.reason is None
    constant = correlations["x", "constant_on_overlap"]
    assert constant.pair_count == 4
    assert constant.coefficient is None
    assert constant.reason == "constant_input"
    sparse = correlations["x", "sparse"]
    assert sparse.pair_count == 2
    assert sparse.coefficient is None
    assert sparse.reason == "insufficient_observations"


@pytest.mark.parametrize(
    ("values", "finite_count", "reason"),
    [
        ([float("inf"), -float("inf")], 0, "insufficient_observations"),
        ([2, None], 1, "insufficient_observations"),
        ([1, 2, 50], 3, "insufficient_observations"),
        ([3, 3, 3, 3, 3, 100], 6, "zero_iqr"),
    ],
)
def test_iqr_skips_inapplicable_samples(values, finite_count, reason) -> None:
    result = analyze(pd.DataFrame({"x": values}))
    column = result.columns[0]

    assert column.numeric.finite_count == finite_count
    if finite_count <= 1:
        assert column.numeric.sample_std is None
    if finite_count == 0:
        assert column.numeric.mean is None
    assert column.outliers.reason == reason
    assert column.outliers.candidate_count is None
    assert column.outliers.lower_bound is None
    assert column.outliers.upper_bound is None
    json.dumps(result.to_dict(), allow_nan=False)


@pytest.mark.parametrize(
    "data", [pd.DataFrame(columns=["x", "y"]), pd.DataFrame(index=[0, 1])]
)
def test_empty_tables_have_undefined_missing_fraction(data: pd.DataFrame) -> None:
    result = analyze(data)

    assert (result.row_count, result.column_count) == data.shape
    assert result.cell_count == result.missing.count == 0
    assert result.missing.fraction is None
    assert result.duplicates.rows_in_groups == result.duplicates.repeated_rows == 0
    assert all(column.kind == "empty" for column in result.columns)
    assert all(column.missing.fraction is None for column in result.columns)
    assert result.correlations == result.recommendations == []


def test_overflow_does_not_leak_nonstandard_json_numbers() -> None:
    result = analyze(pd.DataFrame({"x": [1e308] * 4}))

    assert result.columns[0].numeric.total is None
    assert result.columns[0].numeric.mean == 1e308
    json.dumps(result.to_dict(), allow_nan=False)


def test_demo_matches_fixed_expectations() -> None:
    demo_path = Path(__file__).resolve().parents[2] / "data" / "demo.csv"
    loaded = load_table(demo_path).data
    result = analyze(loaded)
    columns = {column.name: column for column in result.columns}
    correlations = {(c.left, c.right): c for c in result.correlations}

    # Fixed values from data/demo.md, independent of the analysis implementation.
    assert (result.row_count, result.column_count, result.cell_count) == (13, 7, 91)
    assert (columns["order_id"].kind, columns["order_id"].unique_count) == ("text", 12)
    assert result.missing.count == 3
    assert result.missing.fraction == pytest.approx(3 / 91)
    assert columns["discount_code"].missing.count == 2
    assert columns["status"].missing.count == 1
    assert loaded["discount_code"].eq("NA").sum() == 7
    assert result.duplicates.rows_in_groups == 2
    assert result.duplicates.repeated_rows == 1
    assert columns["order_value"].numeric.total == 3020

    for name, q1, q3, iqr, lower, upper, candidate in [
        ("units", 4, 9, 5, -3.5, 16.5, 80),
        ("order_value", 80, 180, 100, -70, 330, 1600),
    ]:
        stats = columns[name].numeric
        outliers = columns[name].outliers
        assert (stats.q1, stats.q3) == (q1, q3)
        assert (outliers.iqr, outliers.lower_bound, outliers.upper_bound) == (
            iqr,
            lower,
            upper,
        )
        assert outliers.candidate_count == 1
        outside = ~loaded[name].between(lower, upper)
        assert loaded.loc[outside, name].tolist() == [candidate]

    price = columns["unit_price"]
    assert price.numeric.q1 == price.numeric.q3 == 20
    assert price.outliers.iqr == 0
    assert price.outliers.reason == "zero_iqr"
    assert price.outliers.candidate_count is None
    pair = correlations["units", "order_value"]
    assert pair.pair_count == 13
    assert pair.coefficient == pytest.approx(1)
    for pair in [
        correlations["units", "unit_price"],
        correlations["unit_price", "order_value"],
    ]:
        assert pair.pair_count == 13
        assert pair.coefficient is None
        assert pair.reason == "constant_input"

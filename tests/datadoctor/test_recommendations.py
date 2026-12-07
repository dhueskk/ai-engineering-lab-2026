import pandas as pd

from datadoctor.analysis import analyze


def test_recommendations_explain_measured_findings() -> None:
    data = pd.DataFrame(
        {
            "value": [1, 2, 3, 4, 100, 1, float("inf")],
            "note": ["a", None, "b", "c", "d", "a", "e"],
        }
    )

    result = analyze(data)
    by_code = {item.code: item for item in result.recommendations}

    assert set(by_code) == {
        "missing_values",
        "nonfinite_values",
        "potential_outliers",
        "duplicate_rows",
    }
    assert by_code["missing_values"].column == "note"
    assert by_code["missing_values"].observation == "Missing value count is 1."
    assert by_code["nonfinite_values"].column == "value"
    outliers = by_code["potential_outliers"]
    assert outliers.column == "value"
    assert "outside the IQR fences" in outliers.observation
    assert "Review context" in outliers.action
    duplicates = by_code["duplicate_rows"]
    assert duplicates.column is None
    assert "2 rows" in duplicates.observation
    assert "repeat count is 1" in duplicates.observation


def test_strong_correlation_alone_does_not_produce_quality_recommendations() -> None:
    result = analyze(pd.DataFrame({"x": [1, 2, 3, 4], "y": [8, 6, 4, 2]}))

    assert result.correlations[0].coefficient is not None
    assert result.recommendations == []

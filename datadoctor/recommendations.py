"""Generate review suggestions from measured properties of a table."""

from datadoctor.models import ColumnProfile, DuplicateRows, Recommendation


def build_recommendations(
    columns: list[ColumnProfile], duplicates: DuplicateRows
) -> list[Recommendation]:
    recommendations = []
    for column in columns:
        if column.missing.count:
            recommendations.append(
                Recommendation(
                    code="missing_values",
                    column=column.name,
                    observation=f"Missing value count is {column.missing.count}.",
                    action="Check the source and whether this field may be left blank.",
                )
            )
        if column.numeric is not None and column.numeric.nonfinite_count:
            recommendations.append(
                Recommendation(
                    code="nonfinite_values",
                    column=column.name,
                    observation=(
                        f"Infinite value count is {column.numeric.nonfinite_count}."
                    ),
                    action="Check their origin and decide whether infinity is expected.",
                )
            )
        if column.outliers is not None and column.outliers.candidate_count:
            recommendations.append(
                Recommendation(
                    code="potential_outliers",
                    column=column.name,
                    observation=(
                        "Count of values outside the IQR fences is "
                        f"{column.outliers.candidate_count}."
                    ),
                    action="Review context, units and source before making any changes.",
                )
            )
    if duplicates.repeated_rows:
        recommendations.append(
            Recommendation(
                code="duplicate_rows",
                column=None,
                observation=(
                    f"{duplicates.rows_in_groups} rows belong to duplicate groups. "
                    f"The repeat count is {duplicates.repeated_rows}."
                ),
                action="Check whether repeated rows represent separate valid events.",
            )
        )
    return recommendations

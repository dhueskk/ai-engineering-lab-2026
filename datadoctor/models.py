"""Versioned, JSON-compatible result of a DataDoctor analysis."""

from dataclasses import asdict, dataclass
from typing import Literal

ColumnKind = Literal["numeric", "boolean", "datetime", "text", "empty"]


@dataclass(frozen=True)
class MissingValues:
    count: int
    fraction: float | None


@dataclass(frozen=True)
class DuplicateRows:
    rows_in_groups: int
    repeated_rows: int


@dataclass(frozen=True)
class NumericStatistics:
    finite_count: int
    nonfinite_count: int
    minimum: float | None
    maximum: float | None
    total: float | None
    mean: float | None
    median: float | None
    sample_std: float | None
    q1: float | None
    q3: float | None


@dataclass(frozen=True)
class IQRResult:
    iqr: float | None
    lower_bound: float | None
    upper_bound: float | None
    candidate_count: int | None
    reason: str | None = None


@dataclass(frozen=True)
class ColumnProfile:
    name: str
    kind: ColumnKind
    missing: MissingValues
    filled_count: int
    unique_count: int
    numeric: NumericStatistics | None = None
    outliers: IQRResult | None = None


@dataclass(frozen=True)
class Correlation:
    left: str
    right: str
    pair_count: int
    coefficient: float | None
    reason: str | None = None


@dataclass(frozen=True)
class Recommendation:
    code: str
    column: str | None
    observation: str
    action: str


@dataclass(frozen=True)
class AnalysisResult:
    row_count: int
    column_count: int
    cell_count: int
    missing: MissingValues
    duplicates: DuplicateRows
    columns: list[ColumnProfile]
    correlations: list[Correlation]
    recommendations: list[Recommendation]
    schema_version: Literal[1] = 1

    def to_dict(self) -> dict:
        """Return plain Python values suitable for strict JSON serialization."""
        return asdict(self)

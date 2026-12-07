"""Load CSV and XLSX tables without losing meaningful text values."""

import csv
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO, StringIO
from pathlib import Path
from typing import TextIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

INTEGER = re.compile(r"[+-]?[0-9]+")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
LEADING_ZERO = re.compile(r"[+-]?0[0-9]")


class DataLoadError(ValueError):
    """An input file could not be read as a DataDoctor table."""


_READ_ERRORS = (
    OSError,
    LookupError,
    csv.Error,
    BadZipFile,
    InvalidFileException,
    ParseError,
    ValueError,
)


@dataclass(frozen=True)
class LoadedTable:
    data: pd.DataFrame
    filename: str
    format: str
    sheet: str | None = None
    sheets: tuple[str, ...] = ()


def _headers(row: Iterable[object]) -> list[str]:
    names = [str(value).strip() if value is not None else "" for value in row]
    if not names or "" in names:
        raise DataLoadError("Header must contain a name for every column.")
    duplicates = [name for name, count in Counter(names).items() if count > 1]
    if duplicates:
        raise DataLoadError(f"Duplicate column names: {', '.join(duplicates)}.")
    return names


def _normalize(value: object) -> object:
    if value is None or isinstance(value, str) and not value.strip():
        return pd.NA
    return value


def _csv_column(values: pd.Series) -> pd.Series:
    tokens = [value.strip() for value in values.dropna()]
    if not tokens:
        return values
    lowered = [token.lower() for token in tokens]
    if set(lowered) <= {"true", "false"}:
        return values.map(
            lambda value: value.strip().lower() == "true", na_action="ignore"
        ).astype("boolean")
    if any(LEADING_ZERO.match(token) for token in tokens):
        return values.astype("string")
    if all(INTEGER.fullmatch(token) for token in tokens):
        integers = [int(token) for token in tokens]
        if all(-(2**63) <= number < 2**63 for number in integers):
            return pd.Series(
                pd.array(
                    [pd.NA if value is pd.NA else int(value) for value in values],
                    dtype="Int64",
                ),
                index=values.index,
            )
    elif all(NUMBER.fullmatch(token) for token in tokens):
        return values.map(float, na_action="ignore").astype("Float64")
    return values.astype("string")


def _read_csv(source: TextIO, filename: str, delimiter: str) -> LoadedTable:
    reader = csv.reader(source, delimiter=delimiter, strict=True)
    header = next(reader, None)
    if header is None:
        raise DataLoadError("CSV file is empty.")
    names = _headers(header)
    rows = []
    for row in reader:
        if not row:
            continue
        if len(row) != len(names):
            raise DataLoadError(
                f"CSV line {reader.line_num}: expected {len(names)} fields, "
                f"got {len(row)}."
            )
        rows.append([_normalize(value) for value in row])

    data = pd.DataFrame(rows, columns=names, dtype=object)
    for name in names:
        data[name] = _csv_column(data[name])
    return LoadedTable(data, filename, "csv")


def list_excel_sheets(content: bytes) -> tuple[str, ...]:
    """List worksheet choices for an uploaded workbook before reading its data."""
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, keep_links=False)
        try:
            return tuple(worksheet.title for worksheet in workbook.worksheets)
        finally:
            workbook.close()
    except _READ_ERRORS as error:
        raise DataLoadError(f"Cannot read Excel workbook: {error}") from error


def _read_xlsx(source: Path | BytesIO, filename: str, sheet: str | None) -> LoadedTable:
    workbook = load_workbook(source, read_only=True, data_only=True, keep_links=False)
    try:
        sheets = tuple(worksheet.title for worksheet in workbook.worksheets)
        if not sheets:
            raise DataLoadError("Excel workbook has no worksheets.")
        selected = sheets[0] if sheet is None else sheet
        if selected not in sheets:
            raise DataLoadError(
                f"Unknown Excel sheet {selected!r}. Available: {sheets}."
            )
        rows = workbook[selected].values
        header = next(rows, None)
        if header is None:
            raise DataLoadError(f"Excel sheet {selected!r} is empty.")
        names = _headers(header)
        values = [[_normalize(value) for value in row] for row in rows]
        data = pd.DataFrame(values, columns=names, dtype=object).convert_dtypes()
        return LoadedTable(data, filename, "xlsx", selected, sheets)
    finally:
        workbook.close()


def load_table(
    path: str | Path | bytes,
    *,
    filename: str | None = None,
    encoding: str = "utf-8-sig",
    delimiter: str = ",",
    sheet: str | None = None,
) -> LoadedTable:
    """Read from a file path or uploaded bytes with an accompanying filename."""
    if isinstance(path, bytes):
        if not filename:
            raise DataLoadError("A filename is required for an uploaded file.")
        name = Path(filename).name
    else:
        path = Path(path)
        name = path.name
    suffix = Path(name).suffix.lower()
    try:
        if suffix == ".csv":
            if sheet is not None:
                raise DataLoadError("Sheet selection is only supported for XLSX.")
            if len(delimiter) != 1 or delimiter in '\r\n\0"':
                raise DataLoadError("CSV delimiter must be one valid character.")
            if isinstance(path, bytes):
                with StringIO(path.decode(encoding), newline="") as source:
                    return _read_csv(source, name, delimiter)
            with path.open(encoding=encoding, newline="") as source:
                return _read_csv(source, name, delimiter)
        if suffix == ".xlsx":
            source = BytesIO(path) if isinstance(path, bytes) else path
            return _read_xlsx(source, name, sheet)
        raise DataLoadError(f"Unsupported file format: {suffix or '(no extension)'}.")
    except DataLoadError:
        raise
    except _READ_ERRORS as error:
        raise DataLoadError(f"Cannot read {name}: {error}") from error

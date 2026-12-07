from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook

from datadoctor.loading import DataLoadError, load_table


def test_csv_preserves_text_and_infers_only_uniform_columns(tmp_path: Path) -> None:
    source = tmp_path / "orders.CSV"
    source.write_text(
        "id;code;units;price;flag;mixed;description;date\n"
        '0001;NA;2;1.5;true;10;"товар; новый";2026-01-01\n'
        "0002;  ;3;2.5;false;прочее;товар;2026-01-02\n"
        "0003;;9007199254740993;;;;;\n"
        "0004;;;;;;;\n",
        encoding="cp1251",
    )

    result = load_table(source, encoding="cp1251", delimiter=";")
    data = result.data

    assert result.filename == "orders.CSV"
    assert result.format == "csv"
    assert result.sheet is None
    assert data["id"].tolist() == ["0001", "0002", "0003", "0004"]
    assert data.loc[0, "code"] == "NA"
    assert data["code"].isna().tolist() == [False, True, True, True]
    assert data["units"].dtype == pd.Int64Dtype()
    assert data.loc[2, "units"] == 9007199254740993
    assert pd.isna(data.loc[3, "units"])
    assert data.loc[:1, "price"].tolist() == [1.5, 2.5]
    assert data.loc[:1, "flag"].tolist() == [True, False]
    assert data.loc[:1, "mixed"].tolist() == ["10", "прочее"]
    assert data.loc[0, "description"] == "товар; новый"
    assert data.loc[0, "date"] == "2026-01-01"


def test_csv_accepts_bom_and_header_only(tmp_path: Path) -> None:
    source = tmp_path / "header.csv"
    source.write_text("id,quantity\n", encoding="utf-8-sig")

    data = load_table(source).data

    assert list(data.columns) == ["id", "quantity"]
    assert data.shape == (0, 2)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "empty"),
        ("\n", "Header"),
        ("id, \n1,2\n", "name for every column"),
        ("id, id \n1,2\n", "Duplicate column names"),
        ("id,amount\n1\n", "line 2: expected 2 fields, got 1"),
        ("id,amount\n1,2,3\n", "line 2: expected 2 fields, got 3"),
        ('id,amount\n1,"unterminated\n', "Cannot read"),
    ],
)
def test_csv_rejects_invalid_input(tmp_path: Path, content: str, message: str) -> None:
    source = tmp_path / "invalid.csv"
    source.write_text(content, encoding="utf-8")

    with pytest.raises(DataLoadError, match=message):
        load_table(source)


def test_csv_reports_invalid_read_options(tmp_path: Path) -> None:
    source = tmp_path / "orders.csv"
    source.write_bytes(b"id\n\xff\n")

    with pytest.raises(DataLoadError, match="Cannot read orders.csv"):
        load_table(source)
    with pytest.raises(DataLoadError, match="encoding"):
        load_table(source, encoding="no-such-encoding")
    with pytest.raises(DataLoadError, match="delimiter"):
        load_table(source, delimiter=";;")
    with pytest.raises(DataLoadError, match="only supported for XLSX"):
        load_table(source, sheet="Orders")


@pytest.fixture
def workbook_path(tmp_path: Path) -> Path:
    source = tmp_path / "orders.xlsx"
    workbook = Workbook()
    first = workbook.active
    first.title = "Overview"
    first.append(["note"])
    first.append(["source"])
    orders = workbook.create_sheet("Orders")
    orders.append(["id", "code", "units", "date", "mixed", "total"])
    orders.append(["0001", "NA", 2, datetime(2026, 1, 2), 10, "=C2*20"])
    orders.append(["0002", "  ", None, None, "pending", 40])
    workbook.save(source)
    workbook.close()
    return source


def test_xlsx_selects_first_or_named_sheet_and_preserves_types(
    workbook_path: Path,
) -> None:
    first = load_table(workbook_path)
    result = load_table(workbook_path, sheet="Orders")
    data = result.data

    assert first.sheet == "Overview"
    assert first.data["note"].tolist() == ["source"]
    assert result.sheets == ("Overview", "Orders")
    assert result.sheet == "Orders"
    assert result.format == "xlsx"
    assert data["id"].tolist() == ["0001", "0002"]
    assert data.loc[0, "code"] == "NA"
    assert pd.isna(data.loc[1, "code"])
    assert data.loc[0, "units"] == 2
    assert pd.isna(data.loc[1, "units"])
    assert data.loc[0, "date"] == pd.Timestamp("2026-01-02")
    assert data["mixed"].tolist() == [10, "pending"]
    assert pd.isna(data.loc[0, "total"])
    assert data.loc[1, "total"] == 40


def test_xlsx_rejects_unknown_sheet(workbook_path: Path) -> None:
    with pytest.raises(DataLoadError, match="Unknown Excel sheet.*Orders"):
        load_table(workbook_path, sheet="Missing")


@pytest.mark.parametrize(
    ("header", "message"),
    [
        (None, "empty"),
        (["id", None, "total"], "name for every column"),
        (["id", " id "], "Duplicate column names"),
    ],
)
def test_xlsx_rejects_invalid_headers(
    tmp_path: Path, header: list[str | None] | None, message: str
) -> None:
    source = tmp_path / "invalid.xlsx"
    workbook = Workbook()
    if header is not None:
        workbook.active.append(header)
    workbook.save(source)
    workbook.close()

    with pytest.raises(DataLoadError, match=message):
        load_table(source)


def test_xlsx_accepts_header_only(tmp_path: Path) -> None:
    source = tmp_path / "header.xlsx"
    workbook = Workbook()
    workbook.active.append(["id", "quantity"])
    workbook.save(source)
    workbook.close()

    assert load_table(source).data.shape == (0, 2)


def test_rejects_corrupt_missing_and_unsupported_files(tmp_path: Path) -> None:
    source = tmp_path / "broken.xlsx"
    source.write_bytes(b"not an Excel file")

    with pytest.raises(DataLoadError, match="Cannot read broken.xlsx"):
        load_table(source)
    with pytest.raises(DataLoadError, match="Cannot read missing.csv"):
        load_table(tmp_path / "missing.csv")
    with pytest.raises(DataLoadError, match="Unsupported file format"):
        load_table(tmp_path / "orders.xls")

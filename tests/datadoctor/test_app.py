import json
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[2] / "app.py"


def test_demo_dashboard_has_charts_downloads_and_session_state() -> None:
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception
    assert app.file_uploader[0].label == "Файл CSV или XLSX"
    assert not app.tabs

    app.button(key="load_demo").click().run()

    assert not app.exception
    assert [tab.label for tab in app.tabs] == [
        "Обзор",
        "Качество данных",
        "Статистика",
        "Корреляции",
        "Рекомендации",
        "Экспорт",
    ]
    dashboard = app.session_state["dashboard"]
    assert dashboard.table.filename == "demo.csv"
    report = json.loads(dashboard.json)
    assert (report["row_count"], report["missing"]["count"]) == (13, 3)
    assert dashboard.html.startswith("<!doctype html>")
    assert len(app.get("plotly_chart")) == 4
    assert len(app.get("download_button")) == 2

    app.selectbox(key="distribution_column").set_value("order_value").run()

    assert not app.exception
    assert app.session_state["dashboard"] is dashboard
    assert len(app.get("plotly_chart")) == 4


def test_uploaded_csv_obeys_encoding_and_delimiter_and_handles_bad_header() -> None:
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    content = "id;название\n001;фонарь\n002;\n".encode("cp1251")
    app.file_uploader[0].set_value(("stock.csv", content, "text/csv")).run()
    app.text_input[0].set_value("cp1251")
    app.selectbox[0].set_value("Точка с запятой")
    app.button[0].click().run()

    assert not app.exception and not app.error
    table = app.session_state["dashboard"].table.data
    assert table["id"].tolist() == ["001", "002"]
    assert table.loc[0, "название"] == "фонарь"
    assert app.session_state["dashboard"].result.missing.count == 1

    app.file_uploader[0].set_value(("bad.csv", b"x;x\n1;2", "text/csv")).run()
    app.selectbox[0].set_value("Точка с запятой")
    app.button[0].click().run()

    assert not app.exception
    assert "Не удалось проанализировать файл" in app.error[0].value
    assert not app.tabs


def test_uploaded_xlsx_lists_sheets_and_handles_header_only_sheet() -> None:
    workbook = Workbook()
    workbook.active.title = "Сводка"
    workbook.create_sheet("Пустая таблица").append(["товар", "цена"])
    with BytesIO() as content:
        workbook.save(content)
        payload = content.getvalue()
    workbook.close()
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.file_uploader[0].set_value(
        ("stock.xlsx", payload, "application/octet-stream")
    ).run()

    assert not app.exception
    assert app.selectbox[0].options == ["Сводка", "Пустая таблица"]
    app.selectbox[0].set_value("Пустая таблица")
    app.button[0].click().run()

    assert not app.exception and not app.error
    assert app.session_state["dashboard"].table.sheet == "Пустая таблица"
    assert app.session_state["dashboard"].result.row_count == 0
    assert not app.get("plotly_chart")
    assert len(app.get("download_button")) == 2


def test_broken_workbook_shows_error_without_crashing_app() -> None:
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.file_uploader[0].set_value(
        ("bad.xlsx", b"broken", "application/octet-stream")
    ).run()

    assert not app.exception
    assert "Не удалось открыть книгу Excel" in app.error[0].value
    assert app.button[0].proto.disabled
    assert not app.tabs

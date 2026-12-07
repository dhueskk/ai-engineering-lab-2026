"""Russian-language dashboard for interactive DataDoctor analysis."""

from dataclasses import dataclass
from hashlib import sha256
from html import escape
from importlib.resources import as_file, files
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from datadoctor.analysis import analyze
from datadoctor.loading import DataLoadError, LoadedTable, list_excel_sheets, load_table
from datadoctor.models import AnalysisResult, ColumnProfile
from datadoctor.reports import render_html, render_json

ROOT = Path(__file__).resolve().parent
INK, PAPER, PURPLE, PINK, LIME = "#181818", "#FFFCF2", "#C4B5FD", "#F9A8D4", "#BEF264"
KINDS = {
    "numeric": "Числовой",
    "boolean": "Логический",
    "datetime": "Дата и время",
    "text": "Текстовый",
    "empty": "Пустой",
}
REASONS = {
    "insufficient_observations": "Недостаточно наблюдений",
    "zero_iqr": "Нулевой межквартильный размах",
    "constant_input": "Один из признаков постоянен на совместных строках",
    "arithmetic_overflow": "Значение вне числового диапазона",
}
DELIMITERS = {
    "Запятая": ",",
    "Точка с запятой": ";",
    "Табуляция": "\t",
    "Вертикальная черта": "|",
}


@dataclass(frozen=True)
class Dashboard:
    table: LoadedTable
    result: AnalysisResult
    html: str
    json: str


def _analyze(source: Path | bytes, **options: str | None) -> None:
    st.session_state.pop("dashboard", None)
    st.session_state.pop("distribution_column", None)
    try:
        table = load_table(source, **options)
        result = analyze(table.data)
        st.session_state.dashboard = Dashboard(
            table, result, render_html(result, table), render_json(result, table)
        )
    except (OSError, ValueError) as error:
        st.error("Не удалось проанализировать файл. Проверьте формат и параметры.")
        st.text(str(error))


def _intake() -> None:
    upload_col, demo_col = st.columns([1.65, 1])
    with upload_col.container(key="upload_panel"):
        st.subheader("Загрузить таблицу")
        upload = st.file_uploader(
            "Файл CSV или XLSX", type=["csv", "xlsx"], key="source"
        )
        if upload is not None:
            content = upload.getvalue()
            options: dict[str, str | None] = {"filename": upload.name}
            valid = True
            if Path(upload.name).suffix.lower() == ".xlsx":
                cache_key = sha256(content).hexdigest()
                cache = st.session_state.get("sheet_options")
                if cache is None or cache[0] != cache_key:
                    try:
                        sheets = list_excel_sheets(content)
                        if not sheets:
                            raise DataLoadError("В книге нет листов с таблицами.")
                        cache = (cache_key, sheets, None)
                    except DataLoadError as error:
                        cache = (cache_key, (), str(error))
                    st.session_state.sheet_options = cache
                if cache[2] is not None:
                    st.error("Не удалось открыть книгу Excel.")
                    st.text(cache[2])
                    valid = False
                else:
                    options["sheet"] = st.selectbox("Лист Excel", cache[1])
            else:
                encoding, delimiter = st.columns(2)
                options["encoding"] = encoding.text_input(
                    "Кодировка CSV",
                    value="utf-8-sig",
                    help="Например, utf-8-sig или cp1251.",
                )
                choice = delimiter.selectbox("Разделитель CSV", list(DELIMITERS))
                options["delimiter"] = DELIMITERS[choice]
            if st.button("Проанализировать", disabled=not valid, width="stretch"):
                _analyze(content, **options)
    with demo_col.container(key="demo_panel"):
        st.subheader("Демонстрационный набор")
        st.write("13 вымышленных заказов интернет-магазина с пропусками и повтором.")
        if st.button("Попробовать на демоданных", key="load_demo", width="stretch"):
            _analyze(ROOT / "data" / "demo.csv")


def _chart(fig: go.Figure, *, height: int = 340) -> None:
    fig.update_layout(
        template="simple_white",
        paper_bgcolor=PAPER,
        plot_bgcolor=PAPER,
        font_color=INK,
        margin=dict(l=16, r=20, t=22, b=22),
        height=height,
    )
    st.plotly_chart(
        fig,
        theme=None,
        width="stretch",
        config={"displaylogo": False, "responsive": True},
    )


def _frame(rows: list[dict]) -> None:
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _overview(result: AnalysisResult) -> None:
    cards = [
        ("Строки", result.row_count),
        ("Столбцы", result.column_count),
        ("Ячейки", result.cell_count),
        ("Пропуски", result.missing.count),
        ("Повторные строки", result.duplicates.repeated_rows),
    ]
    cards_html = "".join(
        f'<div class="dd-metric"><strong>{number}</strong><span>{label}</span></div>'
        for label, number in cards
    )
    st.html(f'<div class="dd-metrics">{cards_html}</div>')
    if not result.row_count:
        st.info("В таблице есть заголовки, но нет строк для расчётов.")
    elif result.missing.fraction is not None:
        st.caption(f"Доля пропусков во всей таблице: {result.missing.fraction:.2%}.")
    if result.columns:
        st.subheader("Профиль столбцов")
        _frame(
            [
                {
                    "Столбец": col.name,
                    "Тип": KINDS[col.kind],
                    "Заполнено": col.filled_count,
                    "Уникальных": col.unique_count,
                    "Пропусков": col.missing.count,
                }
                for col in result.columns
            ]
        )


def _quality(result: AnalysisResult) -> None:
    st.subheader("Пропущенные значения")
    st.caption("Доля пропусков показывает, какая часть строк столбца не заполнена.")
    by_missing = sorted(
        (col for col in result.columns if col.missing.fraction is not None),
        key=lambda col: col.missing.count,
    )
    if by_missing:
        fig = go.Figure(
            go.Bar(
                x=[col.missing.count for col in by_missing],
                y=[escape(col.name) for col in by_missing],
                customdata=[col.missing.fraction for col in by_missing],
                orientation="h",
                marker=dict(color=PURPLE, line=dict(color=INK, width=1.5)),
                hovertemplate="%{y}: %{x} пропусков (%{customdata:.1%})<extra></extra>",
            )
        )
        fig.update_yaxes(automargin=True, type="category")
        fig.update_xaxes(title="Количество пропусков", rangemode="tozero")
        _chart(fig, height=min(700, max(260, len(by_missing) * 29 + 75)))
    else:
        st.info("Для диаграммы пропусков нужны строки и столбцы.")

    st.subheader("Дубликаты")
    st.write(
        f"Строки в группах совпадений: **{result.duplicates.rows_in_groups}**. "
        f"Повторы сверх первого экземпляра: **{result.duplicates.repeated_rows}**."
    )
    st.caption(
        "Сравниваются полные строки. Три одинаковые строки дают три совпадения и два повтора."
    )
    st.subheader("Потенциальные выбросы")
    st.caption(
        "IQR — расстояние между 25-м и 75-м процентилями. DataDoctor отмечает значения "
        "за границами Q1 − 1,5 × IQR и Q3 + 1,5 × IQR. Редкое значение может быть корректным."
    )
    outliers = [
        {
            "Столбец": col.name,
            "IQR": iqr.iqr,
            "Нижняя граница": iqr.lower_bound,
            "Верхняя граница": iqr.upper_bound,
            "Кандидатов": iqr.candidate_count,
            "Статус": REASONS.get(iqr.reason, "Рассчитано"),
        }
        for col in result.columns
        if (iqr := col.outliers) is not None
    ]
    if outliers:
        _frame(outliers)
    else:
        st.info("В таблице нет числовых столбцов для расчёта IQR.")


def _statistics(dashboard: Dashboard) -> None:
    st.subheader("Описательная статистика")
    st.caption(
        "Медиана делит упорядоченные значения пополам. Стандартное отклонение "
        "показывает разброс и требует хотя бы двух конечных значений."
    )
    numeric = {col.name: col.numeric for col in dashboard.result.columns if col.numeric}
    if not numeric:
        st.info("В таблице нет числовых столбцов.")
        return
    _frame(
        [
            {
                "Столбец": name,
                "Конечных": stats.finite_count,
                "Бесконечных": stats.nonfinite_count,
                "Минимум": stats.minimum,
                "Максимум": stats.maximum,
                "Сумма": stats.total,
                "Среднее": stats.mean,
                "Медиана": stats.median,
                "Ст. отклонение": stats.sample_std,
                "Q1": stats.q1,
                "Q3": stats.q3,
            }
            for name, stats in numeric.items()
        ]
    )
    st.subheader("Распределение")
    name = st.selectbox("Числовой столбец", list(numeric), key="distribution_column")
    stats = numeric[name]
    if not stats.finite_count:
        st.info("В столбце нет конечных значений для графика.")
        return
    values = dashboard.table.data[name].to_numpy(dtype=np.float64, na_value=np.nan)
    finite = values[np.isfinite(values)]
    histogram = go.Figure(
        go.Histogram(
            x=finite,
            marker=dict(color=PURPLE, line=dict(color=INK, width=1)),
            hovertemplate="Интервал: %{x}<br>Значений: %{y}<extra></extra>",
        )
    )
    histogram.update_xaxes(title=escape(name))
    histogram.update_yaxes(title="Частота")
    _chart(histogram)
    if any(value is None for value in (stats.q1, stats.median, stats.q3)):
        st.info("Квартили недоступны, поэтому ящик с усами не построен.")
        return
    box = go.Figure(
        go.Box(
            q1=[stats.q1],
            median=[stats.median],
            q3=[stats.q3],
            lowerfence=[stats.minimum],
            upperfence=[stats.maximum],
            orientation="h",
            line_color=INK,
            fillcolor=PINK,
            name=escape(name),
            boxpoints=False,
        )
    )
    _chart(box, height=160)
    st.caption(
        "Ящик показывает средние 50% конечных значений. Усы здесь отмечают минимум и максимум."
    )


def _correlations(result: AnalysisResult) -> None:
    st.subheader("Корреляции Пирсона")
    st.caption(
        "Коэффициент от −1 до +1 описывает линейную связь. Для расчёта нужны "
        "минимум три совместных наблюдения и разброс в обоих признаках. Связь не доказывает причинность."
    )
    if not result.correlations:
        st.info("Для тепловой карты нужны как минимум два числовых столбца.")
        return
    names = [col.name for col in result.columns if col.kind == "numeric"]
    index = {name: position for position, name in enumerate(names)}
    size = len(names)
    values = [[None] * size for _ in names]
    counts = [[None] * size for _ in names]
    for pair in result.correlations:
        left, right = index[pair.left], index[pair.right]
        values[left][right] = values[right][left] = pair.coefficient
        counts[left][right] = counts[right][left] = pair.pair_count
    labels = [escape(name) for name in names]
    fig = go.Figure(
        go.Heatmap(
            x=labels,
            y=labels,
            z=values,
            zmin=-1,
            zmax=1,
            customdata=counts,
            colorscale=[[0, PINK], [0.5, PAPER], [1, LIME]],
            colorbar=dict(title="r"),
            xgap=2,
            ygap=2,
            hoverongaps=False,
            hovertemplate="%{y} × %{x}<br>r = %{z:.3f}<br>Пар: %{customdata}<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", automargin=True)
    fig.update_xaxes(automargin=True)
    _chart(fig, height=min(680, max(315, size * 34 + 100)))
    _frame(
        [
            {
                "Признак A": item.left,
                "Признак B": item.right,
                "Пар": item.pair_count,
                "Коэффициент": item.coefficient,
                "Статус": REASONS.get(item.reason, "Рассчитано"),
            }
            for item in result.correlations
        ]
    )


def _recommendation_text(
    code: str, column: ColumnProfile | None, result: AnalysisResult
) -> str:
    if code == "missing_values":
        return f"Пропусков: {column.missing.count}. Уточните, можно ли оставлять поле пустым."
    if code == "nonfinite_values":
        return f"Бесконечных значений: {column.numeric.nonfinite_count}. Проверьте источник."
    if code == "potential_outliers":
        return (
            f"Значений за границами IQR: {column.outliers.candidate_count}. "
            "Проверьте единицы измерения, контекст и источник записи."
        )
    return (
        f"Повторов сверх первого экземпляра: {result.duplicates.repeated_rows}. "
        "Уточните, относятся ли одинаковые строки к разным событиям."
    )


def _dashboard(dashboard: Dashboard) -> None:
    with st.container(key="dashboard"):
        st.subheader("Результаты анализа")
        table, result = dashboard.table, dashboard.result
        st.text(
            f"{table.filename} · {table.sheet}"
            if table.sheet is not None
            else table.filename
        )
        overview, quality, stats, correlation, advice, export = st.tabs(
            [
                "Обзор",
                "Качество данных",
                "Статистика",
                "Корреляции",
                "Рекомендации",
                "Экспорт",
            ]
        )
        with overview:
            _overview(result)
        with quality:
            _quality(result)
        with stats:
            _statistics(dashboard)
        with correlation:
            _correlations(result)
        with advice:
            st.subheader("Что стоит проверить")
            columns = {col.name: col for col in result.columns}
            for item in result.recommendations:
                text = _recommendation_text(item.code, columns.get(item.column), result)
                st.html(
                    f"<p><strong>{escape(item.column or 'Таблица')}</strong> · {escape(text)}</p>"
                )
            if not result.recommendations:
                st.info("По рассчитанным показателям рекомендаций нет.")
        with export:
            st.subheader("Скачать отчёты")
            st.caption("В файлы входят сводные показатели без исходных строк.")
            html, json = st.columns(2)
            html.download_button(
                "Скачать HTML",
                dashboard.html.encode("utf-8"),
                "report.html",
                "text/html",
                on_click="ignore",
                width="stretch",
            )
            json.download_button(
                "Скачать JSON",
                dashboard.json.encode("utf-8"),
                "report.json",
                "application/json",
                on_click="ignore",
                width="stretch",
            )


def main() -> None:
    st.set_page_config(page_title="DataDoctor", layout="wide")
    with as_file(files("datadoctor").joinpath("dashboard.css")) as css_path:
        st.html(css_path)
    st.html("""
    <div class="dd-hero">
      <div>
        <h1>DataDoctor</h1>
        <p>Проверьте качество таблицы: найдите пропуски и повторы,
        изучите распределения и скачайте отчёт.</p>
      </div>
      <div class="dd-mark" aria-hidden="true"><i></i><i></i><i></i></div>
    </div>
    """)
    _intake()
    if dashboard := st.session_state.get("dashboard"):
        _dashboard(dashboard)


if __name__ == "__main__":
    main()

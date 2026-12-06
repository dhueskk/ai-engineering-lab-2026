import argparse
import json
from html import escape
from pathlib import Path

from src.studytrack import analyze, load_data


def render_report(result):
    bars = []

    for subject, score in result["subjects"].items():
        bars.append(
            f"<p>{escape(subject)}: {score}</p>"
            f'<div class="track">'
            f'<div class="bar" style="width:{score}%"></div>'
            f"</div>"
        )

    rows = []

    for student in result["students"]:
        status = "Зачёт" if student["passed"] else "Пересдача"
        color = "passed" if student["passed"] else "failed"

        rows.append(
            f"<tr>"
            f"<td>{escape(student['student_id'])}</td>"
            f"<td>{student['average']}</td>"
            f'<td class="{color}">{status}</td>'
            f"</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>StudyTrack</title>
<style>
body {{
    font-family: Arial, sans-serif;
    background: #f0f4f8;
    color: #172b4d;
    margin: 0;
}}
header {{
    background: #172b4d;
    color: white;
    padding: 30px;
}}
main {{
    max-width: 1000px;
    margin: auto;
    padding: 20px;
}}
section {{
    background: white;
    padding: 24px;
    margin-bottom: 20px;
    border-radius: 12px;
}}
.cards {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 12px;
}}
.card {{
    background: #edf4fa;
    padding: 20px;
    border-radius: 10px;
}}
.number {{
    font-size: 30px;
    font-weight: bold;
}}
.track {{
    background: #e2e8f0;
    border-radius: 6px;
    overflow: hidden;
}}
.bar {{
    height: 24px;
    background: #168b89;
}}
table {{
    width: 100%;
    border-collapse: collapse;
}}
th, td {{
    padding: 12px;
    text-align: left;
    border-bottom: 1px solid #ddd;
}}
.passed {{ color: #16803c; }}
.failed {{ color: #c0392b; }}
</style>
</head>
<body>
<header>
<h1>StudyTrack</h1>
<p>Автоматический анализ успеваемости студентов</p>
</header>
<main>
<section>
<h2>Общая статистика</h2>
<div class="cards">
<div class="card">
Студентов
<div class="number">{result["total_students"]}</div>
</div>
<div class="card">
Средний балл
<div class="number">{result["average_score"]}</div>
</div>
<div class="card">
Успешно сдали
<div class="number">{result["passed_students"]}</div>
</div>
<div class="card">
Пересдача
<div class="number">{result["retake_students"]}</div>
</div>
<div class="card">
Успеваемость
<div class="number">{result["pass_rate"]}%</div>
</div>
</div>
</section>
<section>
<h2>Средние баллы по дисциплинам</h2>
{"".join(bars)}
</section>
<section>
<h2>Результаты студентов</h2>
<table>
<thead>
<tr>
<th>Студент</th>
<th>Средний балл</th>
<th>Статус</th>
</tr>
</thead>
<tbody>
{"".join(rows)}
</tbody>
</table>
</section>
<section>
<h2>О проекте</h2>
<p>Отчёт автоматически сформирован программой StudyTrack.</p>
<p>Проходной балл: 60.</p>
<p>Используются демонстрационные учебные данные.</p>
</section>
</main>
</body>
</html>
"""


def generate_report(input_path, output_dir):
    records = load_data(input_path)
    result = analyze(records)

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    (output / "report.html").write_text(
        render_report(result),
        encoding="utf-8",
    )

    (output / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Processed records: {result['total_records']}")
    print(f"Students: {result['total_students']}")
    print(f"Average score: {result['average_score']}")
    print(f"Pass rate: {result['pass_rate']}%")
    print(f"HTML report: {output / 'report.html'}")
    print(f"JSON summary: {output / 'summary.json'}")

    return result


def main():
    parser = argparse.ArgumentParser(description="StudyTrack")
    parser.add_argument("--input", default="data/students.csv")
    parser.add_argument("--output", default="outputs")
    args = parser.parse_args()

    generate_report(args.input, args.output)


if __name__ == "__main__":
    main()

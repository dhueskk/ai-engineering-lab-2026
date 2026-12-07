import json
import subprocess
import sys
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[2]


def _run(*arguments: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *map(str, arguments)],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=30,
    )


def test_cli_accepts_csv_options_and_reports_issues_without_failing(
    tmp_path: Path,
) -> None:
    source = tmp_path / "orders.csv"
    source.write_text("id;code\n001;товар\n002;\n002;\n", encoding="cp1251")
    output = tmp_path / "nested" / "reports"
    run = _run(
        "-m",
        "datadoctor.cli",
        source,
        "--output-dir",
        output,
        "--encoding",
        "cp1251",
        "--delimiter",
        ";",
    )

    assert run.returncode == 0, run.stderr
    assert "3 rows, 2 columns" in run.stdout
    assert {path.name for path in output.iterdir()} == {"report.html", "report.json"}
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["missing"]["count"] == 2
    assert report["duplicates"]["repeated_rows"] == 1
    assert report["columns"][0]["kind"] == "text"


def test_cli_selects_an_excel_sheet_and_accepts_a_header_only_table(
    tmp_path: Path,
) -> None:
    source = tmp_path / "orders.xlsx"
    workbook = Workbook()
    workbook.active.append(["note"])
    workbook.active.append(["overview"])
    workbook.create_sheet("Orders").append(["id"])
    workbook.save(source)
    workbook.close()
    output = tmp_path / "reports"

    run = _run(
        "-m", "datadoctor.cli", source, "--output-dir", output, "--sheet", "Orders"
    )

    assert run.returncode == 0, run.stderr
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["source"]["sheet"] == "Orders"
    assert report["row_count"] == 0
    assert (output / "report.html").is_file()


def test_cli_requires_an_explicit_output_directory(tmp_path: Path) -> None:
    run = _run("-m", "datadoctor.cli", tmp_path / "orders.csv")

    assert run.returncode == 2
    assert "--output-dir" in run.stderr


def test_cli_reports_bad_input_without_creating_reports(tmp_path: Path) -> None:
    source = tmp_path / "bad.csv"
    source.write_text("id,id\n1,2\n", encoding="utf-8")
    output = tmp_path / "reports"

    run = _run("-m", "datadoctor.cli", source, "--output-dir", output)

    assert run.returncode != 0
    assert "Duplicate column names" in run.stderr
    assert not output.exists()


def test_cli_fails_when_a_required_output_cannot_be_created(tmp_path: Path) -> None:
    output = tmp_path / "reports"
    (output / "report.json").mkdir(parents=True)

    run = _run("-m", "datadoctor.cli", ROOT / "data/demo.csv", "--output-dir", output)

    assert run.returncode != 0
    assert "Report destination is a directory" in run.stderr
    assert "Reports written" not in run.stdout
    assert not (output / "report.html").exists()


def test_demo_verifier_checks_both_files_and_rejects_missing_or_modified_reports(
    tmp_path: Path,
) -> None:
    output = tmp_path / "reports"
    run = _run("-m", "datadoctor.cli", ROOT / "data/demo.csv", "--output-dir", output)
    assert run.returncode == 0, run.stderr

    verifier = ROOT / "scripts/check_demo_reports.py"
    verified = _run(verifier, output)
    assert verified.returncode == 0, verified.stderr

    html_path = output / "report.html"
    html = html_path.read_text(encoding="utf-8")
    html_path.write_text(
        html.replace('id="metric-rows">13', 'id="metric-rows">14'), encoding="utf-8"
    )
    modified = _run(verifier, output)
    assert modified.returncode != 0
    assert "metric-rows" in modified.stderr
    html_path.write_text(html, encoding="utf-8")

    json_path = output / "report.json"
    json_text = json_path.read_text(encoding="utf-8")
    modified_json = json.loads(json_text)
    modified_json["duplicates"]["repeated_rows"] = 2
    json_path.write_text(json.dumps(modified_json), encoding="utf-8")
    modified = _run(verifier, output)
    assert modified.returncode != 0
    assert "duplicates.repeated_rows" in modified.stderr
    json_path.write_text(json_text, encoding="utf-8")

    for path in (json_path, html_path):
        path.unlink()
        missing = _run(verifier, output)
        assert missing.returncode != 0
        assert path.name in missing.stderr
        if path == json_path:
            json_path.write_text(json_text, encoding="utf-8")

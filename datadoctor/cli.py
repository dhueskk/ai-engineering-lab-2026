"""Run DataDoctor without a browser."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from datadoctor.analysis import analyze
from datadoctor.loading import load_table
from datadoctor.reports import write_reports


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze a CSV or XLSX table.")
    parser.add_argument("input", type=Path, help="Input CSV or XLSX file.")
    parser.add_argument("--output-dir", required=True, type=Path, help="Report folder.")
    parser.add_argument("--encoding", default="utf-8-sig", help="CSV text encoding.")
    parser.add_argument("--delimiter", default=",", help="CSV delimiter.")
    parser.add_argument("--sheet", help="Excel worksheet name (default: first sheet).")
    args = parser.parse_args(argv)

    try:
        table = load_table(
            args.input,
            encoding=args.encoding,
            delimiter=args.delimiter,
            sheet=args.sheet,
        )
        result = analyze(table.data)
        html_path, json_path = write_reports(result, table, args.output_dir)
    except (OSError, ValueError) as error:
        print(f"DataDoctor error: {error}", file=sys.stderr)
        return 1

    print(
        f"Analyzed {table.filename}: {result.row_count} rows, "
        f"{result.column_count} columns."
    )
    print(f"Reports written: {html_path} and {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

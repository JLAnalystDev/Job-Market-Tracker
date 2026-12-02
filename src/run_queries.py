"""Run labelled analysis queries against the local SQLite database."""

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
DATABASE_PATH = ROOT_DIR / "Data" / "jobs.db"
QUERIES_PATH = ROOT_DIR / "SQL" / "analysis_queries.sql"
QUERY_MARKER = re.compile(r"(?m)^--\s*(Q\d+):\s*(.+?)\s*$")
MAX_CELL_WIDTH = 36


def load_queries(path: Path = QUERIES_PATH) -> list[tuple[str, str, str]]:
    contents = path.read_text(encoding="utf-8")
    markers = list(QUERY_MARKER.finditer(contents))
    if not markers:
        raise ValueError(f"{path} contains no labelled queries")

    queries = []
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(contents)
        statement = contents[marker.end() : end].strip()
        if not statement:
            raise ValueError(f"{marker.group(1)} has no SQL statement")
        queries.append((marker.group(1), marker.group(2), statement))
    return queries


def execute_queries(
    database_path: Path = DATABASE_PATH,
    queries_path: Path = QUERIES_PATH,
    only: set[str] | None = None,
) -> list[dict[str, Any]]:
    queries = load_queries(queries_path)
    if only is not None:
        known_ids = {query_id for query_id, _, _ in queries}
        unknown_ids = only - known_ids
        if unknown_ids:
            raise ValueError(f"Unknown query ID(s): {', '.join(sorted(unknown_ids))}")
        queries = [query for query in queries if query[0] in only]

    results = []
    with sqlite3.connect(database_path) as connection:
        for query_id, description, statement in queries:
            cursor = connection.execute(statement)
            results.append(
                {
                    "query_id": query_id,
                    "description": description,
                    "columns": [column[0] for column in cursor.description or ()],
                    "rows": cursor.fetchall(),
                }
            )
    return results


def _format_cell(value: Any) -> str:
    if value is None:
        text = "NULL"
    elif isinstance(value, float):
        text = f"{value:.2f}"
    else:
        text = str(value)
    if len(text) > MAX_CELL_WIDTH:
        return text[: MAX_CELL_WIDTH - 3] + "..."
    return text


def print_results(results: list[dict[str, Any]]) -> None:
    for result in results:
        print(f"\n{result['query_id']}: {result['description']}")
        columns = result["columns"]
        rows = result["rows"]
        if not columns:
            print("No result columns.")
            continue
        rendered_rows = [[_format_cell(value) for value in row] for row in rows]
        widths = [
            min(
                MAX_CELL_WIDTH,
                max(
                    len(column),
                    *(len(row[index]) for row in rendered_rows),
                ),
            )
            for index, column in enumerate(columns)
        ]
        header = " | ".join(
            column[:width].ljust(width) for column, width in zip(columns, widths)
        )
        separator = "-+-".join("-" * width for width in widths)
        print(header)
        print(separator)
        for row in rendered_rows:
            print(
                " | ".join(
                    value.ljust(width) for value, width in zip(row, widths)
                )
            )
        if not rows:
            print("(no rows)")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Run local Job Market Tracker analysis queries.")
    parser.add_argument(
        "--only",
        nargs="+",
        choices=[f"Q{number}" for number in range(1, 10)],
        help="Run only the selected query IDs; defaults to all queries.",
    )
    args = parser.parse_args()
    selected = set(args.only) if args.only else None
    print_results(execute_queries(only=selected))


if __name__ == "__main__":
    main()

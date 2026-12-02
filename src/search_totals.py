"""Shared CSV format helpers for collected and backfilled search totals."""

import csv
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any


SEARCH_TOTAL_FIELDS = [
    "collected_date",
    "term",
    "location",
    "total",
    "results_saved",
    "source",
]
LEGACY_SEARCH_TOTAL_FIELDS = SEARCH_TOTAL_FIELDS[:-1]


def ensure_search_totals_csv(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.stat().st_size == 0:
        with path.open("w", encoding="utf-8", newline="") as output_file:
            csv.writer(output_file).writerow(SEARCH_TOTAL_FIELDS)
        return

    with path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        headers = reader.fieldnames
        rows = list(reader)
    if not headers:
        raise ValueError(f"{path} has no search totals CSV header")
    if headers == SEARCH_TOTAL_FIELDS:
        return
    if frozenset(headers) not in {
        frozenset(SEARCH_TOTAL_FIELDS),
        frozenset(LEGACY_SEARCH_TOTAL_FIELDS),
    }:
        raise ValueError(f"{path} has unexpected search totals columns")

    temp_path: Path | None = None
    try:
        with NamedTemporaryFile(
            "w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as output_file:
            temp_path = Path(output_file.name)
            writer = csv.DictWriter(output_file, fieldnames=SEARCH_TOTAL_FIELDS)
            writer.writeheader()
            for row in rows:
                migrated = {field: row.get(field, "") for field in SEARCH_TOTAL_FIELDS}
                if "source" not in headers:
                    migrated["source"] = "run_log"
                writer.writerow(migrated)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def append_search_total_row(path: Path, row: dict[str, Any]) -> None:
    ensure_search_totals_csv(path)
    with path.open("a", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=SEARCH_TOTAL_FIELDS)
        writer.writerow({field: row.get(field, "") for field in SEARCH_TOTAL_FIELDS})

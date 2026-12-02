"""Append known historical JobStreet search totals to the local CSV."""

import csv
from pathlib import Path
from typing import Any

if __package__:
    from .search_totals import append_search_total_row, ensure_search_totals_csv
else:
    from search_totals import append_search_total_row, ensure_search_totals_csv


ROOT_DIR = Path(__file__).resolve().parents[1]
SEARCH_TOTALS_PATH = ROOT_DIR / "Data" / "search_totals.csv"

PH_TOTALS = {
    "2026-12-01": {
        "data analyst": 8448,
        "business analyst": 4346,
        "BI analyst": 2464,
        "reporting analyst": 3833,
        "data associate": 2121,
    },
    "2026-12-02": {
        "data analyst": 9002,
        "business analyst": 4669,
        "BI analyst": 2613,
        "reporting analyst": 4077,
        "data associate": 2278,
    },
}
CEBU_TOTALS = {
    "2026-12-02": {
        "data analyst": 270,
        "business analyst": 207,
        "BI analyst": 152,
        "reporting analyst": 221,
        "data associate": 124,
    },
}


def _row_key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    total = str(row.get("total") or "").strip()
    try:
        total = str(int(total)) if total else ""
    except ValueError:
        total = total.casefold()
    return (
        str(row.get("collected_date") or "").strip(),
        str(row.get("term") or "").strip().casefold(),
        str(row.get("location") or "").strip().casefold(),
        total,
    )


def _read_existing_keys(path: Path) -> set[tuple[str, str, str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        return {_row_key(row) for row in csv.DictReader(input_file)}


def run_backfill(path: Path = SEARCH_TOTALS_PATH) -> int:
    ensure_search_totals_csv(path)
    existing = _read_existing_keys(path)
    added = 0

    batches = (("ph", PH_TOTALS), ("cebu", CEBU_TOTALS))
    for location, totals_by_date in batches:
        for collected_date, term_totals in totals_by_date.items():
            for term, total in term_totals.items():
                row = {
                    "collected_date": collected_date,
                    "term": term,
                    "location": location,
                    "total": total,
                    "results_saved": "",
                    "source": "run_log",
                }
                key = _row_key(row)
                if key in existing:
                    continue
                append_search_total_row(path, row)
                existing.add(key)
                added += 1
    return added


def main() -> None:
    print(f"Backfilled {run_backfill()} search total rows.")


if __name__ == "__main__":
    main()

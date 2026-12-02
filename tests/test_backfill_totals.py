import csv

from src import backfill_totals


def _read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        return reader.fieldnames, list(reader)


def test_backfill_adds_all_known_totals_once(tmp_path):
    path = tmp_path / "Data" / "search_totals.csv"

    assert backfill_totals.run_backfill(path) == 15
    assert backfill_totals.run_backfill(path) == 0

    headers, rows = _read_rows(path)
    assert headers == [
        "collected_date",
        "term",
        "location",
        "total",
        "results_saved",
        "source",
    ]
    assert len(rows) == 15
    assert all(row["source"] == "run_log" for row in rows)
    assert all(row["results_saved"] == "" for row in rows)
    assert {
        (row["collected_date"], row["term"], row["location"], row["total"])
        for row in rows
    } >= {
        ("2026-12-01", "data analyst", "ph", "8448"),
        ("2026-12-02", "data analyst", "ph", "9002"),
        ("2026-12-02", "data analyst", "cebu", "270"),
    }


def test_backfill_migrates_legacy_header_and_skips_existing_row(tmp_path):
    path = tmp_path / "search_totals.csv"
    path.write_text(
        "collected_date,term,location,total,results_saved\n"
        "2026-12-01,data analyst,ph,8448,20\n",
        encoding="utf-8",
    )

    assert backfill_totals.run_backfill(path) == 14

    headers, rows = _read_rows(path)
    assert headers[-1] == "source"
    matching = [
        row
        for row in rows
        if row["collected_date"] == "2026-12-01"
        and row["term"] == "data analyst"
        and row["location"] == "ph"
        and row["total"] == "8448"
    ]
    assert len(matching) == 1
    assert matching[0]["source"] == "run_log"

"""Rebuild the local SQLite database from cleaned jobs and extracted skills."""

import csv
import math
import sqlite3
from pathlib import Path
from typing import Any

if __package__:
    from .search_totals import ensure_search_totals_csv
else:
    from search_totals import ensure_search_totals_csv


ROOT_DIR = Path(__file__).resolve().parents[1]
DATABASE_PATH = ROOT_DIR / "Data" / "jobs.db"
SCHEMA_PATH = ROOT_DIR / "SQL" / "schema.sql"
JOBS_CSV = ROOT_DIR / "Data" / "Clean" / "jobs_clean.csv"
JOB_SKILLS_CSV = ROOT_DIR / "Data" / "Clean" / "job_skills.csv"
SEARCH_TOTALS_CSV = ROOT_DIR / "Data" / "search_totals.csv"

JOB_COLUMN_MAP = {
    "jobId": "job_id",
    "title": "title",
    "title_clean": "title_clean",
    "company": "company",
    "location": "location_raw",
    "city": "city",
    "region": "region",
    "locationState": "location_state",
    "category": "category",
    "subCategory": "sub_category",
    "employmentType": "employment_type",
    "workArrangement": "work_arrangement",
    "salaryMin": "salary_min",
    "salaryMax": "salary_max",
    "salaryType": "salary_type",
    "salaryCurrency": "salary_currency",
    "salary_monthly_min": "salary_monthly_min",
    "salary_monthly_max": "salary_monthly_max",
    "has_salary": "has_salary",
    "salary_outlier": "salary_outlier",
    "postedDate": "posted_date",
    "scrapedAt": "scraped_at",
    "collected_date": "collected_date",
    "first_seen_date": "first_seen_date",
    "last_seen_date": "last_seen_date",
    "applicantCount": "applicant_count",
    "companyIndustry": "company_industry",
    "companySize": "company_size",
    "isRepost": "is_repost",
    "search_terms": "search_terms",
    "is_core_data_role": "is_core_data_role",
    "is_broad_analyst": "is_broad_analyst",
    "is_metro_cebu": "is_metro_cebu",
    "is_naga": "is_naga",
    "is_naga_bicol": "is_naga_bicol",
    "is_metro_manila": "is_metro_manila",
    "is_davao": "is_davao",
}

BOOLEAN_COLUMNS = {
    "has_salary",
    "salary_outlier",
    "is_repost",
    "is_core_data_role",
    "is_broad_analyst",
    "is_metro_cebu",
    "is_naga",
    "is_naga_bicol",
    "is_metro_manila",
    "is_davao",
}
REAL_COLUMNS = {
    "salary_min",
    "salary_max",
    "salary_monthly_min",
    "salary_monthly_max",
}


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if not reader.fieldnames:
            raise ValueError(f"{path} has no CSV header")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{path} contains duplicate column names")
        return reader.fieldnames, list(reader)


def _required_value(value: str | None, field: str, row_number: int) -> str:
    if value is None or not value.strip():
        raise ValueError(f"CSV row {row_number} has no {field}")
    return value.strip()


def _parse_value(value: str | None, column: str, row_number: int) -> Any:
    if column in BOOLEAN_COLUMNS and (value is None or not value.strip()):
        return 0
    if value is None or not value.strip():
        return None

    text = value.strip()
    if column in BOOLEAN_COLUMNS:
        normalized = text.casefold()
        if normalized in {"true", "1", "yes"}:
            return 1
        if normalized in {"false", "0", "no"}:
            return 0
        raise ValueError(f"CSV row {row_number} has invalid boolean in {column}")

    if column in REAL_COLUMNS:
        try:
            parsed = float(text)
        except ValueError as error:
            raise ValueError(
                f"CSV row {row_number} has invalid number in {column}"
            ) from error
        if not math.isfinite(parsed):
            raise ValueError(f"CSV row {row_number} has non-finite number in {column}")
        return parsed

    if column == "applicant_count":
        try:
            parsed_count = float(text)
        except ValueError as error:
            raise ValueError(
                f"CSV row {row_number} has invalid integer in {column}"
            ) from error
        if not math.isfinite(parsed_count) or not parsed_count.is_integer():
            raise ValueError(f"CSV row {row_number} has invalid integer in {column}")
        return int(parsed_count)

    return text


def _parse_count(
    value: str | None,
    column: str,
    row_number: int,
    *,
    optional: bool = False,
) -> int | None:
    if value is None or not value.strip():
        if optional:
            return None
        raise ValueError(f"CSV row {row_number} has no {column}")
    try:
        parsed = int(value.strip())
    except ValueError as error:
        raise ValueError(f"CSV row {row_number} has invalid integer in {column}") from error
    if parsed < 0:
        raise ValueError(f"CSV row {row_number} has negative integer in {column}")
    return parsed


def _reset_database(connection: sqlite3.Connection, schema: str) -> None:
    connection.executescript(
        """
        DROP TABLE IF EXISTS search_totals;
        DROP TABLE IF EXISTS job_skills;
        DROP TABLE IF EXISTS skills;
        DROP TABLE IF EXISTS jobs;
        """
    )
    connection.executescript(schema)


def load_data(
    database_path: Path = DATABASE_PATH,
    schema_path: Path = SCHEMA_PATH,
    jobs_path: Path = JOBS_CSV,
    job_skills_path: Path = JOB_SKILLS_CSV,
    search_totals_path: Path = SEARCH_TOTALS_CSV,
) -> dict[str, int]:
    schema = schema_path.read_text(encoding="utf-8")
    _, job_rows = _read_csv(jobs_path)
    _, skill_rows = _read_csv(job_skills_path)
    ensure_search_totals_csv(search_totals_path)
    _, search_total_rows = _read_csv(search_totals_path)

    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        _reset_database(connection, schema)

        db_columns = list(JOB_COLUMN_MAP.values())
        placeholders = ", ".join("?" for _ in db_columns)
        column_sql = ", ".join(db_columns)
        update_sql = ", ".join(
            f"{column} = excluded.{column}"
            for column in db_columns
            if column != "job_id"
        )
        upsert_job_sql = (
            f"INSERT INTO jobs ({column_sql}) VALUES ({placeholders}) "
            f"ON CONFLICT(job_id) DO UPDATE SET {update_sql}"
        )

        for row_number, row in enumerate(job_rows, start=2):
            job_id = _required_value(row.get("jobId"), "jobId", row_number)
            values = []
            for source_column, db_column in JOB_COLUMN_MAP.items():
                raw_value = job_id if source_column == "jobId" else row.get(source_column)
                values.append(_parse_value(raw_value, db_column, row_number))
            connection.execute(upsert_job_sql, values)

        for row_number, row in enumerate(skill_rows, start=2):
            job_id = _required_value(row.get("jobId"), "jobId", row_number)
            skill_name = _required_value(row.get("skill_name"), "skill_name", row_number)
            connection.execute(
                "INSERT INTO skills (skill_name) VALUES (?) "
                "ON CONFLICT(skill_name) DO NOTHING",
                (skill_name,),
            )
            skill_id = connection.execute(
                "SELECT skill_id FROM skills WHERE skill_name = ?",
                (skill_name,),
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO job_skills (job_id, skill_id) VALUES (?, ?) "
                "ON CONFLICT(job_id, skill_id) DO NOTHING",
                (job_id, skill_id),
            )

        for row_number, row in enumerate(search_total_rows, start=2):
            collected_date = _required_value(
                row.get("collected_date"),
                "collected_date",
                row_number,
            )
            term = _required_value(row.get("term"), "term", row_number)
            location = _required_value(row.get("location"), "location", row_number)
            total = _parse_count(
                row.get("total"),
                "total",
                row_number,
                optional=True,
            )
            results_saved = _parse_count(
                row.get("results_saved"),
                "results_saved",
                row_number,
                optional=True,
            )
            source = _required_value(row.get("source"), "source", row_number)
            connection.execute(
                """
                INSERT INTO search_totals
                    (collected_date, term, location, total, results_saved, source)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (collected_date, term, location, total, results_saved, source),
            )

        counts = {
            "jobs": connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
            "skills": connection.execute("SELECT COUNT(*) FROM skills").fetchone()[0],
            "job_skills": connection.execute(
                "SELECT COUNT(*) FROM job_skills"
            ).fetchone()[0],
            "search_totals": connection.execute(
                "SELECT COUNT(*) FROM search_totals"
            ).fetchone()[0],
        }
    return counts


def main() -> None:
    counts = load_data()
    print(f"Loaded jobs: {counts['jobs']}")
    print(f"Loaded skills: {counts['skills']}")
    print(f"Loaded job-skill links: {counts['job_skills']}")
    print(f"Loaded search totals: {counts['search_totals']}")


if __name__ == "__main__":
    main()

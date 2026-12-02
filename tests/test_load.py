import csv
import sqlite3

import pytest

from src import load, run_queries


@pytest.fixture
def pipeline_inputs(tmp_path):
    jobs_path = tmp_path / "jobs_clean.csv"
    jobs_fields = [
        "jobId",
        "title",
        "title_clean",
        "company",
        "location",
        "city",
        "region",
        "locationState",
        "category",
        "subCategory",
        "employmentType",
        "workArrangement",
        "salaryMin",
        "salaryMax",
        "salaryType",
        "salaryCurrency",
        "salary_monthly_min",
        "salary_monthly_max",
        "has_salary",
        "salary_outlier",
        "postedDate",
        "scrapedAt",
        "collected_date",
        "first_seen_date",
        "last_seen_date",
        "applicantCount",
        "companyIndustry",
        "companySize",
        "isRepost",
        "search_terms",
        "is_core_data_role",
        "is_broad_analyst",
        "is_metro_cebu",
        "is_naga",
        "is_naga_bicol",
        "is_metro_manila",
        "is_davao",
        "description",
    ]
    job_rows = [
        {
            "jobId": "job-1",
            "title": "Data Analyst old",
            "title_clean": "data analyst",
            "company": "Example Co",
            "location": "Cebu City, Cebu",
            "city": "Cebu City",
            "region": "Metro Cebu",
            "locationState": "Cebu",
            "workArrangement": "hybrid",
            "salaryMin": "30000",
            "salaryMax": "45000",
            "salary_monthly_min": "30000",
            "salary_monthly_max": "45000",
            "salaryType": "MONTH",
            "salaryCurrency": "PHP",
            "has_salary": "True",
            "salary_outlier": "False",
            "postedDate": "2026-11-30",
            "scrapedAt": "2026-12-01T10:00:00Z",
            "collected_date": "2026-12-01",
            "first_seen_date": "2026-11-30",
            "last_seen_date": "2026-12-01",
            "applicantCount": "12",
            "search_terms": "data analyst",
            "is_core_data_role": "True",
            "is_broad_analyst": "False",
            "is_metro_cebu": "True",
            "is_naga": "True",
            "is_naga_bicol": "False",
            "is_metro_manila": "False",
            "is_davao": "False",
            "description": "local-only text must not be stored",
        },
        {
            "jobId": "job-1",
            "title": "Data Analyst latest",
            "title_clean": "data analyst",
            "company": "Example Co",
            "location": "Cebu City, Cebu",
            "city": "Cebu City",
            "region": "Metro Cebu",
            "locationState": "Cebu",
            "workArrangement": "hybrid",
            "salaryMin": "31000",
            "salaryMax": "46000",
            "salary_monthly_min": "31000",
            "salary_monthly_max": "46000",
            "salaryType": "MONTH",
            "salaryCurrency": "PHP",
            "has_salary": "True",
            "salary_outlier": "False",
            "postedDate": "2026-11-30",
            "scrapedAt": "2026-12-01T10:00:00Z",
            "collected_date": "2026-12-01",
            "first_seen_date": "2026-11-30",
            "last_seen_date": "2026-12-01",
            "applicantCount": "15",
            "search_terms": "data analyst; reporting analyst",
            "is_core_data_role": "True",
            "is_broad_analyst": "False",
            "is_metro_cebu": "True",
            "is_naga": "False",
            "is_naga_bicol": "False",
            "is_metro_manila": "False",
            "is_davao": "False",
            "description": "local-only text must not be stored",
        },
        {
            "jobId": "job-2",
            "title": "Office Coordinator",
            "title_clean": "office coordinator",
            "company": "Other Co",
            "location": "Manila",
            "city": "Manila",
            "region": "Metro Manila",
            "locationState": "Metro Manila",
            "workArrangement": "onsite",
            "has_salary": "False",
            "salary_outlier": "False",
            "postedDate": "2026-12-01",
            "scrapedAt": "2026-12-02T10:00:00Z",
            "collected_date": "2026-12-02",
            "first_seen_date": "2026-12-02",
            "last_seen_date": "2026-12-02",
            "applicantCount": "2",
            "is_core_data_role": "False",
            "is_broad_analyst": "False",
            "is_metro_cebu": "False",
            "is_naga": "False",
            "is_naga_bicol": "True",
            "is_metro_manila": "True",
            "is_davao": "False",
            "description": "local-only text must not be stored",
        },
    ]
    with jobs_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=jobs_fields)
        writer.writeheader()
        writer.writerows(job_rows)

    skills_path = tmp_path / "job_skills.csv"
    with skills_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=["jobId", "skill_name"])
        writer.writeheader()
        writer.writerows(
            [
                {"jobId": "job-1", "skill_name": "SQL"},
                {"jobId": "job-1", "skill_name": "Excel"},
                {"jobId": "job-1", "skill_name": "SQL"},
                {"jobId": "job-2", "skill_name": "Python"},
            ]
        )

    search_totals_path = tmp_path / "search_totals.csv"
    with search_totals_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(
            output_file,
            fieldnames=[
                "collected_date",
                "term",
                "location",
                "total",
                "results_saved",
                "source",
            ],
        )
        writer.writeheader()
        writer.writerows(
            [
                {
                    "collected_date": "2026-12-01",
                    "term": "data analyst",
                    "location": "ph",
                    "total": "100",
                    "results_saved": "20",
                    "source": "run_log",
                },
                {
                    "collected_date": "2026-12-01",
                    "term": "data analyst",
                    "location": "cebu",
                    "total": "25",
                    "results_saved": "10",
                    "source": "run_log",
                },
                {
                    "collected_date": "2026-12-02",
                    "term": "data analyst",
                    "location": "ph",
                    "total": "110",
                    "results_saved": "20",
                    "source": "run_log",
                },
                {
                    "collected_date": "2026-12-02",
                    "term": "data analyst",
                    "location": "cebu",
                    "total": "30",
                    "results_saved": "15",
                    "source": "run_log",
                },
                {
                    "collected_date": "2026-12-01",
                    "term": "BI analyst",
                    "location": "ph",
                    "total": "",
                    "results_saved": "",
                    "source": "run_log",
                },
            ]
        )

    database_path = tmp_path / "jobs.db"
    return jobs_path, skills_path, search_totals_path, database_path


def test_load_upserts_jobs_and_populates_skills_without_descriptions(pipeline_inputs):
    jobs_path, skills_path, search_totals_path, database_path = pipeline_inputs

    first_counts = load.load_data(
        database_path=database_path,
        jobs_path=jobs_path,
        job_skills_path=skills_path,
        search_totals_path=search_totals_path,
    )
    second_counts = load.load_data(
        database_path=database_path,
        jobs_path=jobs_path,
        job_skills_path=skills_path,
        search_totals_path=search_totals_path,
    )

    assert first_counts == {
        "jobs": 2,
        "skills": 3,
        "job_skills": 3,
        "search_totals": 5,
    }
    assert second_counts == first_counts

    with sqlite3.connect(database_path) as connection:
        jobs = connection.execute(
            "SELECT job_id, title, applicant_count, work_arrangement "
            "FROM jobs ORDER BY job_id"
        ).fetchall()
        skill_links = connection.execute(
            """
            SELECT j.job_id, s.skill_name
            FROM job_skills AS js
            JOIN jobs AS j ON j.job_id = js.job_id
            JOIN skills AS s ON s.skill_id = js.skill_id
            ORDER BY j.job_id, s.skill_name
            """
        ).fetchall()
        search_totals = connection.execute(
            """
            SELECT collected_date, term, location, total, results_saved, source
            FROM search_totals
            ORDER BY term, location, collected_date
            """
        ).fetchall()
        boolean_columns = sorted(load.BOOLEAN_COLUMNS)
        boolean_sql = ", ".join(
            expression
            for column in boolean_columns
            for expression in (f"typeof({column})", column)
        )
        boolean_rows = connection.execute(
            f"SELECT {boolean_sql} FROM jobs ORDER BY job_id"
        ).fetchall()
        job_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(jobs)")
        }

    assert jobs == [
        ("job-1", "Data Analyst latest", 15, "hybrid"),
        ("job-2", "Office Coordinator", 2, "onsite"),
    ]
    assert skill_links == [
        ("job-1", "Excel"),
        ("job-1", "SQL"),
        ("job-2", "Python"),
    ]
    assert search_totals == [
        ("2026-12-01", "BI analyst", "ph", None, None, "run_log"),
        ("2026-12-01", "data analyst", "cebu", 25, 10, "run_log"),
        ("2026-12-02", "data analyst", "cebu", 30, 15, "run_log"),
        ("2026-12-01", "data analyst", "ph", 100, 20, "run_log"),
        ("2026-12-02", "data analyst", "ph", 110, 20, "run_log"),
    ]
    for row in boolean_rows:
        for index in range(0, len(row), 2):
            assert row[index] == "integer"
            assert row[index + 1] in (0, 1)
    assert "description" not in job_columns
    assert "contactEmail" not in job_columns
    assert {"first_seen_date", "last_seen_date"} <= job_columns


def test_all_analysis_queries_execute_against_loaded_fixture(pipeline_inputs):
    jobs_path, skills_path, search_totals_path, database_path = pipeline_inputs
    load.load_data(
        database_path=database_path,
        jobs_path=jobs_path,
        job_skills_path=skills_path,
        search_totals_path=search_totals_path,
    )

    results = run_queries.execute_queries(database_path=database_path)

    assert [result["query_id"] for result in results] == [
        "Q1",
        "Q2",
        "Q3",
        "Q4",
        "Q5",
        "Q6",
        "Q7",
        "Q8",
        "Q9",
    ]
    assert all(result["columns"] for result in results)

    for query_id in ("Q1", "Q2", "Q3", "Q4"):
        result = next(item for item in results if item["query_id"] == query_id)
        small_sample_index = result["columns"].index("small_sample")
        assert all(row[small_sample_index] == 1 for row in result["rows"])

    q7_rows = next(result["rows"] for result in results if result["query_id"] == "Q7")
    assert {row[0] for row in q7_rows} == {"posted_date", "first_seen_date"}

    q6_rows = next(result["rows"] for result in results if result["query_id"] == "Q6")
    assert q6_rows == [
        ("Naga Cebu", 0, 0),
        ("Naga Bicol", 1, 0),
        ("Metro Cebu", 1, 1),
    ]

    q9_rows = next(result["rows"] for result in results if result["query_id"] == "Q9")
    assert q9_rows == [
        (
            "2026-11-30",
            "data analyst",
            110,
            "2026-12-02",
            30,
            "2026-12-02",
            27.3,
        )
    ]

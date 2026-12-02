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
            "collected_date": "2026-12-01",
            "applicantCount": "12",
            "search_terms": "data analyst",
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
            "collected_date": "2026-12-01",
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
            "collected_date": "2026-12-02",
            "applicantCount": "2",
            "is_core_data_role": "False",
            "is_broad_analyst": "False",
            "is_metro_cebu": "False",
            "is_naga": "False",
            "is_naga_bicol": "False",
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

    database_path = tmp_path / "jobs.db"
    return jobs_path, skills_path, database_path


def test_load_upserts_jobs_and_populates_skills_without_descriptions(pipeline_inputs):
    jobs_path, skills_path, database_path = pipeline_inputs

    first_counts = load.load_data(
        database_path=database_path,
        jobs_path=jobs_path,
        job_skills_path=skills_path,
    )
    second_counts = load.load_data(
        database_path=database_path,
        jobs_path=jobs_path,
        job_skills_path=skills_path,
    )

    assert first_counts == {"jobs": 2, "skills": 3, "job_skills": 3}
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
    assert "description" not in job_columns
    assert "contactEmail" not in job_columns


def test_all_analysis_queries_execute_against_loaded_fixture(pipeline_inputs):
    jobs_path, skills_path, database_path = pipeline_inputs
    load.load_data(
        database_path=database_path,
        jobs_path=jobs_path,
        job_skills_path=skills_path,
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
    ]
    assert all(result["columns"] for result in results)

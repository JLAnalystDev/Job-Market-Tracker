import csv
from collections import Counter
import io
import sys

from src import extract_skills


def test_r_matches_skill_like_forms_but_not_are_or_lowercase_r():
    patterns = extract_skills.load_skill_patterns()

    assert "R" in extract_skills.extract_skills_from_text("R programming", patterns)
    assert "R" in extract_skills.extract_skills_from_text("Python/R", patterns)
    assert "R" in extract_skills.extract_skills_from_text("R,", patterns)
    assert "R" in extract_skills.extract_skills_from_text("RStudio", patterns)
    assert "R" not in extract_skills.extract_skills_from_text("are analysts", patterns)
    assert "R" not in extract_skills.extract_skills_from_text("r programming", patterns)


def test_excel_is_case_sensitive_while_aliases_match():
    patterns = extract_skills.load_skill_patterns()

    assert "Excel" in extract_skills.extract_skills_from_text("Excel", patterns)
    assert "Excel" not in extract_skills.extract_skills_from_text("excel at your role", patterns)
    assert "Excel" in extract_skills.extract_skills_from_text("Microsoft Excel", patterns)
    assert "Excel" in extract_skills.extract_skills_from_text("pivot tables", patterns)


def test_powerbi_alias_and_sql_whole_word_matching():
    patterns = extract_skills.load_skill_patterns()

    assert extract_skills.extract_skills_from_text("PowerBI", patterns) == ["Power BI"]
    assert extract_skills.extract_skills_from_text("SQLish NoSQL nonsqlification", patterns) == []
    assert extract_skills.extract_skills_from_text("MySQL", patterns) == ["SQL"]


def test_extraction_writes_one_skill_row_per_job_and_no_descriptions(tmp_path):
    descriptions_path = tmp_path / "descriptions_local.csv"
    with descriptions_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=["jobId", "description"])
        writer.writeheader()
        writer.writerows(
            [
                {
                    "jobId": "job-1",
                    "description": (
                        "SQL, PowerBI, pivot tables, Excel, excel at your role, "
                        "R, RStudio, are, SQLish"
                    ),
                },
                {"jobId": "job-2", "description": "Excellent communication skills."},
            ]
        )

    jobs_path = tmp_path / "jobs_clean.csv"
    with jobs_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(
            output_file,
            fieldnames=["jobId", "title", "is_core_data_role", "region"],
        )
        writer.writeheader()
        writer.writerows(
            [
                {
                    "jobId": "job-1",
                    "title": "Data Analyst",
                    "is_core_data_role": "True",
                    "region": "Metro Cebu",
                },
                {
                    "jobId": "job-2",
                    "title": "Office Coordinator",
                    "is_core_data_role": "False",
                    "region": "Other",
                },
            ]
        )

    output_path = tmp_path / "job_skills.csv"
    summary = extract_skills.run_extraction(
        descriptions_path=descriptions_path,
        jobs_path=jobs_path,
        output_path=output_path,
    )

    with output_path.open(encoding="utf-8", newline="") as input_file:
        reader = csv.DictReader(input_file)
        rows = list(reader)

    assert reader.fieldnames == ["jobId", "skill_name"]
    assert rows == [
        {"jobId": "job-1", "skill_name": "Excel"},
        {"jobId": "job-1", "skill_name": "Power BI"},
        {"jobId": "job-1", "skill_name": "R"},
        {"jobId": "job-1", "skill_name": "SQL"},
    ]
    assert summary["jobs_with_skills"] == 1
    assert summary["jobs_without_skills"] == 1
    assert summary["core_jobs_total"] == 1
    assert summary["core_skill_counts"] == {
        "Excel": 1,
        "Power BI": 1,
        "R": 1,
        "SQL": 1,
    }


def test_main_prints_peso_title_with_utf8_stdout(monkeypatch):
    buffer = io.BytesIO()
    stdout = io.TextIOWrapper(buffer, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(
        extract_skills,
        "run_extraction",
        lambda: {
            "jobs_with_skills": 0,
            "jobs_without_skills": 1,
            "core_skill_counts": Counter(),
            "core_jobs_total": 1,
            "region_skill_counts": {
                "Metro Cebu": Counter(),
                "Metro Manila": Counter(),
            },
            "spotchecks": [{"title": "Data Analyst ₱", "skills": []}],
        },
    )

    extract_skills.main()
    stdout.flush()

    assert "Data Analyst ₱" in buffer.getvalue().decode("utf-8")

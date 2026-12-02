"""Extract configured skills from local job descriptions."""

import csv
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml


ROOT_DIR = Path(__file__).resolve().parents[1]
CLEAN_DIR = ROOT_DIR / "Data" / "Clean"
DESCRIPTIONS_CSV = CLEAN_DIR / "descriptions_local.csv"
JOBS_CSV = CLEAN_DIR / "jobs_clean.csv"
OUTPUT_CSV = CLEAN_DIR / "job_skills.csv"
SKILLS_YAML = ROOT_DIR / "config" / "skills.yaml"


def _phrase_body(phrase: str) -> str:
    parts = re.split(r"(\s+)", phrase.strip())
    return "".join(r"\s+" if part.isspace() else re.escape(part) for part in parts if part)


def _bounded_pattern(body: str, flags: int = re.IGNORECASE) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){body}(?!\w)", flags)


def _excel_alias_pattern(alias: str) -> re.Pattern[str]:
    match = re.search(r"Excel", alias)
    if not match:
        return _bounded_pattern(_phrase_body(alias))

    before = alias[: match.start()]
    after = alias[match.end() :]
    body = ""
    if before:
        body += f"(?i:{_phrase_body(before)})"
    body += "Excel"
    if after:
        body += f"(?i:{_phrase_body(after)})"
    return _bounded_pattern(body, flags=0)


def _skill_patterns(aliases: dict[str, Any]) -> dict[str, list[re.Pattern[str]]]:
    patterns = {}
    for skill_name, skill_aliases in aliases.items():
        if not isinstance(skill_name, str) or not skill_name.strip():
            raise ValueError("Skill names in skills.yaml must be non-empty strings")
        if not isinstance(skill_aliases, list) or not all(
            isinstance(alias, str) and alias.strip() for alias in skill_aliases
        ):
            raise ValueError(f"Aliases for {skill_name!r} must be a list of non-empty strings")

        all_aliases = list(dict.fromkeys([skill_name, *skill_aliases]))
        if skill_name == "R":
            patterns[skill_name] = [
                _bounded_pattern("R", flags=0),
                _bounded_pattern("RStudio", flags=0),
            ]
        elif skill_name == "Excel":
            patterns[skill_name] = [_excel_alias_pattern(alias) for alias in all_aliases]
        else:
            patterns[skill_name] = [
                _bounded_pattern(_phrase_body(alias)) for alias in all_aliases
            ]
    return patterns


def load_skill_patterns(path: Path = SKILLS_YAML) -> dict[str, list[re.Pattern[str]]]:
    with path.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    if not isinstance(config, dict) or not isinstance(config.get("skills"), dict):
        raise ValueError(f"{path} must define a skills mapping")
    return _skill_patterns(config["skills"])


def extract_skills_from_text(
    text: str,
    patterns: dict[str, list[re.Pattern[str]]],
) -> list[str]:
    if not text:
        return []
    return sorted(
        (
            skill_name
            for skill_name, skill_patterns in patterns.items()
            if any(pattern.search(text) for pattern in skill_patterns)
        ),
        key=str.casefold,
    )


def _is_true(value: Any) -> bool:
    return str(value).strip().casefold() in {"true", "1", "yes"}


def _read_csv(path: Path, encoding: str = "utf-8-sig") -> list[dict[str, str]]:
    with path.open(encoding=encoding, newline="") as input_file:
        reader = csv.DictReader(input_file)
        if reader.fieldnames is None:
            raise ValueError(f"{path} has no CSV header")
        return list(reader)


def _write_skill_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=["jobId", "skill_name"])
        writer.writeheader()
        writer.writerows(rows)


def run_extraction(
    descriptions_path: Path = DESCRIPTIONS_CSV,
    jobs_path: Path = JOBS_CSV,
    skills_path: Path = SKILLS_YAML,
    output_path: Path = OUTPUT_CSV,
) -> dict[str, Any]:
    patterns = load_skill_patterns(skills_path)
    descriptions = _read_csv(descriptions_path)
    jobs = _read_csv(jobs_path)

    skills_by_job: dict[str, set[str]] = defaultdict(set)
    for record in descriptions:
        job_id = (record.get("jobId") or "").strip()
        if not job_id:
            raise ValueError(f"{descriptions_path} contains a row without jobId")
        detected = extract_skills_from_text(record.get("description") or "", patterns)
        skills_by_job[job_id].update(detected)

    job_by_id = {}
    for job in jobs:
        job_id = (job.get("jobId") or "").strip()
        if not job_id:
            raise ValueError(f"{jobs_path} contains a row without jobId")
        job_by_id[job_id] = job

    skill_rows = [
        {"jobId": job_id, "skill_name": skill_name}
        for job_id, skills in skills_by_job.items()
        for skill_name in skills
    ]
    skill_rows.sort(key=lambda row: (row["jobId"], row["skill_name"].casefold()))
    _write_skill_csv(output_path, skill_rows)

    skills_for_clean_jobs = {
        job_id: skills_by_job.get(job_id, set()) for job_id in job_by_id
    }
    jobs_with_skills = sum(bool(skills) for skills in skills_for_clean_jobs.values())
    core_jobs = [
        job
        for job_id, job in job_by_id.items()
        if _is_true(job.get("is_core_data_role"))
    ]
    core_job_ids = {job["jobId"].strip() for job in core_jobs}

    core_skill_counts = Counter(
        skill_name
        for job_id in core_job_ids
        for skill_name in skills_for_clean_jobs.get(job_id, set())
    )
    core_region_job_ids = {
        region: {
            job["jobId"].strip()
            for job in core_jobs
            if job.get("region") == region
        }
        for region in ("Metro Cebu", "Metro Manila")
    }
    region_skill_counts = {
        region: Counter(
            skill_name
            for job_id in job_ids
            for skill_name in skills_for_clean_jobs.get(job_id, set())
        )
        for region, job_ids in core_region_job_ids.items()
    }

    spotcheck_jobs = random.SystemRandom().sample(core_jobs, min(10, len(core_jobs)))
    spotchecks = [
        {
            "title": job.get("title") or "(missing title)",
            "skills": sorted(
                skills_for_clean_jobs.get(job["jobId"].strip(), set()),
                key=str.casefold,
            ),
        }
        for job in spotcheck_jobs
    ]

    return {
        "jobs_total": len(job_by_id),
        "jobs_with_skills": jobs_with_skills,
        "jobs_without_skills": len(job_by_id) - jobs_with_skills,
        "core_jobs_total": len(core_jobs),
        "core_skill_counts": core_skill_counts,
        "region_skill_counts": region_skill_counts,
        "spotchecks": spotchecks,
        "skill_rows": len(skill_rows),
    }


def _top_skills(counts: Counter[str], denominator: int, limit: int) -> list[tuple[str, int, float]]:
    return [
        (skill, count, count / denominator * 100 if denominator else 0.0)
        for skill, count in sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))[
            :limit
        ]
    ]


def print_summary(summary: dict[str, Any]) -> None:
    print(f"Jobs with at least one skill: {summary['jobs_with_skills']}")
    print(f"Jobs with zero skills: {summary['jobs_without_skills']}")
    print("Top 15 skills among core data-role jobs (count, % of core jobs):")
    for skill, count, percentage in _top_skills(
        summary["core_skill_counts"],
        summary["core_jobs_total"],
        15,
    ):
        print(f"  {skill}: {count} ({percentage:.1f}%)")

    for region in ("Metro Cebu", "Metro Manila"):
        counts = summary["region_skill_counts"][region]
        print(f"Top 10 skills among {region} core jobs:")
        for skill, count, _ in _top_skills(counts, 0, 10):
            print(f"  {skill}: {count}")

    print("Random core job-title spot-checks:")
    for row in summary["spotchecks"]:
        skills = ", ".join(row["skills"]) if row["skills"] else "(no skills detected)"
        print(f"  {row['title']} — {skills}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    summary = run_extraction()
    print_summary(summary)


if __name__ == "__main__":
    main()

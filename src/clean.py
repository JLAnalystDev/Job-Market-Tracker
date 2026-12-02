"""Clean collected JobStreet listings and keep descriptions in a local-only file."""

import csv
import json
import math
import argparse
import random
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import yaml


ROOT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT_DIR / "Data" / "Raw"
CLEAN_DIR = ROOT_DIR / "Data" / "Clean"
JOBS_CSV = CLEAN_DIR / "jobs_clean.csv"
DESCRIPTIONS_CSV = CLEAN_DIR / "descriptions_local.csv"
LOCATIONS_YAML = ROOT_DIR / "config" / "locations.yaml"
TITLE_FILTERS_YAML = ROOT_DIR / "config" / "title_filters.yaml"

PII_FIELDS = {
    "contactname",
    "contactemail",
    "contactphone",
    "phonenumber",
    "applyemail",
    "extractedemails",
    "extractedphones",
    "extractedurls",
    "socialprofiles",
    "screeningquestions",
}

JOB_FIELDS = [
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
    "is_metro_cebu",
    "is_naga",
    "is_metro_manila",
    "is_davao",
    "is_naga_bicol",
    "is_core_data_role",
    "is_broad_analyst",
]

TITLE_NOISE = re.compile(
    r"\b(?:open\s+for\s+fresh\s+grads?(?:uate)?s?|urgent|hiring|wfh)\b",
    re.IGNORECASE,
)
ANALYST_TERM = re.compile(r"\banalyst\b", re.IGNORECASE)
BRACKETED_TEXT = re.compile(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}")
SPACE = re.compile(r"\s+")


def drop_pii_fields(record: dict[str, Any]) -> dict[str, Any]:
    """Remove known PII and contact-related fields before transforming a record."""
    sanitized = {}
    for key, value in record.items():
        normalized_key = re.sub(r"[^a-z]", "", str(key).casefold())
        if normalized_key in PII_FIELDS or any(
            marker in normalized_key
            for marker in ("contact", "email", "phone", "socialprofile", "screeningquestion")
        ):
            continue
        if normalized_key == "extractedurls":
            continue
        sanitized[key] = value
    return sanitized


def clean_title(title: Any) -> str:
    value = str(title or "").casefold().strip()
    value = value.split("|", maxsplit=1)[0]
    value = BRACKETED_TEXT.sub(" ", value)
    value = TITLE_NOISE.sub(" ", value)
    value = re.sub(r"\b(?:jr|junior)\.?(?![a-z])", "junior", value)
    value = re.sub(r"\b(?:sr|senior)\.?(?![a-z])", "senior", value)
    value = SPACE.sub(" ", value).strip(" \t\r\n-,:;|")
    return value


def clean_title_segments(title: Any) -> list[str]:
    return [clean_title(segment) for segment in str(title or "").split("|")]


def _compile_phrase_pattern(phrases: Any, setting_name: str) -> re.Pattern[str]:
    if not isinstance(phrases, list) or not all(
        isinstance(phrase, str) and phrase.strip() for phrase in phrases
    ):
        raise ValueError(f"{setting_name} must be a list of non-empty strings")
    alternatives = [
        r"[\s-]+".join(re.escape(word) for word in phrase.casefold().split())
        for phrase in phrases
    ]
    if not alternatives:
        return re.compile(r"(?!)")
    return re.compile(rf"\b(?:{'|'.join(alternatives)})\b", re.IGNORECASE)


def load_title_filters(path: Path = TITLE_FILTERS_YAML) -> dict[str, re.Pattern[str]]:
    with path.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    if not isinstance(config, dict):
        raise ValueError(f"{path} must contain a YAML mapping")

    return {
        "core_terms": _compile_phrase_pattern(config.get("core_terms"), "core_terms"),
        "core_exclusions": _compile_phrase_pattern(
            config.get("core_exclusions"),
            "core_exclusions",
        ),
        "broad_exclusions": _compile_phrase_pattern(
            config.get("broad_exclusions"),
            "broad_exclusions",
        ),
    }


def classify_title(
    title_clean: str,
    title_filters: dict[str, re.Pattern[str]],
) -> tuple[bool, bool]:
    is_core = bool(title_filters["core_terms"].search(title_clean)) and not bool(
        title_filters["core_exclusions"].search(title_clean)
    )
    is_broad = (
        bool(ANALYST_TERM.search(title_clean))
        and not is_core
        and not bool(title_filters["broad_exclusions"].search(title_clean))
    )
    return is_core, is_broad


def classify_title_segments(
    title: Any,
    title_filters: dict[str, re.Pattern[str]],
) -> tuple[bool, bool]:
    segments = [segment for segment in clean_title_segments(title) if segment]
    has_core_term = any(
        title_filters["core_terms"].search(segment) for segment in segments
    )
    has_core_exclusion = any(
        title_filters["core_exclusions"].search(segment) for segment in segments
    )
    is_core = has_core_term and not has_core_exclusion

    has_analyst_term = any(ANALYST_TERM.search(segment) for segment in segments)
    has_broad_exclusion = any(
        title_filters["broad_exclusions"].search(segment) for segment in segments
    )
    is_broad = has_analyst_term and not is_core and not has_broad_exclusion
    return is_core, is_broad


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(part) for part in value if part is not None)
    return str(value).strip()


def _normalized_place(value: Any) -> str:
    place = _text(value).casefold().strip()
    place = re.sub(r"\.", "", place)
    place = re.sub(r"\s+(?:city|municipality)$", "", place)
    return SPACE.sub(" ", place).strip()


def _configured_names(value: Any) -> list[str]:
    if isinstance(value, list):
        return [_text(item) for item in value if _text(item)]
    if isinstance(value, str) and value:
        return [value]
    return []


def _region_label(value: Any, locations: dict[str, Any]) -> str | None:
    normalized = _normalized_place(value)
    if not normalized:
        return None

    regions = locations.get("regions", {})
    bicol_states = {
        _normalized_place(name) for name in _configured_names(regions.get("bicol", []))
    }
    if normalized in bicol_states or normalized in {"bicol", "bicol region"}:
        return "Bicol"

    for label in _configured_names(regions.get("region_names", [])):
        if normalized == _normalized_place(label):
            return label
    return None


def parse_city(record: dict[str, Any], locations: dict[str, Any]) -> str | None:
    location = _text(record.get("location"))
    suburb = _text(record.get("locationSuburb"))
    state = _text(record.get("locationState"))
    components = [part.strip() for part in location.split(",") if part.strip()]
    state_key = _normalized_place(state)

    named_groups = (
        locations.get("metro_cebu", []),
        locations.get("regions", {}).get("metro_manila", []),
        locations.get("regions", {}).get("davao", []),
    )
    known_names = [
        (name, _normalized_place(name))
        for group in named_groups
        for name in _configured_names(group)
    ]
    region_names = {
        _normalized_place(name)
        for name in _configured_names(locations.get("regions", {}).get("region_names", []))
    }
    region_names.update({"bicol", "bicol region"})

    def city_or_region(candidate: str) -> str | None:
        candidate = candidate.strip()
        return None if _normalized_place(candidate) in region_names else candidate

    for component in reversed(components):
        component_key = _normalized_place(component)
        if not component_key or component_key == state_key:
            continue
        matching_names = [
            canonical for canonical, known_key in known_names if component_key == known_key
        ]
        if matching_names:
            return city_or_region(max(matching_names, key=len))

    # Prefer the part immediately before the province/state when it is present.
    state_indexes = [
        index
        for index, component in enumerate(components)
        if _normalized_place(component) == state_key
    ]
    if state_indexes and state_indexes[0] > 0:
        candidate = re.sub(
            r"\s+(?:city|municipality)$",
            "",
            components[state_indexes[0] - 1],
            flags=re.IGNORECASE,
        ).strip()
        return city_or_region(candidate)

    if components:
        candidate = components[0]
        if state_key and _normalized_place(candidate) == state_key and len(components) > 1:
            candidate = components[1]
        candidate = re.sub(
            r"\s+(?:city|municipality)$",
            "",
            candidate,
            flags=re.IGNORECASE,
        ).strip()
        return city_or_region(candidate)

    # A suburb is not necessarily a city; use it only when no location string exists.
    return city_or_region(suburb) if suburb else None


def location_flags(
    record: dict[str, Any],
    locations: dict[str, Any],
) -> tuple[str | None, str, bool, bool, bool, bool, bool]:
    city = parse_city(record, locations)
    city_key = _normalized_place(city)
    state_key = _normalized_place(record.get("locationState"))
    location_text = " ".join(
        _text(record.get(field))
        for field in ("location", "locationSuburb", "locationState")
    )

    cebu_names = {
        _normalized_place(name)
        for name in _configured_names(locations.get("metro_cebu", []))
    }
    naga_config = locations.get("naga", {})
    naga_city = _normalized_place(naga_config.get("city")) if isinstance(naga_config, dict) else "naga"
    naga_province = (
        _normalized_place(naga_config.get("province"))
        if isinstance(naga_config, dict)
        else "cebu"
    )
    is_naga = city_key == naga_city and state_key == naga_province
    naga_bicol_config = locations.get("naga_bicol", {})
    naga_bicol_city = (
        _normalized_place(naga_bicol_config.get("city"))
        if isinstance(naga_bicol_config, dict)
        else "naga"
    )
    naga_bicol_province = (
        _normalized_place(naga_bicol_config.get("province"))
        if isinstance(naga_bicol_config, dict)
        else "camarines sur"
    )
    is_naga_bicol = city_key == naga_bicol_city and state_key == naga_bicol_province
    is_metro_cebu = city_key in (cebu_names | {"cebu"}) and state_key == "cebu"

    regions = locations.get("regions", {})
    manila_names = {
        _normalized_place(name)
        for name in _configured_names(regions.get("metro_manila", []))
    }
    davao_names = {
        _normalized_place(name)
        for name in _configured_names(regions.get("davao", []))
    }
    is_metro_manila = state_key == "metro manila" or city_key in manila_names
    is_davao = city_key in davao_names

    remote_names = {
        _normalized_place(name) for name in _configured_names(regions.get("remote", []))
    }
    remote_location = any(
        _normalized_place(part) in remote_names
        for part in location_text.split(",")
        if part.strip()
    )
    bicol_states = {
        _normalized_place(name) for name in _configured_names(regions.get("bicol", []))
    }
    is_bicol = state_key in bicol_states
    named_region = next(
        (
            label
            for value in (record.get("locationState"), *location_text.split(","))
            if (label := _region_label(value, locations)) is not None
        ),
        None,
    )

    if remote_location:
        region = "Remote"
    elif is_metro_cebu:
        region = "Metro Cebu"
    elif is_metro_manila:
        region = "Metro Manila"
    elif is_davao:
        region = "Davao"
    elif is_bicol:
        region = "Bicol"
    elif named_region:
        region = named_region
    else:
        other = regions.get("other", "Other")
        region = _text(other) or "Other"

    return (
        city,
        region,
        is_metro_cebu,
        is_naga,
        is_naga_bicol,
        is_metro_manila,
        is_davao,
    )


def normalize_work_arrangement(value: Any) -> str:
    arrangement = _text(value).casefold().replace("_", "-")
    if "remote" in arrangement:
        return "remote"
    if "hybrid" in arrangement:
        return "hybrid"
    if arrangement in {"onsite", "on-site", "on site"}:
        return "on-site"
    return "unknown"


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        result = float(value)
        return result if math.isfinite(result) else None
    text = re.sub(r"[^0-9,.\-]", "", str(value)).replace(",", "")
    if not text or text in {"-", ".", "-."}:
        return None
    try:
        result = float(text)
    except ValueError:
        return None
    return result if math.isfinite(result) else None


def salary_monthly_factor(salary_type: Any) -> float | None:
    normalized = re.sub(r"[^a-z]", "", _text(salary_type).casefold())
    if normalized in {"month", "monthly", "permonth"}:
        return 1.0
    if normalized in {"hour", "hourly", "perhour"}:
        return 176.0
    if normalized in {"day", "daily", "perday"}:
        return 22.0
    if normalized in {"year", "yearly", "annual", "annually", "peryear"}:
        return 1 / 12
    return None


def _parse_datetime(value: Any) -> datetime | None:
    text = _text(value)
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        try:
            parsed = datetime.combine(date.fromisoformat(text), datetime.min.time())
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _iso_date(value: Any) -> str:
    parsed = _parse_datetime(value)
    return parsed.date().isoformat() if parsed else ""


def _description(record: dict[str, Any]) -> str:
    for key in ("description", "descriptionMarkdown", "descriptionHtml"):
        value = _text(record.get(key))
        if value:
            return value
    return ""


def _search_queries(record: dict[str, Any]) -> set[str]:
    value = record.get("searchQuery")
    if isinstance(value, str):
        return {value.strip()} if value.strip() else set()
    if isinstance(value, list):
        return {str(term).strip() for term in value if str(term).strip()}
    return set()


def transform_record(
    record: dict[str, Any],
    locations: dict[str, Any],
    title_filters: dict[str, re.Pattern[str]] | None = None,
) -> tuple[dict[str, Any], str]:
    safe_record = drop_pii_fields(record)
    job_id = _text(safe_record.get("jobId"))
    if not job_id:
        raise ValueError("Raw job record is missing jobId")
    if title_filters is None:
        title_filters = load_title_filters()

    salary_min = _number(safe_record.get("salaryMin"))
    salary_max = _number(safe_record.get("salaryMax"))
    has_salary = salary_min is not None or salary_max is not None
    factor = salary_monthly_factor(safe_record.get("salaryType"))
    monthly_min = salary_min * factor if salary_min is not None and factor is not None else None
    monthly_max = salary_max * factor if salary_max is not None and factor is not None else None
    salary_outlier = any(
        amount is not None and (amount < 8000 or amount > 300000)
        for amount in (monthly_min, monthly_max)
    )

    (
        city,
        region,
        is_metro_cebu,
        is_naga,
        is_naga_bicol,
        is_metro_manila,
        is_davao,
    ) = location_flags(safe_record, locations)
    title = _text(safe_record.get("title"))
    title_segments = clean_title_segments(title)
    title_clean = title_segments[0] if title_segments else ""
    is_core_data_role, is_broad_analyst = classify_title_segments(
        title,
        title_filters,
    )
    scraped_at = _text(safe_record.get("scrapedAt"))
    output = {
        "jobId": job_id,
        "title": title,
        "title_clean": title_clean,
        "company": _text(safe_record.get("company")),
        "location": _text(safe_record.get("location")),
        "city": city,
        "region": region,
        "locationState": _text(safe_record.get("locationState")),
        "category": _text(safe_record.get("category")),
        "subCategory": _text(safe_record.get("subCategory")),
        "employmentType": _text(safe_record.get("employmentType")),
        "workArrangement": normalize_work_arrangement(safe_record.get("workArrangement")),
        "salaryMin": salary_min,
        "salaryMax": salary_max,
        "salaryType": _text(safe_record.get("salaryType")),
        "salaryCurrency": _text(safe_record.get("salaryCurrency")),
        "salary_monthly_min": monthly_min,
        "salary_monthly_max": monthly_max,
        "has_salary": has_salary,
        "salary_outlier": salary_outlier,
        "postedDate": _iso_date(safe_record.get("postedDate")),
        "scrapedAt": scraped_at,
        "collected_date": _iso_date(scraped_at),
        "first_seen_date": _iso_date(scraped_at),
        "last_seen_date": _iso_date(scraped_at),
        "applicantCount": safe_record.get("applicantCount"),
        "companyIndustry": _text(safe_record.get("companyIndustry")),
        "companySize": _text(safe_record.get("companySize")),
        "isRepost": bool(safe_record.get("isRepost", False)),
        "search_terms": "",
        "is_metro_cebu": is_metro_cebu,
        "is_naga": is_naga,
        "is_metro_manila": is_metro_manila,
        "is_davao": is_davao,
        "is_naga_bicol": is_naga_bicol,
        "is_core_data_role": is_core_data_role,
        "is_broad_analyst": is_broad_analyst,
    }
    return output, _description(safe_record)


def _record_is_newer(candidate: dict[str, Any], current: dict[str, Any]) -> bool:
    candidate_time = _parse_datetime(candidate.get("scrapedAt"))
    current_time = _parse_datetime(current.get("scrapedAt"))
    if candidate_time is None:
        return current_time is None
    if current_time is None:
        return True
    return candidate_time.astimezone(timezone.utc) >= current_time.astimezone(timezone.utc)


def clean_records(
    records: Iterable[dict[str, Any]],
    locations: dict[str, Any],
    title_filters: dict[str, re.Pattern[str]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], int]:
    if title_filters is None:
        title_filters = load_title_filters()
    deduplicated: dict[str, dict[str, Any]] = {}
    rows_in = 0

    for raw_record in records:
        rows_in += 1
        if not isinstance(raw_record, dict):
            raise ValueError("Raw JSON records must be objects")
        # Sanitize PII before reading or transforming any other fields.
        safe_record = drop_pii_fields(raw_record)
        row, description = transform_record(safe_record, locations, title_filters)
        job_id = row["jobId"]
        search_terms = _search_queries(safe_record)

        current = deduplicated.get(job_id)
        if current is None:
            deduplicated[job_id] = {
                "row": row,
                "description": description,
                "search_terms": search_terms,
            }
            continue

        current["search_terms"].update(search_terms)
        seen_dates = [
            seen_date
            for seen_date in (
                current["row"]["first_seen_date"],
                row["first_seen_date"],
            )
            if seen_date
        ]
        first_seen_date = min(seen_dates) if seen_dates else ""
        seen_dates = [
            seen_date
            for seen_date in (
                current["row"]["last_seen_date"],
                row["last_seen_date"],
            )
            if seen_date
        ]
        last_seen_date = max(seen_dates) if seen_dates else ""
        if _record_is_newer(safe_record, current["row"]):
            row["first_seen_date"] = first_seen_date
            row["last_seen_date"] = last_seen_date
            current["row"] = row
            current["description"] = description
        else:
            current["row"]["first_seen_date"] = first_seen_date
            current["row"]["last_seen_date"] = last_seen_date

    cleaned_rows = []
    descriptions = []
    for entry in deduplicated.values():
        entry["row"]["search_terms"] = "; ".join(
            sorted(entry["search_terms"], key=str.casefold)
        )
        cleaned_rows.append(entry["row"])
        descriptions.append(
            {"jobId": entry["row"]["jobId"], "description": entry["description"]}
        )
    return cleaned_rows, descriptions, rows_in


def _read_raw_records(raw_dir: Path) -> list[dict[str, Any]]:
    files = sorted(raw_dir.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"No raw JSON files found in {raw_dir}")

    records = []
    for path in files:
        with path.open(encoding="utf-8") as input_file:
            data = json.load(input_file)
        if isinstance(data, list):
            file_records = data
        elif isinstance(data, dict) and isinstance(data.get("items"), list):
            file_records = data["items"]
        elif isinstance(data, dict):
            file_records = [data]
        else:
            raise ValueError(f"{path} must contain a JSON object or list of objects")
        records.extend(file_records)
    return records


def _write_csv(
    path: Path,
    fieldnames: list[str],
    rows: Iterable[dict[str, Any]],
    encoding: str = "utf-8",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=encoding, newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def clean_data(
    raw_dir: Path = RAW_DIR,
    jobs_path: Path = JOBS_CSV,
    descriptions_path: Path = DESCRIPTIONS_CSV,
    locations_path: Path = LOCATIONS_YAML,
    title_filters_path: Path = TITLE_FILTERS_YAML,
    write_descriptions: bool = True,
) -> dict[str, Any]:
    with locations_path.open(encoding="utf-8") as config_file:
        locations = yaml.safe_load(config_file)
    if not isinstance(locations, dict):
        raise ValueError(f"{locations_path} must contain a YAML mapping")
    title_filters = load_title_filters(title_filters_path)

    raw_records = _read_raw_records(raw_dir)
    cleaned_rows, descriptions, rows_in = clean_records(
        raw_records,
        locations,
        title_filters,
    )
    _write_csv(jobs_path, JOB_FIELDS, cleaned_rows, encoding="utf-8-sig")
    if write_descriptions:
        _write_csv(descriptions_path, ["jobId", "description"], descriptions)

    core_count = sum(bool(row["is_core_data_role"]) for row in cleaned_rows)
    broad_count = sum(bool(row["is_broad_analyst"]) for row in cleaned_rows)
    salary_count = sum(bool(row["has_salary"]) for row in cleaned_rows)
    region_counts = Counter(row["region"] for row in cleaned_rows)
    core_region_counts = Counter(
        row["region"] for row in cleaned_rows if row["is_core_data_role"]
    )
    return {
        "rows_in": rows_in,
        "rows_out": len(cleaned_rows),
        "duplicates_removed": rows_in - len(cleaned_rows),
        "is_core_data_role": core_count,
        "is_broad_analyst": broad_count,
        "region_counts": region_counts,
        "core_region_counts": core_region_counts,
        "salary_coverage": salary_count / len(cleaned_rows) if cleaned_rows else 0.0,
        "is_naga": sum(bool(row["is_naga"]) for row in cleaned_rows),
        "is_naga_bicol": sum(bool(row["is_naga_bicol"]) for row in cleaned_rows),
        "core_titles": list(
            dict.fromkeys(
                row["title"] for row in cleaned_rows if row["is_core_data_role"] and row["title"]
            )
        ),
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Clean collected JobStreet listings.")
    parser.add_argument(
        "--jobs-only",
        action="store_true",
        help="Write only jobs_clean.csv; leave descriptions_local.csv unchanged.",
    )
    args = parser.parse_args()
    summary = clean_data(write_descriptions=not args.jobs_only)
    print("Cleaning summary")
    print(f"Rows out: {summary['rows_out']}")
    print(f"Core data roles: {summary['is_core_data_role']}")
    print(f"Broad analyst roles: {summary['is_broad_analyst']}")
    print("Count by region:")
    for region, count in sorted(summary["region_counts"].items()):
        print(f"  {region}: {count}")
    print("Core data roles by region:")
    for region, count in sorted(summary["core_region_counts"].items()):
        print(f"  {region}: {count}")
    print(f"Salary coverage: {summary['salary_coverage']:.1%}")
    print(f"is_naga: {summary['is_naga']}")
    print(f"is_naga_bicol: {summary['is_naga_bicol']}")
    core_titles = summary["core_titles"]
    print(f"Random core titles ({min(20, len(core_titles))}):")
    for title in random.sample(core_titles, min(20, len(core_titles))):
        print(f"  - {title}")


if __name__ == "__main__":
    main()

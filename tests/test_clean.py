import csv
import io
import json
import sys

from src import clean


def fixture_record(**updates):
    record = {
        "jobId": "job-1",
        "title": "Junior Data Analyst (Fresh Grads) | WFH",
        "company": "Example Co",
        "location": "Cebu City, Cebu",
        "locationState": "Cebu",
        "locationSuburb": None,
        "category": "Information & Communication Technology",
        "subCategory": "Business/Systems Analysts",
        "employmentType": "Full time",
        "workArrangement": "onsite",
        "salaryMin": 30000,
        "salaryMax": 45000,
        "salaryType": "MONTH",
        "salaryCurrency": "PHP",
        "postedDate": "2026-12-01T10:00:00Z",
        "scrapedAt": "2026-12-02T10:00:00Z",
        "applicantCount": 12,
        "companyIndustry": "Technology",
        "companySize": "51-200 employees",
        "isRepost": False,
        "searchQuery": "data analyst",
        "description": "Skills include SQL and Excel.",
    }
    record.update(updates)
    return record


def location_config():
    return {
        "metro_cebu": [
            "Cebu City",
            "Mandaue",
            "Lapu-Lapu",
            "Talisay",
            "Consolacion",
            "Liloan",
            "Compostela",
            "Cordova",
            "Minglanilla",
            "Naga",
        ],
        "naga": {"city": "Naga", "province": "Cebu"},
        "naga_bicol": {"city": "Naga", "province": "Camarines Sur"},
        "regions": {
            "metro_manila": ["Metro Manila", "Manila", "Quezon City", "Makati", "Taguig", "Pasig"],
            "davao": ["Davao", "Davao City"],
            "bicol": ["Camarines Sur", "Albay", "Sorsogon", "Camarines Norte", "Catanduanes", "Masbate"],
            "region_names": ["Bicol", "Central Visayas", "Central Luzon", "Calabarzon"],
            "remote": ["Remote"],
            "other": "Other",
        },
    }


def test_pii_is_removed_before_cleaned_and_description_outputs():
    raw = fixture_record(
        contactName="Private Name",
        contactEmail="private@example.test",
        contactPhone="+6300000000",
        phoneNumber="+6300000001",
        applyEmail="apply@example.test",
        extractedEmails=["one@example.test"],
        extractedPhones=["+6300000002"],
        extractedUrls=["https://example.test/private"],
        socialProfiles=["https://social.example/private"],
        screeningQuestions=["Private question"],
        descriptionHtml="<p>HTML content</p>",
        descriptionMarkdown="Markdown content",
    )

    cleaned, descriptions, rows_in = clean.clean_records([raw], location_config())

    assert rows_in == 1
    assert len(cleaned) == 1
    assert set(cleaned[0]).isdisjoint(
        {
            "contactName",
            "contactEmail",
            "contactPhone",
            "phoneNumber",
            "applyEmail",
            "extractedEmails",
            "extractedPhones",
            "extractedUrls",
            "socialProfiles",
            "screeningQuestions",
            "description",
            "descriptionHtml",
            "descriptionMarkdown",
        }
    )
    assert descriptions == [{"jobId": "job-1", "description": "Skills include SQL and Excel."}]


def test_deduplicates_by_latest_scraped_at_and_unions_search_terms():
    older = fixture_record(
        title="Old title",
        scrapedAt="2026-12-01T10:00:00Z",
        searchQuery="data analyst",
        description="Old description",
    )
    newer = fixture_record(
        title="Senior Data Analyst",
        scrapedAt="2026-12-02T10:00:00Z",
        searchQuery="reporting analyst",
        description="New description",
    )

    cleaned, descriptions, rows_in = clean.clean_records(
        [older, newer],
        location_config(),
    )

    assert rows_in == 2
    assert len(cleaned) == 1
    assert cleaned[0]["title"] == "Senior Data Analyst"
    assert cleaned[0]["search_terms"] == "data analyst; reporting analyst"
    assert cleaned[0]["first_seen_date"] == "2026-12-01"
    assert cleaned[0]["last_seen_date"] == "2026-12-02"
    assert descriptions == [{"jobId": "job-1", "description": "New description"}]


def test_naga_cebu_is_not_confused_with_naga_camarines_sur():
    cebu_record = fixture_record(
        jobId="naga-cebu",
        location="Naga City, Cebu",
        locationState="Cebu",
    )
    camarines_sur_record = fixture_record(
        jobId="naga-camarines-sur",
        location="Naga City, Camarines Sur",
        locationState="Camarines Sur",
    )

    cleaned, _, _ = clean.clean_records(
        [cebu_record, camarines_sur_record],
        location_config(),
    )

    cebu, camarines_sur = cleaned
    assert cebu["city"] == "Naga"
    assert cebu["region"] == "Metro Cebu"
    assert cebu["is_metro_cebu"] is True
    assert cebu["is_naga"] is True
    assert cebu["is_naga_bicol"] is False
    assert camarines_sur["city"] == "Naga"
    assert camarines_sur["region"] == "Bicol"
    assert camarines_sur["is_metro_cebu"] is False
    assert camarines_sur["is_naga"] is False
    assert camarines_sur["is_naga_bicol"] is True


def test_region_labels_are_not_written_as_cities():
    records = [
        fixture_record(
            jobId="central-visayas",
            location="Central Visayas",
            locationState="Central Visayas",
        ),
        fixture_record(
            jobId="central-luzon",
            location="Central Luzon",
            locationState="Central Luzon",
        ),
    ]

    cleaned, _, _ = clean.clean_records(records, location_config())

    assert cleaned[0]["city"] is None
    assert cleaned[0]["region"] == "Central Visayas"
    assert cleaned[1]["city"] is None
    assert cleaned[1]["region"] == "Central Luzon"


def test_location_flags_for_metro_manila_and_davao():
    records = [
        fixture_record(
            jobId="manila",
            location="Ortigas, Pasig City, Metro Manila",
            locationState="Metro Manila",
        ),
        fixture_record(
            jobId="davao",
            location="Davao City, Davao del Sur",
            locationState="Davao del Sur",
        ),
    ]

    cleaned, _, _ = clean.clean_records(records, location_config())

    manila, davao = cleaned
    assert manila["city"] == "Pasig"
    assert manila["region"] == "Metro Manila"
    assert manila["is_metro_manila"] is True
    assert manila["is_davao"] is False
    assert davao["city"] == "Davao City"
    assert davao["region"] == "Davao"
    assert davao["is_davao"] is True
    assert davao["is_metro_manila"] is False


def test_core_and_broad_role_flags_and_title_normalization():
    filters = clean.load_title_filters()
    relevant = clean.clean_title("  JR. Data Analyst (Fresh Grads) | WFH ")
    assert relevant == "junior data analyst"
    assert clean.clean_title("SR Hiring Analyst - Urgent WFH") == "senior analyst"
    assert clean.classify_title(clean.clean_title("Data Analyst"), filters) == (True, False)
    assert clean.classify_title(clean.clean_title("Trade Life Cycle Analyst"), filters) == (
        False,
        True,
    )
    assert clean.classify_title(clean.clean_title("Real Time Analyst"), filters) == (
        False,
        False,
    )
    assert clean.classify_title(clean.clean_title("Data Entry Associate"), filters) == (
        False,
        False,
    )
    for title in (
        "Data Center Assistant",
        "Data Encoder",
        "Data Processing Associate",
        "Data Annotation Associate",
    ):
        assert clean.classify_title(clean.clean_title(title), filters)[0] is False
    assert clean.classify_title(
        clean.clean_title("Reference Data Analyst"),
        filters,
    ) == (False, True)


def test_core_classification_checks_all_title_segments_but_keeps_first_clean_segment():
    record = fixture_record(
        title="iQor Cebu (On-site) | Reporting Analyst - Salesforce & Power BI"
    )

    cleaned, _, _ = clean.clean_records([record], location_config())

    assert cleaned[0]["title_clean"] == "iqor cebu"
    assert cleaned[0]["is_core_data_role"] is True
    assert cleaned[0]["is_broad_analyst"] is False


def test_salary_conversion_and_outlier_flag():
    hourly = fixture_record(
        jobId="hourly",
        salaryMin=50,
        salaryMax=100,
        salaryType="HOUR",
    )
    outlier = fixture_record(
        jobId="outlier",
        salaryMin=400000,
        salaryMax=450000,
        salaryType="MONTH",
    )

    cleaned, _, _ = clean.clean_records([hourly, outlier], location_config())

    assert cleaned[0]["salary_monthly_min"] == 8800
    assert cleaned[0]["salary_monthly_max"] == 17600
    assert cleaned[0]["has_salary"] is True
    assert cleaned[0]["salary_outlier"] is False
    assert cleaned[1]["salary_outlier"] is True


def test_clean_data_reads_all_raw_files_and_writes_only_safe_jobs_csv(tmp_path):
    raw_dir = tmp_path / "Raw"
    raw_dir.mkdir()
    (raw_dir / "first.json").write_text(
        json.dumps(
            [fixture_record(contactEmail="private@example.test")]
        ),
        encoding="utf-8",
    )
    (raw_dir / "second.json").write_text(
        json.dumps(
            [
                fixture_record(
                    title="Data Entry Associate",
                    company="Café ₱",
                    scrapedAt="2026-12-03T10:00:00Z",
                    salaryMin=None,
                    salaryMax=None,
                )
            ]
        ),
        encoding="utf-8",
    )
    locations_path = tmp_path / "locations.yaml"
    locations_path.write_text(
        "metro_cebu: [Cebu City, Naga]\n"
        "naga: {city: Naga, province: Cebu}\n"
        "regions:\n"
        "  metro_manila: [Metro Manila]\n"
        "  davao: [Davao, Davao City]\n"
        "  remote: [Remote]\n"
        "  other: Other\n",
        encoding="utf-8",
    )
    jobs_path = tmp_path / "Clean" / "jobs_clean.csv"
    descriptions_path = tmp_path / "Clean" / "descriptions_local.csv"

    summary = clean.clean_data(
        raw_dir,
        jobs_path,
        descriptions_path,
        locations_path,
    )

    assert jobs_path.read_bytes().startswith(b"\xef\xbb\xbf")
    with jobs_path.open(encoding="utf-8-sig", newline="") as input_file:
        rows = list(csv.DictReader(input_file))
    with descriptions_path.open(encoding="utf-8", newline="") as input_file:
        description_rows = list(csv.DictReader(input_file))

    assert summary["rows_in"] == 2
    assert summary["rows_out"] == 1
    assert summary["duplicates_removed"] == 1
    assert summary["is_core_data_role"] == 0
    assert summary["is_broad_analyst"] == 0
    assert rows[0]["title"] == "Data Entry Associate"
    assert rows[0]["company"] == "Café ₱"
    assert rows[0]["first_seen_date"] == "2026-12-02"
    assert rows[0]["last_seen_date"] == "2026-12-03"
    assert rows[0]["is_core_data_role"] == "False"
    assert rows[0]["is_broad_analyst"] == "False"
    assert "contactEmail" not in rows[0]
    assert "description" not in rows[0]
    assert description_rows == [
        {"jobId": "job-1", "description": "Skills include SQL and Excel."}
    ]


def test_jobs_only_skips_description_output(tmp_path):
    raw_dir = tmp_path / "Raw"
    raw_dir.mkdir()
    (raw_dir / "record.json").write_text(
        json.dumps([fixture_record()]),
        encoding="utf-8",
    )
    locations_path = tmp_path / "locations.yaml"
    locations_path.write_text(
        "metro_cebu: [Cebu City, Naga]\n"
        "naga: {city: Naga, province: Cebu}\n"
        "naga_bicol: {city: Naga, province: Camarines Sur}\n"
        "regions: {metro_manila: [], davao: [], bicol: [], region_names: [], remote: [Remote], other: Other}\n",
        encoding="utf-8",
    )
    jobs_path = tmp_path / "Clean" / "jobs_clean.csv"
    descriptions_path = tmp_path / "Clean" / "descriptions_local.csv"

    clean.clean_data(
        raw_dir=raw_dir,
        jobs_path=jobs_path,
        descriptions_path=descriptions_path,
        locations_path=locations_path,
        write_descriptions=False,
    )

    assert jobs_path.exists()
    assert jobs_path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert not descriptions_path.exists()


def test_main_prints_peso_title_with_utf8_stdout(monkeypatch):
    buffer = io.BytesIO()
    stdout = io.TextIOWrapper(buffer, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "argv", ["clean.py", "--jobs-only"])
    monkeypatch.setattr(
        clean,
        "clean_data",
        lambda write_descriptions: {
            "rows_out": 1,
            "is_core_data_role": 1,
            "is_broad_analyst": 0,
            "region_counts": {},
            "core_region_counts": {},
            "salary_coverage": 0.0,
            "is_naga": 0,
            "is_naga_bicol": 0,
            "core_titles": ["Data Analyst ₱"],
        },
    )

    clean.main()
    stdout.flush()

    assert "Data Analyst ₱" in buffer.getvalue().decode("utf-8")

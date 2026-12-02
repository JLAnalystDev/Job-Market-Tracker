CREATE TABLE jobs (
    job_id              TEXT PRIMARY KEY,
    title               TEXT,
    title_clean         TEXT,
    company             TEXT,
    location_raw        TEXT,
    city                TEXT,
    region              TEXT,
    location_state      TEXT,
    category            TEXT,
    sub_category        TEXT,
    employment_type     TEXT,
    work_arrangement    TEXT,
    salary_min          REAL,
    salary_max          REAL,
    salary_type         TEXT,
    salary_currency     TEXT,
    salary_monthly_min  REAL,
    salary_monthly_max  REAL,
    has_salary          INTEGER,
    salary_outlier      INTEGER,
    posted_date         TEXT,
    scraped_at          TEXT,
    collected_date      TEXT,
    first_seen_date     TEXT,
    last_seen_date      TEXT,
    applicant_count     INTEGER,
    company_industry    TEXT,
    company_size        TEXT,
    is_repost           INTEGER,
    search_terms        TEXT,
    is_core_data_role   INTEGER,
    is_broad_analyst    INTEGER,
    is_metro_cebu       INTEGER,
    is_naga             INTEGER,
    is_naga_bicol       INTEGER,
    is_metro_manila     INTEGER,
    is_davao            INTEGER
);

CREATE TABLE skills (
    skill_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name TEXT UNIQUE NOT NULL
);

CREATE TABLE job_skills (
    job_id   TEXT REFERENCES jobs(job_id),
    skill_id INTEGER REFERENCES skills(skill_id),
    PRIMARY KEY (job_id, skill_id)
);

CREATE TABLE search_totals (
    collected_date TEXT,
    term           TEXT,
    location       TEXT,
    total          INTEGER,
    results_saved  INTEGER,
    source         TEXT
);

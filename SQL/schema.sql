CREATE TABLE jobs (
    job_id           TEXT PRIMARY KEY,
    title            TEXT,
    title_clean      TEXT,
    company          TEXT,
    location_raw     TEXT,
    city             TEXT,
    region           TEXT,
    is_metro_cebu    INTEGER,
    is_naga          INTEGER,
    work_arrangement TEXT,
    salary_min       REAL,
    salary_max       REAL,
    salary_currency  TEXT,
    salary_type      TEXT,
    salary_monthly_min REAL,
    salary_monthly_max REAL,
    has_salary       INTEGER,
    posted_date      TEXT,
    collected_date   TEXT,
    source           TEXT DEFAULT 'jobstreet_ph'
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

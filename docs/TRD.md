# Technical Requirements Document (TRD)
## Job Market Tracker

**Last updated:** 2026-11-30

---

## 1. Architecture

```
Apify actor (JobStreet PH)
        │  apify-client (APIFY_TOKEN from .env)
        ▼
src/collect.py ──► Data/Raw/*.json        (untouched, git-ignored)
        │
        ▼
src/clean.py   ──► Data/Clean/jobs_clean.csv
        │
        ▼
src/extract_skills.py ──► Data/Clean/job_skills.csv
        │
        ▼
src/load.py    ──► Data/jobs.db (SQLite)
        │
        ▼
SQL/analysis_queries.sql ──► Power BI (Dashboard/)
```

## 2. Tech Stack
| Layer | Tool |
|---|---|
| Language | Python 3.11+ |
| Collection | apify-client, python-dotenv |
| Cleaning | pandas |
| Config | PyYAML |
| Database | SQLite (built into Python via `sqlite3`) |
| Analysis | SQL, Jupyter notebooks |
| Dashboard | Power BI Desktop (SQLite via ODBC driver, or the clean CSVs) |
| Scheduling | Windows Task Scheduler (weekly) |
| Testing | pytest |

## 3. Repository Structure
```
job-market-tracker/
├── config/
│   ├── search.yaml
│   ├── skills.yaml
│   └── locations.yaml
├── Data/
│   ├── Raw/            # git-ignored
│   └── Clean/
├── docs/               # PRD.md, TRD.md, IMPLEMENTATION_PLAN.md
├── Notebook/
├── src/
│   ├── init_db.py
│   ├── collect.py
│   ├── clean.py
│   ├── extract_skills.py
│   └── load.py
├── SQL/
│   ├── schema.sql
│   └── analysis_queries.sql
├── Visualizations/
├── Dashboard/
├── tests/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## 4. Data Collection
**Actor:** `blackfalcondata/jobstreet-scraper`

**Base input (per search term):**
```json
{
  "query": "data analyst",
  "country": "PH",
  "maxResults": 20,
  "sortMode": "date",
  "includeDetails": true
}
```
- Confirm exact parameter names and formats against the actor's input schema before coding.
- One run per search term from `config/search.yaml`.
- `includeDetails: true` is required, because skill extraction needs the full description.
- **Test runs:** 20 results per term, incremental mode off.
- **Production runs:** weekly, incremental mode on (only new or changed postings), with a result cap per term.

**Output:** `Data/Raw/jobstreet_<term-slug>_<YYYY-MM-DD>.json`, saved exactly as returned.

**Flags:** `--max-results N` (default 20), `--dry-run` (prints the planned input, no API call).

**Logging:** result count per term, run timestamp, errors.

## 5. Cleaning Rules (`clean.py`)
Input: all raw JSON files. Output: `Data/Clean/jobs_clean.csv`.

1. **Drop personal data first:** `contactName`, `contactEmail`, `contactPhone`, `socialProfiles`, `extractedEmails`, `extractedPhones`, `phoneNumber`, `applyEmail`, and any other contact field.
2. **Deduplicate** on the posting's job ID; keep the latest `collected_date`.
3. **Title normalization** → `title_clean`:
   - lowercase, trim, collapse spaces
   - "jr", "jr.", "junior" → "junior"; "sr", "sr." → "senior"
   - strip noise such as "urgent", "hiring", "wfh" from titles (keep the work arrangement field separate)
4. **Location mapping** using `config/locations.yaml`:
   - `locationState` and `locationSuburb` → `city`, `region`
   - `is_metro_cebu` = city in the Metro Cebu list
   - `is_naga` = city is Naga (Cebu); be careful not to match Naga City, Camarines Sur (check the province/state)
5. **Work arrangement:** use the actor's `workArrangement` field; normalize to `remote`, `hybrid`, `on-site`, `unknown`.
6. **Salary:**
   - use `salaryMin`, `salaryMax`, `salaryCurrency`, `salaryType`
   - convert to monthly PHP: hourly × 176, daily × 22, annual ÷ 12
   - add `has_salary` flag; leave nulls as null (never impute)
   - flag outliers (for example, monthly < ₱8,000 or > ₱300,000) for review rather than deleting them
7. **Dates:** parse `postedDate` to ISO date; add `collected_date` from the raw file name.

## 6. Skill Extraction (`extract_skills.py`)
- Skills and aliases come from `config/skills.yaml`.
- Case-insensitive, whole-word regex matching (so "R" doesn't match every word containing "r"; handle "R" with special patterns like `\bR\b` near "programming" / "RStudio", or accept some noise and document it).
- Output: `job_skills.csv` with `job_id, skill_name`.
- Descriptions stay local and are never loaded into the database or committed.

## 7. Database Schema (SQLite)
```sql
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
```
`load.py` uses upserts (`INSERT OR REPLACE`) so reruns don't create duplicates.

## 8. Analysis Queries (`SQL/analysis_queries.sql`)
One labelled query per business question:
1. Top skills: PH-wide vs Metro Cebu (% of postings mentioning each skill)
2. Salary range by region (median monthly min/max, with salary coverage %)
3. Average salary by skill
4. Work arrangement split, overall and by region
5. Top titles and top hiring companies
6. Naga posting count vs Metro Cebu total
7. Weekly posting volume (by `collected_date` week)

## 9. Dashboard (Power BI)
Pages:
1. **Overview:** total postings, % Metro Cebu, % with salary, weekly trend
2. **Skills:** top skills bar chart, Cebu vs PH comparison
3. **Salary:** ranges by region and by skill (show coverage %)
4. **Location & Work Setup:** region breakdown, remote/hybrid/on-site, Naga callout

Connection: SQLite ODBC driver, or import the clean CSVs if ODBC setup is a problem.

## 10. Security & Config
- `APIFY_TOKEN` lives only in `.env` (git-ignored); `.env.example` documents it.
- `.gitignore`: `.env`, `Data/Raw/`, `Data/jobs.db`, `.venv/`, `__pycache__/`, `.ipynb_checkpoints/`.

## 11. Testing
- `tests/test_clean.py`: title normalization, salary conversion, location flags (especially Naga Cebu vs Naga Camarines Sur), PII columns removed.
- `tests/test_skills.py`: alias matching, whole-word matching.
- Use small fixture JSON files, not real raw data.

## 12. Scheduling
- Windows Task Scheduler runs `collect.py` weekly (for example, Monday 9:00 AM) using the `.venv` Python.
- Check Apify usage after each run for the first month.

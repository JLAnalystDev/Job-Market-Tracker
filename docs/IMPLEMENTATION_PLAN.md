# Implementation Plan
## Job Market Tracker

**Start:** Week of 2026-11-30
**Rule:** start collecting early. Trend charts need weeks of data, so collection runs in the background while the other phases are built.

---

## Phase 0 — Setup (Day 1)
- [ ] Create the folder structure (see TRD Section 3), including `docs/`
- [ ] Add `.gitignore`, `.env.example`, `requirements.txt`
- [ ] Add config files: `search.yaml`, `skills.yaml`, `locations.yaml`
- [ ] Write `SQL/schema.sql` and `src/init_db.py`
- [ ] README skeleton with section headings
- [ ] Create `.venv`, install requirements, run `init_db.py`
- [ ] `git init`, first commit, push to GitHub

**Done when:** `jobs.db` is created from the schema and the repo is on GitHub with no secrets.

## Phase 1 — Collection (Days 1–3)
- [ ] Write `src/collect.py` (Apify client, per-term runs, raw JSON saving, `--max-results`, `--dry-run`)
- [ ] Add `APIFY_TOKEN` to `.env`
- [ ] Run a dry run, then a real test with 20 results per term
- [ ] Check the Apify usage page for the real cost per result
- [ ] **Checkpoint:** inspect the test output
  - How many Metro Cebu postings came back?
  - What % have salary?
  - Do `workArrangement`, `locationState`, `postedDate` look right?
  - Adjust PRD success criteria if volume or salary coverage is low

**Done when:** raw JSON files exist for each term and the checkpoint questions are answered.

## Phase 2 — Scheduling (Day 3)
- [ ] Turn on incremental mode for production runs
- [ ] Set a weekly Windows Task Scheduler job for `collect.py`
- [ ] Confirm the first scheduled run works

**Done when:** collection runs weekly without manual steps.

## Phase 3 — Cleaning (Week 1–2)
- [ ] Explore raw data in `Notebook/01_explore_raw.ipynb`
- [ ] Write `src/clean.py` following TRD Section 5 (PII drop first)
- [ ] Write `tests/test_clean.py`
- [ ] Document every cleaning rule in the README

**Done when:** `jobs_clean.csv` has no PII, no duplicates, and passes tests.

## Phase 4 — Skill Extraction (Week 2)
- [ ] Finalize `skills.yaml` aliases after reading sample descriptions
- [ ] Write `src/extract_skills.py`
- [ ] Write `tests/test_skills.py`
- [ ] Spot-check 20 postings by hand to measure matching accuracy; note it in the README

**Done when:** `job_skills.csv` is produced and spot-check accuracy is documented.

## Phase 5 — Load & Analyze (Week 3)
- [ ] Write `src/load.py` (upserts into SQLite)
- [ ] Write `SQL/analysis_queries.sql` (one query per business question)
- [ ] Explore results in `Notebook/02_analysis.ipynb`
- [ ] Draft key findings

**Done when:** every business question has a working query and a written answer.

## Phase 6 — Dashboard (Week 4)
- [ ] Connect Power BI to SQLite (ODBC) or the clean CSVs
- [ ] Build the 4 pages (TRD Section 9)
- [ ] Export screenshots to `Visualizations/`
- [ ] Save `.pbix` in `Dashboard/`

**Done when:** the dashboard answers all business questions and screenshots are in the repo.

## Phase 7 — Finish & Publish (Week 6+)
- [ ] Wait until at least 6 weekly collections exist, then refresh everything
- [ ] Add the weekly trend chart
- [ ] Complete the README: findings, method, data source & ethics, limitations, how to run
- [ ] Final check: no raw JSON, no descriptions, no tokens, no PII in the repo
- [ ] Pin the repo on GitHub and add it to the resume

**Done when:** a recruiter can understand the project from the README and screenshots in under 2 minutes.

---

## Timeline Summary
| Week | Focus |
|---|---|
| 1 | Setup, collection, scheduling, start cleaning |
| 2 | Cleaning, skill extraction |
| 3 | Load, SQL analysis |
| 4 | Power BI dashboard |
| 5 | Polish, keep collecting |
| 6+ | Final refresh with trend data, publish |

# Product Requirements Document (PRD)
## Job Market Tracker — Data Analyst Roles in the Philippines (Metro Cebu Focus)

**Owner:** JL
**Type:** Data analytics portfolio project (not an application)
**Database:** SQLite
**Last updated:** 2026-11-30

---

## 1. Overview
A data pipeline and dashboard that tracks data analyst job postings in the Philippines, with Metro Cebu as the focus area and Naga City (Cebu) as its own tag. Postings are collected weekly from JobStreet PH, cleaned in Python, stored in SQLite, analyzed with SQL, and presented in a Power BI dashboard.

Unlike a Kaggle project, the dataset is collected by the project itself, grows over time, and requires real cleaning of messy text (titles, salaries, locations, skills buried in descriptions).

## 2. Problem
Students and entry-level job seekers in Cebu don't have a clear picture of:
- which skills local employers actually ask for,
- what data analyst roles pay in Cebu compared with Manila,
- how many roles are remote, hybrid, or on-site,
- whether local demand is growing or shrinking.

Job boards show postings one at a time, not the overall picture.

## 3. Goals
1. Build an end-to-end pipeline: collect → clean → store → analyze → visualize.
2. Answer the business questions in Section 5 with real, self-collected data.
3. Show recruiters skills that Kaggle projects skip: data collection, schema design, text cleaning, and scheduled automation.

### Non-goals
- No web app, login, or user interface.
- No job recommendations or application tracking.
- No republishing of raw job postings or full descriptions.

## 4. Audience
- **Primary:** recruiters and hiring managers reviewing the GitHub repo.
- **Secondary:** fellow students and job seekers in Cebu who want to see local demand.

## 5. Business Questions
1. What are the most in-demand skills for data analyst roles in the Philippines, and how does Metro Cebu differ?
2. What salary ranges do Cebu roles offer compared with Metro Manila and Davao?
3. Which skills are associated with higher salaries?
4. What share of postings are remote, hybrid, or on-site?
5. Which job titles and companies post the most roles?
6. How much demand exists in Naga City itself, and what does that imply (commuting, remote work)?
7. How does posting volume change week by week?

## 6. Scope
### In scope
- Philippines-wide data analyst–type postings from JobStreet PH.
- Search terms: data analyst, business analyst, BI analyst, reporting analyst, data associate.
- Location tagging: Metro Cebu cities, Naga City, Metro Manila, Davao, Remote, Other.
- Skill extraction from descriptions using a keyword/alias list.
- Weekly collection with a capped number of results.

### Out of scope
- Other job boards (possible future extension).
- NLP or machine learning skill extraction (keyword matching only in v1).
- Real-time updates.

## 7. Deliverables
- GitHub repository with the documented structure.
- Collection, cleaning, and loading scripts.
- SQLite database (`jobs.db`, not committed if it contains anything sensitive).
- `SQL/analysis_queries.sql` answering each business question.
- Power BI dashboard (`.pbix`) and screenshots in `Visualizations/`.
- README with findings, method, and limitations.

## 8. Success Criteria
- At least 6 weekly collections completed before the final analysis.
- At least 300 unique postings in the database (adjust if early runs show lower volume).
- Each business question answered by at least one SQL query and one dashboard visual.
- Zero personal data (names, emails, phone numbers) stored or published.
- README explains how to reproduce the pipeline from scratch.

## 9. Data Source & Ethics
- Source: JobStreet Philippines, collected through the third-party Apify actor `blackfalcondata/jobstreet-scraper`.
- This is automated collection from a site without a public API. To keep it responsible:
  - low volume (capped results, weekly cadence),
  - raw JSON and full job descriptions are never committed or published,
  - contact fields (`contactName`, `extractedEmails`, `extractedPhones`, `phoneNumber`, `applyEmail`) are dropped during cleaning,
  - only aggregated findings are shared,
  - the README states openly how the data was collected.

## 10. Constraints
- **Budget:** Apify free plan, about $5 of credit per month with no rollover. The actor lists about $0.01 per run + $0.002 per result.
- **Time:** trend analysis needs several weeks of collection, so collection must start early.
- **Volume:** Cebu-only results may be small, so Philippines-wide collection is required.

## 11. Risks
| Risk | Impact | Mitigation |
|---|---|---|
| Low Cebu/Naga posting volume | Thin dashboard | Collect PH-wide; broaden search terms; frame low volume as a finding |
| Many postings hide salary | Salary analysis is sparse | Measure salary coverage in the first test run; report coverage % honestly |
| Actor changes or breaks | Collection stops | Keep raw JSON; isolate actor-specific field mapping in one function |
| Apify credit runs out | Missed week | Result caps, incremental mode, check usage after each run |
| Site terms restrict scraping | Ethical/legal concern | Low volume, no republishing, aggregated results only |

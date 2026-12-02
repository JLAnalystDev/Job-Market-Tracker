# Job Market Tracker

## Overview

Track data analyst-type job postings in the Philippines, with a focus on Metro Cebu and Naga City, Cebu.

## Project Structure

## Requirements

## Setup

## Data Collection

Search terms and per-location result caps are configured in `config\search.yaml`; `--max-results` overrides every configured cap for a one-off run. Each completed search appends its actor-reported total, saved result count, and `source=run_log` to `Data\search_totals.csv`. If the actor log has no parseable Page 1 total, collection continues, logs a warning, and leaves `total` blank for that run. Use `python src\backfill_totals.py` once to append the supplied historical totals; it skips entries already present.

## Data Cleaning

Run `python src\clean.py` to process every JSON file in `Data\Raw\`. The cleaner drops contact and other listed PII fields before transformation, deduplicates by `jobId` using the latest `scrapedAt`, records all matching search queries in `search_terms`, and adds `first_seen_date` / `last_seen_date` across the raw files. Use `python src\clean.py --jobs-only` to leave the local descriptions file unchanged.

The public clean output is `Data\Clean\jobs_clean.csv`; descriptions and their HTML/Markdown variants are excluded from it. The latest description for each job is written only to `Data\Clean\descriptions_local.csv`, which is git-ignored and intended for local skill extraction.

Titles are lowercased, whitespace-normalized, standardize junior/senior abbreviations, and remove bracketed text, content after `|`, and specified listing noise. Core-role terms and exclusions are configured in `config\title_filters.yaml`. Location data is mapped using `config\locations.yaml`; Naga is tagged separately for Cebu and Camarines Sur, and provincial Bicol postings are assigned to the Bicol region. Salary values are never imputed; hourly, daily, and annual salaries are converted to monthly equivalents, and monthly outliers are flagged. The jobs CSV uses UTF-8 with BOM for spreadsheet compatibility and includes separate `is_core_data_role` and `is_broad_analyst` flags.

## Skill Extraction

Run `python src\extract_skills.py` to read local descriptions from `Data\Clean\descriptions_local.csv` and write `Data\Clean\job_skills.csv` with one `jobId, skill_name` row per detected skill. Aliases and core/broad role exclusions are configured under `config\skills.yaml` and `config\title_filters.yaml`. Matching is case-insensitive and whole-word by default; `R` is case-sensitive (including `RStudio`), and the `Excel` token requires a capital `E`. Descriptions are never copied into the skills output.

## Database and Analysis

Run `python src\load.py` to recreate `Data\jobs.db` from `SQL\schema.sql` and load `Data\Clean\jobs_clean.csv`, `Data\Clean\job_skills.csv`, and `Data\search_totals.csv`. The loader upserts jobs, skills, and job-skill links, ignores unrecognized CSV fields, and never stores descriptions. Run `python src\run_queries.py` to print all labelled analysis queries as tables; pass `--only Q1 Q2` (or any query IDs from Q1 to Q9) to run a subset. SQL uses snake_case database columns corresponding to the cleaned CSV fields.

## Weekly Pipeline

Run `run_weekly.bat` to activate `.venv` and execute collection using the per-location caps, cleaning, skill extraction, and database loading in order. The pipeline stops if collection creates no new raw files and writes a dated log to `logs\pipeline_YYYY-MM-DD.log`; the batch wrapper also appends console output to `logs\run_weekly.log`. Historical totals backfill is a separate one-time operation and is not included in the pipeline.

## Dashboard

## Findings

## Data Source and Ethics

## Limitations

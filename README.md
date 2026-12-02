# Job Market Tracker

## Overview

Track data analyst-type job postings in the Philippines, with a focus on Metro Cebu and Naga City, Cebu.

## Project Structure

## Requirements

## Setup

## Data Collection

## Data Cleaning

Run `python src\clean.py` to process every JSON file in `Data\Raw\`. The cleaner drops contact and other listed PII fields before transformation, deduplicates by `jobId` using the latest `scrapedAt`, and records all matching search queries in `search_terms`. Use `python src\clean.py --jobs-only` to leave the local descriptions file unchanged.

The public clean output is `Data\Clean\jobs_clean.csv`; descriptions and their HTML/Markdown variants are excluded from it. The latest description for each job is written only to `Data\Clean\descriptions_local.csv`, which is git-ignored and intended for local skill extraction.

Titles are lowercased, whitespace-normalized, standardize junior/senior abbreviations, and remove bracketed text, content after `|`, and specified listing noise. Core-role terms and exclusions are configured in `config\title_filters.yaml`. Location data is mapped using `config\locations.yaml`; Naga is tagged separately for Cebu and Camarines Sur, and provincial Bicol postings are assigned to the Bicol region. Salary values are never imputed; hourly, daily, and annual salaries are converted to monthly equivalents, and monthly outliers are flagged. The jobs CSV uses UTF-8 with BOM for spreadsheet compatibility and includes separate `is_core_data_role` and `is_broad_analyst` flags.

## Skill Extraction

Run `python src\extract_skills.py` to read local descriptions from `Data\Clean\descriptions_local.csv` and write `Data\Clean\job_skills.csv` with one `jobId, skill_name` row per detected skill. Aliases and core/broad role exclusions are configured under `config\skills.yaml` and `config\title_filters.yaml`. Matching is case-insensitive and whole-word by default; `R` is case-sensitive (including `RStudio`), and the `Excel` token requires a capital `E`. Descriptions are never copied into the skills output.

## Database and Analysis

## Dashboard

## Findings

## Data Source and Ethics

## Limitations

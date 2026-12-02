# Job Market Tracker

## Overview

Track data analyst-type job postings in the Philippines, with a focus on Metro Cebu and Naga City, Cebu.

## Project Structure

## Requirements

## Setup

## Data Collection

## Data Cleaning

Run `python src\clean.py` to process every JSON file in `Data\Raw\`. The cleaner drops contact and other listed PII fields before transformation, deduplicates by `jobId` using the latest `scrapedAt`, and records all matching search queries in `search_terms`.

The public clean output is `Data\Clean\jobs_clean.csv`; descriptions and their HTML/Markdown variants are excluded from it. The latest description for each job is written only to `Data\Clean\descriptions_local.csv`, which is git-ignored and intended for local skill extraction.

Titles are lowercased, whitespace-normalized, standardize junior/senior abbreviations, and remove bracketed text, content after `|`, and specified listing noise. Location data is mapped using `config\locations.yaml`; Naga is tagged separately only when the province is Cebu. Salary values are never imputed; hourly, daily, and annual salaries are converted to monthly equivalents, and monthly outliers are flagged. `is_relevant` marks matching analyst/data-related titles while excluding data entry, real-time analyst, and customer-service roles.

## Skill Extraction

## Database and Analysis

## Dashboard

## Findings

## Data Source and Ethics

## Limitations

"""Collect JobStreet PH listings using the configured Apify actor."""

import argparse
import json
import logging
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml
from apify_client import ApifyClient
from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
ACTOR_ID = "blackfalcondata/jobstreet-scraper"
LOGGER = logging.getLogger("collect")


def load_search_terms() -> list[str]:
    config_path = ROOT_DIR / "config" / "search.yaml"
    with config_path.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    terms = config.get("search_terms") if isinstance(config, dict) else None
    if not isinstance(terms, list) or not terms:
        raise ValueError(f"{config_path} must define a non-empty search_terms list")
    if any(not isinstance(term, str) or not term.strip() for term in terms):
        raise ValueError(f"{config_path} search_terms must contain non-empty strings")
    return [term.strip() for term in terms]


def build_actor_input(query: str, max_results: int) -> dict[str, Any]:
    return {
        "query": query,
        "country": "PH",
        "maxResults": max_results,
        "sortMode": "date",
        "includeDetails": True,
        "incrementalMode": False,
    }


def term_slug(term: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")
    return slug or "search"


def collect_term(client: ApifyClient, query: str, max_results: int) -> int:
    started_at = datetime.now().astimezone().isoformat(timespec="seconds")
    actor_input = build_actor_input(query, max_results)
    LOGGER.info("Starting query=%r at %s", query, started_at)

    run = client.actor(ACTOR_ID).call(run_input=actor_input)
    if not run or not run.get("defaultDatasetId"):
        raise RuntimeError(f"Apify actor returned no dataset for query {query!r}")

    items = list(client.dataset(run["defaultDatasetId"]).iterate_items())
    output_path = (
        ROOT_DIR
        / "Data"
        / "Raw"
        / f"jobstreet_{term_slug(query)}_{date.today().isoformat()}.json"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as output_file:
        json.dump(items, output_file, ensure_ascii=False, indent=2)
        output_file.write("\n")

    LOGGER.info(
        "Completed query=%r at %s: %d results saved to %s",
        query,
        datetime.now().astimezone().isoformat(timespec="seconds"),
        len(items),
        output_path.relative_to(ROOT_DIR),
    )
    return len(items)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect JobStreet PH job listings.")
    parser.add_argument(
        "--max-results",
        type=int,
        default=20,
        help="Maximum results per search term (default: 20).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned actor inputs without calling Apify.",
    )
    args = parser.parse_args()
    if args.max_results < 1:
        parser.error("--max-results must be at least 1")
    return args


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = parse_args()
    search_terms = load_search_terms()
    load_dotenv(ROOT_DIR / ".env")

    if args.dry_run:
        for term in search_terms:
            print(
                json.dumps(
                    build_actor_input(term, args.max_results),
                    ensure_ascii=False,
                    indent=2,
                )
            )
        LOGGER.info(
            "Dry run complete: %d search terms planned; no API calls made",
            len(search_terms),
        )
        return

    token = os.getenv("APIFY_TOKEN")
    if not token:
        raise RuntimeError(
            "APIFY_TOKEN is missing. Add it to the project .env file before collecting."
        )

    client = ApifyClient(token)
    for term in search_terms:
        collect_term(client, term, args.max_results)


if __name__ == "__main__":
    main()

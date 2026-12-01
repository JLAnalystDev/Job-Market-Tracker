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
DATASET_PAGE_SIZE = 1_000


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


def response_value(response: Any, dict_key: str, attribute: str) -> Any:
    if isinstance(response, dict):
        return response.get(dict_key)
    return getattr(response, attribute, None)


def normalize_dataset_item(item: Any) -> Any:
    if isinstance(item, dict):
        return item
    model_dump = getattr(item, "model_dump", None)
    if callable(model_dump):
        return model_dump(mode="json", by_alias=True)
    raise TypeError(f"Unsupported dataset item type: {type(item).__name__}")


def fetch_dataset_items(client: ApifyClient, dataset_id: str) -> list[Any]:
    dataset = client.dataset(dataset_id)
    items = []
    offset = 0

    while True:
        page = dataset.list_items(offset=offset, limit=DATASET_PAGE_SIZE)
        page_items = response_value(page, "items", "items")
        if not isinstance(page_items, list):
            raise RuntimeError(f"Apify returned an invalid dataset page for {dataset_id}")

        items.extend(normalize_dataset_item(item) for item in page_items)
        offset += len(page_items)
        if len(page_items) < DATASET_PAGE_SIZE:
            return items


def save_dataset_items(items: list[Any], filename_slug: str, label: str) -> int:
    output_path = (
        ROOT_DIR
        / "Data"
        / "Raw"
        / f"jobstreet_{filename_slug}_{date.today().isoformat()}.json"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as output_file:
        json.dump(items, output_file, ensure_ascii=False, indent=2)
        output_file.write("\n")

    LOGGER.info(
        "Completed %s at %s: %d results saved to %s",
        label,
        datetime.now().astimezone().isoformat(timespec="seconds"),
        len(items),
        output_path.relative_to(ROOT_DIR),
    )
    return len(items)


def collect_term(client: ApifyClient, query: str, max_results: int) -> int:
    started_at = datetime.now().astimezone().isoformat(timespec="seconds")
    actor_input = build_actor_input(query, max_results)
    LOGGER.info("Starting query=%r at %s", query, started_at)

    run = client.actor(ACTOR_ID).call(run_input=actor_input)
    dataset_id = response_value(run, "defaultDatasetId", "default_dataset_id")
    if not dataset_id:
        raise RuntimeError(f"Apify actor returned no dataset for query {query!r}")

    items = fetch_dataset_items(client, dataset_id)
    return save_dataset_items(items, term_slug(query), f"query={query!r}")


def collect_run_id(client: ApifyClient, run_id: str) -> int:
    run = client.run(run_id).get()
    dataset_id = response_value(run, "defaultDatasetId", "default_dataset_id")
    if not dataset_id:
        raise RuntimeError(f"Apify run {run_id!r} was not found or has no dataset")

    items = fetch_dataset_items(client, dataset_id)
    return save_dataset_items(
        items,
        term_slug(run_id),
        f"run_id={run_id!r}",
    )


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
    parser.add_argument(
        "--run-id",
        help="Download the dataset from an existing Apify run instead of starting new runs.",
    )
    args = parser.parse_args()
    if args.max_results < 1:
        parser.error("--max-results must be at least 1")
    if args.dry_run and args.run_id:
        parser.error("--dry-run cannot be combined with --run-id")
    return args


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = parse_args()

    if args.dry_run:
        search_terms = load_search_terms()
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

    load_dotenv(ROOT_DIR / ".env")
    token = os.getenv("APIFY_TOKEN")
    if not token:
        raise RuntimeError(
            "APIFY_TOKEN is missing. Add it to the project .env file before collecting."
        )

    client = ApifyClient(token)
    if args.run_id:
        collect_run_id(client, args.run_id)
        return

    for term in load_search_terms():
        collect_term(client, term, args.max_results)


if __name__ == "__main__":
    main()

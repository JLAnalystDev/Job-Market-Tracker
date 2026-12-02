"""Collect JobStreet PH listings using the configured Apify actor."""

import argparse
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from apify_client import ApifyClient
from dotenv import load_dotenv

if __package__:
    from .search_totals import append_search_total_row
else:
    from search_totals import append_search_total_row


ROOT_DIR = Path(__file__).resolve().parents[1]
ACTOR_ID = "blackfalcondata/jobstreet-scraper"
LOGGER = logging.getLogger("collect")
DATASET_PAGE_SIZE = 1_000
DEFAULT_MAX_RESULTS = 20
SEARCH_TOTALS_PATH = ROOT_DIR / "Data" / "search_totals.csv"


@dataclass(frozen=True)
class SearchLocation:
    name: str | None
    max_results: int


def load_search_config() -> tuple[list[str], str, str | None, list[SearchLocation]]:
    config_path = ROOT_DIR / "config" / "search.yaml"
    with config_path.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    if not isinstance(config, dict):
        raise ValueError(f"{config_path} must contain a YAML mapping")

    terms = config.get("search_terms")
    if not isinstance(terms, list) or not terms:
        raise ValueError(f"{config_path} must define a non-empty search_terms list")
    if any(not isinstance(term, str) or not term.strip() for term in terms):
        raise ValueError(f"{config_path} search_terms must contain non-empty strings")

    sort_mode = config.get("sortMode", "relevance")
    if not isinstance(sort_mode, str) or sort_mode not in {"date", "relevance"}:
        raise ValueError(f"{config_path} sortMode must be 'date' or 'relevance'")

    classification = config.get("classification")
    if classification is not None:
        if not isinstance(classification, str) or not classification.strip():
            raise ValueError(f"{config_path} classification must be a non-empty string or null")
        classification = classification.strip()

    locations = config.get(
        "locations",
        [{"name": None, "max_results": DEFAULT_MAX_RESULTS}],
    )
    if not isinstance(locations, list) or not locations:
        raise ValueError(f"{config_path} locations must be a non-empty list")
    parsed_locations = []
    seen_locations = set()
    for location in locations:
        if isinstance(location, dict):
            name = location.get("name")
            max_results = location.get("max_results")
        else:
            name = location
            max_results = DEFAULT_MAX_RESULTS
        if name is not None and (
            not isinstance(name, str) or not name.strip()
        ):
            raise ValueError(
                f"{config_path} location names must be non-empty strings or null"
            )
        if (
            not isinstance(max_results, int)
            or isinstance(max_results, bool)
            or max_results < 1
        ):
            raise ValueError(
                f"{config_path} max_results must be a positive integer for each location"
            )
        normalized_name = name.strip().casefold() if isinstance(name, str) else "ph"
        if normalized_name in seen_locations:
            raise ValueError(f"{config_path} contains duplicate location {name!r}")
        seen_locations.add(normalized_name)
        parsed_locations.append(
            SearchLocation(
                name.strip() if isinstance(name, str) else None,
                max_results,
            )
        )

    return (
        [term.strip() for term in terms],
        sort_mode,
        classification,
        parsed_locations,
    )


def build_actor_input(
    query: str,
    max_results: int,
    sort_mode: str = "relevance",
    classification: str | None = None,
    location: str | None = None,
) -> dict[str, Any]:
    actor_input = {
        "query": query,
        "country": "PH",
        "maxResults": max_results,
        "sortMode": sort_mode,
        "includeDetails": True,
        "incrementalMode": False,
    }
    if classification is not None:
        actor_input["classification"] = classification
    if location is not None:
        actor_input["location"] = location
    return actor_input


def select_search_terms(search_terms: list[str], requested_term: str | None) -> list[str]:
    if requested_term is None:
        return search_terms
    term = requested_term.strip()
    if not term:
        raise ValueError("--term must not be empty")
    return [term]


def select_locations(
    locations: list[SearchLocation],
    requested_location: str | None,
    max_results_override: int | None = None,
) -> list[SearchLocation]:
    selected = locations
    if requested_location is not None:
        requested = requested_location.strip()
        name = None if not requested or requested.casefold() == "ph" else requested
        matching = next(
            (
                location
                for location in locations
                if (
                    location.name.casefold() if location.name is not None else "ph"
                )
                == (name.casefold() if name is not None else "ph")
            ),
            None,
        )
        selected = [
            matching
            if matching is not None
            else SearchLocation(name, DEFAULT_MAX_RESULTS)
        ]

    if max_results_override is not None:
        selected = [
            SearchLocation(location.name, max_results_override)
            for location in selected
        ]
    return selected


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


def save_dataset_items(
    items: list[Any],
    filename_slug: str,
    label: str,
    location: str | None = None,
) -> int:
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H%M")
    output_dir = ROOT_DIR / "Data" / "Raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    location_slug = term_slug(location) if location else "ph"
    filename_stem = f"jobstreet_{filename_slug}_{location_slug}_{timestamp}"
    suffix = 0
    while True:
        collision_suffix = f"_{suffix}" if suffix else ""
        output_path = output_dir / f"{filename_stem}{collision_suffix}.json"
        try:
            with output_path.open("x", encoding="utf-8") as output_file:
                json.dump(items, output_file, ensure_ascii=False, indent=2)
                output_file.write("\n")
        except FileExistsError:
            suffix += 1
            continue
        break

    LOGGER.info(
        "Completed %s at %s: %d results saved to %s",
        label,
        datetime.now().astimezone().isoformat(timespec="seconds"),
        len(items),
        output_path.relative_to(ROOT_DIR),
    )
    return len(items)


def parse_run_total(log_content: Any) -> int | None:
    if isinstance(log_content, bytes):
        log_content = log_content.decode("utf-8", errors="replace")
    if not isinstance(log_content, str):
        return None

    for line in log_content.splitlines():
        if not re.search(r"\bPage\s+1\b", line, re.IGNORECASE):
            continue
        match = re.search(r"\[total:\s*(\d+)\b", line, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def append_search_total(
    term: str,
    location: str | None,
    total: int | None,
    results_saved: int,
) -> None:
    append_search_total_row(
        SEARCH_TOTALS_PATH,
        {
            "collected_date": datetime.now().astimezone().date().isoformat(),
            "term": term,
            "location": term_slug(location) if location else "ph",
            "total": "" if total is None else total,
            "results_saved": results_saved,
            "source": "run_log",
        },
    )


def read_run_total(client: ApifyClient, run_id: str | None) -> int | None:
    if not run_id:
        LOGGER.warning("Actor response has no run ID; storing an empty search total")
        return None
    try:
        log_content = client.run(run_id).log().get()
    except Exception as error:
        LOGGER.warning(
            "Could not read log for run %s; storing an empty search total: %s",
            run_id,
            error,
        )
        return None

    total = parse_run_total(log_content)
    if total is None:
        LOGGER.warning(
            "Could not parse a '[total: N' value from the Page 1 log line for run %s; "
            "storing an empty search total",
            run_id,
        )
    return total


def collect_term(
    client: ApifyClient,
    query: str,
    max_results: int,
    sort_mode: str = "relevance",
    classification: str | None = None,
    location: str | None = None,
) -> int:
    started_at = datetime.now().astimezone().isoformat(timespec="seconds")
    actor_input = build_actor_input(
        query,
        max_results,
        sort_mode,
        classification,
        location,
    )
    LOGGER.info("Starting query=%r location=%r at %s", query, location, started_at)

    run = client.actor(ACTOR_ID).call(run_input=actor_input)
    dataset_id = response_value(run, "defaultDatasetId", "default_dataset_id")
    if not dataset_id:
        raise RuntimeError(f"Apify actor returned no dataset for query {query!r}")

    items = fetch_dataset_items(client, dataset_id)
    results_saved = save_dataset_items(
        items,
        term_slug(query),
        f"query={query!r} location={location!r}",
        location,
    )
    run_id = response_value(run, "id", "id")
    total = read_run_total(client, str(run_id) if run_id else None)
    append_search_total(query, location, total, results_saved)
    return results_saved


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
        default=None,
        help="Override the configured per-location result caps.",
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
    parser.add_argument(
        "--term",
        help="Run only this search term instead of all terms in config/search.yaml.",
    )
    parser.add_argument(
        "--location",
        nargs="?",
        const="ph",
        help="Override configured locations for this run; use 'ph' or omit the value for PH-wide.",
    )
    args = parser.parse_args()
    if args.max_results is not None and args.max_results < 1:
        parser.error("--max-results must be at least 1")
    if args.dry_run and args.run_id:
        parser.error("--dry-run cannot be combined with --run-id")
    if args.run_id and args.term:
        parser.error("--term cannot be combined with --run-id")
    if args.run_id and args.location is not None:
        parser.error("--location cannot be combined with --run-id")
    if args.term is not None and not args.term.strip():
        parser.error("--term must not be empty")
    return args


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = parse_args()

    if args.dry_run:
        search_terms, sort_mode, classification, locations = load_search_config()
        search_terms = select_search_terms(search_terms, args.term)
        locations = select_locations(locations, args.location, args.max_results)
        for term in search_terms:
            for location in locations:
                print(
                    json.dumps(
                        build_actor_input(
                            term,
                            location.max_results,
                            sort_mode,
                            classification,
                            location.name,
                        ),
                        ensure_ascii=False,
                        indent=2,
                    )
                )
        LOGGER.info(
            "Dry run complete: %d term/location combinations planned; no API calls made",
            len(search_terms) * len(locations),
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

    search_terms, sort_mode, classification, locations = load_search_config()
    search_terms = select_search_terms(search_terms, args.term)
    locations = select_locations(locations, args.location, args.max_results)
    for term in search_terms:
        for location in locations:
            collect_term(
                client,
                term,
                location.max_results,
                sort_mode,
                classification,
                location.name,
            )


if __name__ == "__main__":
    main()

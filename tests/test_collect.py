import csv
import json
import re
import sys
from datetime import datetime
from types import SimpleNamespace

from pydantic import BaseModel

from src import collect


class DatasetPage(BaseModel):
    items: list


class DatasetItem(BaseModel):
    job_id: str


class FakeDataset:
    def __init__(self, pages):
        self.pages = pages
        self.offsets = []

    def list_items(self, *, offset, limit):
        self.offsets.append(offset)
        return self.pages.pop(0)


class FakeClient:
    def __init__(self, run, dataset, log_text=""):
        self.run_response = run
        self.dataset_response = dataset
        self.log_text = log_text
        self.actor_calls = 0
        self.run_ids = []
        self.dataset_ids = []

    def actor(self, actor_id):
        self.actor_calls += 1
        return SimpleNamespace(call=lambda **kwargs: self.run_response)

    def run(self, run_id):
        self.run_ids.append(run_id)
        return SimpleNamespace(
            get=lambda: self.run_response,
            log=lambda: SimpleNamespace(get=lambda: self.log_text),
        )

    def dataset(self, dataset_id):
        self.dataset_ids.append(dataset_id)
        return self.dataset_response


def test_collect_term_accepts_pydantic_run_and_dataset_page(tmp_path, monkeypatch):
    dataset = FakeDataset([DatasetPage(items=[DatasetItem(job_id="abc")])])
    client = FakeClient(
        SimpleNamespace(id="run-1", default_dataset_id="dataset-1"),
        dataset,
        "Page 1 [total: 58, pageSize: 20]",
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)
    totals_path = tmp_path / "Data" / "search_totals.csv"
    monkeypatch.setattr(collect, "SEARCH_TOTALS_PATH", totals_path)

    assert collect.collect_term(client, "data analyst", 20) == 1
    output = next((tmp_path / "Data" / "Raw").glob("jobstreet_data-analyst_*.json"))
    assert re.fullmatch(
        r"jobstreet_data-analyst_ph_\d{4}-\d{2}-\d{2}_\d{4}",
        output.stem,
    )
    assert json.loads(output.read_text(encoding="utf-8")) == [{"job_id": "abc"}]
    assert client.dataset_ids == ["dataset-1"]
    with totals_path.open(encoding="utf-8", newline="") as input_file:
        rows = list(csv.DictReader(input_file))
    assert rows[0]["term"] == "data analyst"
    assert rows[0]["location"] == "ph"
    assert rows[0]["total"] == "58"
    assert rows[0]["results_saved"] == "1"
    assert rows[0]["source"] == "run_log"
    assert client.run_ids == ["run-1"]


def test_collect_term_logs_parse_warning_and_writes_blank_total(
    tmp_path,
    monkeypatch,
    caplog,
):
    dataset = FakeDataset([{"items": []}])
    client = FakeClient(
        {"id": "run-2", "defaultDatasetId": "dataset-2"},
        dataset,
        "Page 1 completed without a total",
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)
    totals_path = tmp_path / "Data" / "search_totals.csv"
    monkeypatch.setattr(collect, "SEARCH_TOTALS_PATH", totals_path)

    assert collect.collect_term(client, "data analyst", 20, location="Cebu") == 0

    with totals_path.open(encoding="utf-8", newline="") as input_file:
        rows = list(csv.DictReader(input_file))
    assert rows[0]["location"] == "cebu"
    assert rows[0]["total"] == ""
    assert rows[0]["results_saved"] == "0"
    assert rows[0]["source"] == "run_log"
    assert "Could not parse" in caplog.text


def test_parse_run_total_uses_page_one_only():
    assert collect.parse_run_total(
        "Page 2 [total: 999]\nPage 1 [total: 58, pageSize: 20]"
    ) == 58
    assert collect.parse_run_total("Page 2 [total: 999]") is None


def test_collect_run_id_fetches_existing_run_without_starting_actor(
    tmp_path, monkeypatch
):
    dataset = FakeDataset([{"items": [{"jobId": "abc"}]}])
    client = FakeClient({"defaultDatasetId": "dataset-2"}, dataset)
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)

    assert collect.collect_run_id(client, "run-123") == 1
    output = next((tmp_path / "Data" / "Raw").glob("jobstreet_run-123_*.json"))
    assert json.loads(output.read_text(encoding="utf-8")) == [{"jobId": "abc"}]
    assert client.run_ids == ["run-123"]
    assert client.actor_calls == 0


def test_fetch_dataset_items_reads_multiple_pages_and_supports_dict_page(monkeypatch):
    dataset = FakeDataset(
        [
            {"items": [{"jobId": "1"}, {"jobId": "2"}]},
            DatasetPage(items=[DatasetItem(job_id="3")]),
        ]
    )
    client = FakeClient(None, dataset)
    monkeypatch.setattr(collect, "DATASET_PAGE_SIZE", 2)

    assert collect.fetch_dataset_items(client, "dataset-3") == [
        {"jobId": "1"},
        {"jobId": "2"},
        {"job_id": "3"},
    ]
    assert dataset.offsets == [0, 2]


def test_search_configures_sort_mode_and_optional_classification(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "search.yaml").write_text(
        "sortMode: relevance\n"
        "classification: Information & Communication Technology\n"
        "search_terms:\n"
        "  - data analyst\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)

    terms, sort_mode, classification, locations = collect.load_search_config()

    assert terms == ["data analyst"]
    assert sort_mode == "relevance"
    assert classification == "Information & Communication Technology"
    assert locations == [collect.SearchLocation(None, 20)]
    assert collect.build_actor_input("data analyst", 20, sort_mode, classification) == {
        "query": "data analyst",
        "country": "PH",
        "maxResults": 20,
        "sortMode": "relevance",
        "includeDetails": True,
        "incrementalMode": False,
        "classification": "Information & Communication Technology",
    }


def test_search_config_allows_classification_to_be_unset(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "search.yaml").write_text(
        "sortMode: relevance\nclassification: null\nsearch_terms:\n  - data analyst\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)

    terms, sort_mode, classification, locations = collect.load_search_config()

    assert terms == ["data analyst"]
    assert sort_mode == "relevance"
    assert classification is None
    assert locations == [collect.SearchLocation(None, 20)]
    assert "classification" not in collect.build_actor_input(
        "data analyst",
        20,
        sort_mode,
        classification,
    )


def test_select_search_terms_uses_only_requested_term():
    terms = ["data analyst", "business analyst"]

    assert collect.select_search_terms(terms, None) == terms
    assert collect.select_search_terms(terms, " custom search ") == ["custom search"]


def test_location_config_and_actor_input_include_location_only_when_set(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "search.yaml").write_text(
        "sortMode: relevance\n"
        "classification: null\n"
        "locations:\n"
        "  - name: null\n"
        "    max_results: 20\n"
        "  - name: Cebu\n"
        "    max_results: 100\n"
        "search_terms:\n"
        "  - data analyst\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)

    terms, sort_mode, classification, locations = collect.load_search_config()

    assert terms == ["data analyst"]
    assert locations == [
        collect.SearchLocation(None, 20),
        collect.SearchLocation("Cebu", 100),
    ]
    assert collect.build_actor_input("data analyst", 20, sort_mode, classification) == {
        "query": "data analyst",
        "country": "PH",
        "maxResults": 20,
        "sortMode": "relevance",
        "includeDetails": True,
        "incrementalMode": False,
    }
    assert collect.build_actor_input(
        "data analyst",
        20,
        sort_mode,
        classification,
        "Cebu",
    )["location"] == "Cebu"


def test_location_override_can_select_city_or_ph_and_max_results_override():
    locations = [
        collect.SearchLocation(None, 20),
        collect.SearchLocation("Cebu", 100),
    ]

    assert collect.select_locations(locations, None) == locations
    assert collect.select_locations(locations, "Cebu") == [
        collect.SearchLocation("Cebu", 100)
    ]
    assert collect.select_locations(locations, "ph") == [
        collect.SearchLocation(None, 20)
    ]
    assert collect.select_locations(locations, " PH ", 35) == [
        collect.SearchLocation(None, 35)
    ]
    assert collect.select_locations(locations, "Davao") == [
        collect.SearchLocation("Davao", 20)
    ]


def test_dry_run_uses_per_location_caps_and_command_line_override(
    monkeypatch,
    capsys,
):
    config = (
        ["data analyst"],
        "relevance",
        None,
        [
            collect.SearchLocation(None, 20),
            collect.SearchLocation("Cebu", 100),
        ],
    )
    monkeypatch.setattr(collect, "load_search_config", lambda: config)
    monkeypatch.setattr(sys, "argv", ["collect.py", "--dry-run"])

    collect.main()

    default_caps = re.findall(r'"maxResults": (\d+)', capsys.readouterr().out)
    assert default_caps == ["20", "100"]

    monkeypatch.setattr(
        sys,
        "argv",
        ["collect.py", "--dry-run", "--max-results", "35"],
    )
    collect.main()

    override_caps = re.findall(r'"maxResults": (\d+)', capsys.readouterr().out)
    assert override_caps == ["35", "35"]


def test_save_dataset_items_avoids_same_minute_overwrites(tmp_path, monkeypatch):
    fixed_time = datetime(2026, 12, 1, 16, 5)
    monkeypatch.setattr(
        collect,
        "datetime",
        SimpleNamespace(now=lambda: fixed_time),
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)

    collect.save_dataset_items([{"id": 1}], "data-analyst", "first run")
    collect.save_dataset_items([{"id": 2}], "data-analyst", "second run")

    output_dir = tmp_path / "Data" / "Raw"
    first = output_dir / "jobstreet_data-analyst_ph_2026-12-01_1605.json"
    second = output_dir / "jobstreet_data-analyst_ph_2026-12-01_1605_1.json"
    assert json.loads(first.read_text(encoding="utf-8")) == [{"id": 1}]
    assert json.loads(second.read_text(encoding="utf-8")) == [{"id": 2}]


def test_save_dataset_items_includes_location_in_filename(tmp_path, monkeypatch):
    fixed_time = datetime(2026, 12, 1, 16, 40)
    monkeypatch.setattr(
        collect,
        "datetime",
        SimpleNamespace(now=lambda: fixed_time),
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)

    collect.save_dataset_items([], "data-analyst", "Cebu search", "Cebu")

    output = tmp_path / "Data" / "Raw" / "jobstreet_data-analyst_cebu_2026-12-01_1640.json"
    assert output.exists()

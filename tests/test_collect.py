import json
from pathlib import Path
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
    def __init__(self, run, dataset):
        self.run_response = run
        self.dataset_response = dataset
        self.actor_calls = 0
        self.run_ids = []
        self.dataset_ids = []

    def actor(self, actor_id):
        self.actor_calls += 1
        return SimpleNamespace(call=lambda **kwargs: self.run_response)

    def run(self, run_id):
        self.run_ids.append(run_id)
        return SimpleNamespace(get=lambda: self.run_response)

    def dataset(self, dataset_id):
        self.dataset_ids.append(dataset_id)
        return self.dataset_response


def test_collect_term_accepts_pydantic_run_and_dataset_page(tmp_path, monkeypatch):
    dataset = FakeDataset([DatasetPage(items=[DatasetItem(job_id="abc")])])
    client = FakeClient(
        SimpleNamespace(default_dataset_id="dataset-1"),
        dataset,
    )
    monkeypatch.setattr(collect, "ROOT_DIR", tmp_path)

    assert collect.collect_term(client, "data analyst", 20) == 1
    output = next((tmp_path / "Data" / "Raw").glob("jobstreet_data-analyst_*.json"))
    assert json.loads(output.read_text(encoding="utf-8")) == [{"job_id": "abc"}]
    assert client.dataset_ids == ["dataset-1"]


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

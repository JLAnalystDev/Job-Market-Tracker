import logging
import subprocess

import pytest

from src import run_pipeline


def test_pipeline_stops_after_collection_saves_no_files(tmp_path, monkeypatch):
    executed_scripts = []

    def fake_run(command, **kwargs):
        executed_scripts.append(command[1].split("\\")[-1])
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(run_pipeline.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="saved zero raw files"):
        run_pipeline.run_pipeline(
            root_dir=tmp_path,
            logger=logging.getLogger("test.pipeline.empty"),
        )

    assert executed_scripts == ["collect.py"]


def test_pipeline_runs_steps_in_order_after_collection_saves_files(
    tmp_path,
    monkeypatch,
):
    executed_scripts = []
    collection_args = None
    raw_dir = tmp_path / "Data" / "Raw"

    def fake_run(command, **kwargs):
        nonlocal collection_args
        script = command[1].split("\\")[-1]
        executed_scripts.append(script)
        if script == "collect.py":
            collection_args = command[2:]
            raw_dir.mkdir(parents=True, exist_ok=True)
            (raw_dir / "collected.json").write_text("[]", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(run_pipeline.subprocess, "run", fake_run)

    summary = run_pipeline.run_pipeline(
        root_dir=tmp_path,
        logger=logging.getLogger("test.pipeline.success"),
    )

    assert executed_scripts == [
        "collect.py",
        "clean.py",
        "extract_skills.py",
        "load.py",
    ]
    assert collection_args == []
    assert summary == {"raw_files_collected": 1, "steps_completed": 4}

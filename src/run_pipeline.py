"""Run the weekly collection and processing pipeline in order."""

import logging
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
PIPELINE_STEPS = (
    ("collect", "collect.py"),
    ("clean", "clean.py"),
    ("extract_skills", "extract_skills.py"),
    ("load", "load.py"),
)


def _run_step(root_dir: Path, logger: logging.Logger, name: str, script: str) -> None:
    command = [sys.executable, str(root_dir / "src" / script)]
    logger.info("Starting pipeline step: %s", name)
    result = subprocess.run(
        command,
        cwd=root_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    for line in result.stdout.splitlines():
        logger.info("%s stdout: %s", name, line)
    for line in result.stderr.splitlines():
        logger.info("%s stderr: %s", name, line)
    if result.returncode:
        logger.error("%s failed with exit code %d", name, result.returncode)
        raise RuntimeError(f"Pipeline step {name} failed with exit code {result.returncode}")
    logger.info("Finished pipeline step: %s", name)


def run_pipeline(
    root_dir: Path = ROOT_DIR,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    pipeline_logger = logger or logging.getLogger("job_market_pipeline")
    raw_dir = root_dir / "Data" / "Raw"
    raw_files_before = {path.resolve() for path in raw_dir.glob("*.json")}

    # Leave --max-results unset so collection uses the configured cap per location.
    _run_step(root_dir, pipeline_logger, *PIPELINE_STEPS[0])

    raw_files_after = {path.resolve() for path in raw_dir.glob("*.json")}
    saved_files = raw_files_after - raw_files_before
    if not saved_files:
        pipeline_logger.error("Collection saved zero raw files; stopping pipeline.")
        raise RuntimeError("Collection saved zero raw files; pipeline stopped.")

    for step in PIPELINE_STEPS[1:]:
        _run_step(root_dir, pipeline_logger, *step)

    summary = {
        "raw_files_collected": len(saved_files),
        "steps_completed": len(PIPELINE_STEPS),
    }
    pipeline_logger.info(
        "Pipeline complete: %d raw files collected; %d steps completed.",
        summary["raw_files_collected"],
        summary["steps_completed"],
    )
    return summary


def _configure_logging(root_dir: Path) -> logging.Logger:
    logs_dir = root_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / f"pipeline_{date.today().isoformat()}.log"

    logger = logging.getLogger("job_market_pipeline")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logger = _configure_logging(ROOT_DIR)
    try:
        summary = run_pipeline(ROOT_DIR, logger)
    except Exception:
        logger.exception("Pipeline failed.")
        raise
    print(
        "Pipeline summary: "
        f"{summary['raw_files_collected']} raw files collected; "
        f"{summary['steps_completed']} steps completed."
    )


if __name__ == "__main__":
    main()

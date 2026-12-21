"""Loads data/metrics.yaml, the single source of truth for definitions and thresholds."""

from functools import cache
from pathlib import Path

import yaml

METRICS_FILE = Path(__file__).parent.parent / "data" / "metrics.yaml"


@cache
def definitions() -> dict:
    return yaml.safe_load(METRICS_FILE.read_text(encoding="utf-8"))


def checks() -> dict:
    """The data quality checks, without the overall score."""
    entries = definitions()["data_quality_checks"]
    return {name: entry for name, entry in entries.items() if name != "data_health_score"}


def param(name: str, key: str) -> float:
    """A threshold from the `params` of a metric or a data quality check."""
    document = definitions()
    entry = document["metrics"].get(name) or document["data_quality_checks"][name]
    return entry["params"][key]

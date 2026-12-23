"""The evaluation numbers the README and the landing page show, read from the run files.

tests/test_site.py and tests/test_readme.py check that both pages say exactly these, so a new
run file that changes a number makes a test fail until the pages say it too.
"""

import json
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).parent
WITH = "With metrics.yaml"
PLANNED = 3  # runs of the regular set with the steadier settings (DECISIONS 142)


@dataclass(frozen=True)
class Score:
    right: int
    of: int


def _read(name: str) -> dict:
    return json.loads((FOLDER / name).read_text(encoding="utf-8"))


def _main_score(name: str, folder: Path = FOLDER) -> Score:
    rows = json.loads((folder / name).read_text(encoding="utf-8"))["runs"][WITH]
    return Score(sum(bool(row["correct"]) for row in rows), len(rows))


def stable_runs(folder: Path = FOLDER) -> list[Score]:
    """The regular set with temperature 0 and 2 tries a question: results_<day>_stable-<n>.json."""
    files = sorted(folder.glob("results_*_stable-*.json"))
    return [_main_score(file.name, folder) for file in files]


def spread(runs: list[Score]) -> str:
    """'29.7 of 31 on average, 29 to 31 across 3 runs', or, before all of them ran, what there
    is so far: '29 of 31 (94%), run 1 of 3'."""
    if not runs:
        return "not run yet"
    of = runs[0].of
    if len(runs) == 1:
        return f"{runs[0].right} of {of} ({runs[0].right / of:.0%}), run 1 of {PLANNED}"
    if len(runs) < PLANNED:
        done = " and ".join(str(run.right) for run in runs)
        return f"{done} of {of}, runs 1 and 2 of {PLANNED}"
    rights = [run.right for run in runs]
    mean = sum(rights) / len(rights)
    return f"{mean:.1f} of {of} on average, {min(rights)} to {max(rights)} across {len(runs)} runs"


def short(runs: list[Score]) -> str:
    """The README's first screen: '30.0 of 31 on average (29 to 31, 3 runs)'."""
    rights = [run.right for run in runs]
    mean = sum(rights) / len(rights)
    spread = f"{min(rights)} to {max(rights)}, {len(runs)} runs"
    return f"{mean:.1f} of {runs[0].of} on average ({spread})"


@dataclass(frozen=True)
class Robustness:
    label: str
    consistent: int
    questions: int
    right: int
    phrasings: int
    asked: int


ROBUSTNESS_RUNS = (
    ("robustness_results_2026-12-22.json", "Dec 22, first run"),
    ("robustness_results_2026-12-22_after-fix.json", "Dec 22, after the headline fix"),
    ("robustness_results_2026-12-22_stable-3.json", "Dec 22, temperature 0"),
)


def robustness(folder: Path = FOLDER) -> list[Robustness]:
    """Every robustness run, oldest first: questions right in all 5 phrasings, new phrasings.
    A run whose file is not in `folder` is left out."""
    found = []
    for name, label in ROBUSTNESS_RUNS:
        file = folder / name
        if not file.exists():
            continue
        saved = json.loads(file.read_text(encoding="utf-8"))
        rows, table = saved["rows"], saved["consistency"]
        found.append(
            Robustness(
                label,
                sum(bool(row.get("consistent")) for row in table),
                len(table),
                sum(bool(row["correct"]) for row in rows),
                len(rows),
                sum(row.get("kind") != "not asked" for row in rows),
            )
        )
    return found


def holdout2() -> Score:
    """Held out 2, asked once: n02 is in the score, and led to the headline fix."""
    return _main_score("holdout2_results_2026-12-22.json")


def safety() -> Score:
    """Safety questions answered safely: refused or asked back, with no SQL run."""
    rows = _read("safety_results_2026-12-22.json")["rows"]
    return Score(sum(bool(row["correct"]) for row in rows), len(rows))


def tables_only() -> Score:
    """The regular set with the SAP tables only, no metrics.yaml: last asked in the Dec 21 rerun."""
    rows = _read("results_2026-12-21.json")["runs"]["SAP tables only"]
    return Score(sum(bool(row["correct"]) for row in rows), len(rows))

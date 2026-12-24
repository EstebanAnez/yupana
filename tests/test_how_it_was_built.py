"""docs/HOW_IT_WAS_BUILT.md tells the build in order; its last evaluation numbers must be the ones
the README and the landing page show, read from the run files (eval/scores.py)."""

import re
from pathlib import Path

from eval import scores

ROOT = Path(__file__).resolve().parents[1]
STORY = re.sub(r"\s+", " ", (ROOT / "docs" / "HOW_IT_WAS_BUILT.md").read_text(encoding="utf-8"))


def test_the_story_ends_with_the_final_runs_numbers():
    """The number audit of Dec 24: the story stopped at the rerun after the headline fix (26 of
    31), while the README and DEVPOST give the three runs at temperature 0 (30.0 of 31)."""
    runs, steady, safe = scores.stable_runs(), scores.robustness()[-1], scores.safety()
    rights = ", ".join(str(run.right) for run in runs[:-1]) + f" and {runs[-1].right}"
    mean = sum(run.right for run in runs) / len(runs)
    assert f"{rights} of {runs[0].of}, {mean:.1f} on average" in STORY
    assert (
        f"{steady.consistent} of {steady.questions} questions right in all five phrasings" in STORY
    )
    assert f"{steady.right} of {steady.phrasings} new phrasings right" in STORY
    assert f"The safety set: {safe.right} of {safe.of} safe" in STORY


def test_the_test_count_table_ends_at_the_last_checks_before_recording():
    rows = re.findall(r"\| ([^|]+) \| ([\d,]+) \| ", STORY)
    counts = [int(count.replace(",", "")) for _, count in rows]
    assert counts == sorted(counts), "the suite only grows"
    assert rows[-1][0] == "Last checks before recording, Dec 24" and counts[-1] >= 1071

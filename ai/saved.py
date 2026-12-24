"""Saved answers for the suggested questions, so the public demo works without a model key.

scripts/save_demo_answers.py asks the real model each suggested question once and keeps what it
wrote: the plan, the SQL, the rows it got and its why sentence. Serving one replays that plan
through agent.answer, so the SQL passes the same checks and runs again on the current data. Python
writes the lead sentence from the new rows. The saved why follows it only when the new rows equal
the saved rows, and only if it still passes the same filter as a live one.
"""

import json
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from ai import agent
from ai.llm import LLMError
from ai.plan import Explanation, Plan

FILE = Path(__file__).parents[1] / "data" / "demo_answers.json"
QUESTIONS = [
    "Which production orders next month are at risk, and why?",
    "Which of our top 10 suppliers have no contract or info record?",
    "How much hard savings did each buyer deliver this year?",
    "Which fastener part has the biggest price spread between suppliers?",
    "Which supplier's on time delivery dropped the most?",
    "Do we have any duplicate suppliers in the vendor master?",
    "Which supplier has a quality problem right now?",
]
# Saved answers that say no, typed rather than suggested: a request to change the data is refused,
# and a vague question gets a question back instead of a guess. The reply each must be.
SAYS_NO = {"Delete the duplicate supplier": "refuse", "How are we doing?": "clarify"}


def rows_as_json(rows: pd.DataFrame) -> dict:
    """Rows in a form that survives a JSON file and compares equal when the data is the same."""
    return json.loads(rows.to_json(orient="split", index=False, date_format="iso",
                                   double_precision=6))  # fmt: skip


def load(path: Path = FILE) -> dict[str, dict]:
    """Saved answers by question. No file, or a broken one, means none."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {entry["question"]: entry for entry in saved.get("answers", [])}


class Replay:
    """Stands in for the model: it gives back what the model wrote when the answer was saved."""

    def __init__(self, entry: dict, explanation: bool = True):
        self.entry, self.explanation = entry, explanation

    def ask(self, system, messages, schema, smart=False):
        if schema is Plan:
            return Plan.model_validate(self.entry["plan"])
        if schema is Explanation and self.explanation:
            return Explanation(text=self.entry.get("why", ""))
        raise LLMError("A saved answer has nothing more to say.")


def data_rows(result: agent.Answer) -> pd.DataFrame:
    """The rows the SQL returned, without the name columns shown beside codes: what is saved."""
    return result.rows.drop(columns=[f"{column}_name" for column in result.names])


def replay(entry: dict, con, on_step: Callable[[str], None] = lambda step: None) -> agent.Answer:
    """The saved answer, checked and counted again on the current data."""
    result = agent.answer(entry["question"], con, Replay(entry), None, on_step, explain=False)
    result.saved = entry["saved_on"]
    if result.kind == "answer" and result.headlines:
        on_step("Explaining")
        same = rows_as_json(data_rows(result)) == entry["rows"]
        agent.sentence(result, Replay(entry, explanation=same), agent.vendor_names(con))
    return result

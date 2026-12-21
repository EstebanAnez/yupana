"""Thumbs up or down on an answer, kept in a local file so wrong answers become new questions."""

import json
from datetime import datetime
from pathlib import Path

from ai.agent import Answer, reading

LOG = Path(__file__).parent.parent / "eval" / "feedback.jsonl"


def save(answer: Answer, good: bool, log: Path | None = None) -> None:
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "good": good,
        "question": answer.question,
        "kind": answer.kind,
        "reading": reading(answer.plan) if answer.plan else {},
        "sql": answer.sql,
        "headlines": answer.headlines,
        "message": answer.message,
        "problems": answer.problems,
    }
    with (log or LOG).open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")

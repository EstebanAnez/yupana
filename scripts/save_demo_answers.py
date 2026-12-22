"""Ask the real model each suggested Analyst question once and save its answers.

    uv run python -m scripts.save_demo_answers

    uv run python -m scripts.save_demo_answers --only 1 4   # ask these again, keep the rest

The answers go to data/demo_answers.json: the plan, the SQL, the rows, the model's why sentence,
how many tries the answer took and the model that wrote it. The data is
generated for the date the deployment pins (YUPANA_AS_OF in docs/DEPLOY.md) in a temporary folder,
so the saved rows match what visitors see. The file holds no key and no secret.

An answer is kept only when it is right: the evaluation grades it correct, if the question is one
of eval/questions.yaml, and its totals match the page that shows the same metric, if there is one.
The demo question must also earn the Verified badge. Each question gets up to three tries.

Saved answers are a demo convenience, not a measure of accuracy: only the evaluation measures that.
"""

import argparse
import json
import tempfile
from datetime import date
from pathlib import Path

from ai import agent, llm, saved
from data import gen
from engine import db
from eval import run as evaluation
from ui import verify

AS_OF = date(2026, 12, 20)  # the same date as YUPANA_AS_OF in docs/DEPLOY.md and .env.example
TRIES = 3
MUST_VERIFY = {saved.QUESTIONS[0]}  # the demo question: its answer must earn the Verified badge


class Counted:
    """The real model, counting its calls: a batch of work has a call budget."""

    def __init__(self, model: llm.LLM):
        self.model, self.models, self.calls = model, model.models, 0

    def ask(self, system, messages, schema, smart=False):
        self.calls += 1
        return self.model.ask(system, messages, schema, smart)


def right(question: str, result: agent.Answer, expected, totals: dict) -> bool:
    """The evaluation's grade and the Verified comparison, where each applies."""
    if result.kind != "answer":
        return False
    if expected is not None and not evaluation.grade(expected, result):
        return False
    checked = verify.check(result, totals)
    if question in MUST_VERIFY:
        return checked.passed
    return not checked.checks or checked.passed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", type=int, nargs="*", help="question numbers to ask again, from 1")
    options = parser.parse_args()
    model = Counted(llm.from_env())
    kept = saved.load()
    document = evaluation.load()
    graded = document["as_of"] == AS_OF
    expected = {q["text"]: q["expected"] for q in document["questions"]} if graded else {}
    answers = []
    with tempfile.TemporaryDirectory() as folder:
        gen.write(AS_OF, Path(folder))
        con = db.connect(Path(folder))
        totals = verify.page_totals(con)
        for number, question in enumerate(saved.QUESTIONS, start=1):
            if options.only and number not in options.only and question in kept:
                again = saved.replay(kept[question], con)
                if right(question, again, expected.get(question), totals):
                    answers.append(kept[question])
                    continue
                print(f"  the saved answer is no longer right, asking again: {question}")
            for tries in range(1, TRIES + 1):
                result = agent.answer(question, con, model)
                if right(question, result, expected.get(question), totals):
                    break
                print(f"  try {tries} was not right: {question}")
            else:
                raise SystemExit(f"No right answer in {TRIES} tries: {question}")
            answers.append(
                {
                    "question": question,
                    "saved_on": date.today().isoformat(),
                    "plan": result.plan.model_dump(mode="json"),
                    "sql": result.sql,
                    "rows": saved.rows_as_json(saved.data_rows(result)),
                    "why": result.why,
                    "tries": tries,
                    "model": model.models["fast"],
                }
            )
            print(f"{number}. {len(result.rows)} rows. {question}\n   {result.explanation}")
        con.close()
    document = {"as_of": AS_OF.isoformat(), "model": model.models["fast"], "answers": answers}
    saved.FILE.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    print(f"Saved {len(answers)} answers to {saved.FILE}. Model calls: {model.calls}")


if __name__ == "__main__":
    main()

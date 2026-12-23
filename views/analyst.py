"""Analyst: ask in plain English, get a number with its rows, SQL and definitions (UI.md 6)."""

from datetime import date

import pandas as pd
import streamlit as st

from ai import agent, feedback, llm, saved
from ui import brand, data, drawers, limits, parts, queries, sheets, text, tour, verify

SUGGESTED = saved.QUESTIONS  # each has a saved answer, so they work without a model key
TABLE_WIDTH = 1070  # pixels for an answer's columns in a 1440 pixel window, inside the card
REASONS = {*text.REASONS, ""}
CHIPS_WIDTH = 440  # four reasons side by side, the most a row has
OPEN_WIDTH = 50  # the Open button column
# Short headers for the columns answers use most, so a table fits the card without scrolling.
SHORT = {"AUFNR": "Order", "GSTRP": "Starts", "short_components": "Component",
         "suppliers": "Supplier", "product": "Product"}  # fmt: skip


def _pick(key: str) -> None:
    """A clicked chip becomes the next question."""
    if st.session_state[key]:
        st.session_state["ask"] = st.session_state[key]


def _start_over() -> None:
    st.session_state["chat"] = []


def _rate(key: str, index: int) -> None:
    if st.session_state[key] is not None:
        feedback.save(st.session_state["chat"][index], good=st.session_state[key] == 1)


# -------------------------------------------------------------------- one answer


def _interpretation(answer: agent.Answer) -> None:
    read = agent.reading(answer.plan)
    st.html(
        brand.reading(
            [
                f"metric: {read['metric']}",
                *answer.plan.filters,
                f"by: {read['by']}" if read["by"] else "",
                f"period: {read['period']}" if read["period"] else "",
            ]
        )
    )
    if answer.changed:
        st.caption(f"Changed: {' · '.join(answer.changed)}")


def _chips_width(reasons: pd.Series) -> int:
    """Room for the longest row of reason chips: about 6 pixels a letter, 16 a chip, 6 between."""

    def width(codes: str) -> int:
        words = [text.REASONS[code] for code in codes.split(", ") if code]
        return sum(6 * len(word) + 16 for word in words) + 6 * max(len(words) - 1, 0) + 24

    return min(CHIPS_WIDTH, max(map(width, reasons.fillna("")), default=0))


def _widths(rows: pd.DataFrame, labels: dict[str, str], room: int) -> dict[str, int]:
    """Column widths that keep every column on screen: long texts give up room first."""
    longest = {
        n: max(len(labels[n]), 10)
        if pd.api.types.is_numeric_dtype(rows[n]) or pd.api.types.is_datetime64_any_dtype(rows[n])
        else max(len(labels[n]), *rows[n].fillna("").astype(str).str.len())
        for n in rows
    }
    wanted = {n: 8 * size + 24 for n, size in longest.items() if n != "reasons" or not _chips(rows)}
    room -= _chips_width(rows["reasons"]) if _chips(rows) else 0
    limit = max(wanted.values(), default=0)
    while sum(min(w, limit) for w in wanted.values()) > room and limit > 80:
        limit -= 5
    return {n: min(w, limit) for n, w in wanted.items() if w > limit}


def _chips(rows: pd.DataFrame) -> bool:
    """A reasons column of known codes is drawn as chips."""
    return "reasons" in rows and set(", ".join(rows["reasons"].dropna()).split(", ")) <= REASONS


def _targets(rows: pd.DataFrame) -> list[tuple] | None:
    """What each row opens: its production order at risk, or its supplier."""
    if "AUFNR" in rows and set(rows["AUFNR"]) <= set(data.load(queries.orders_with_details)):
        return [("order", order) for order in rows["AUFNR"]]
    if "LIFNR" in rows and set(rows["LIFNR"]) <= set(data.load(queries.options)["vendor"]):
        return [("supplier", vendor) for vendor in rows["LIFNR"]]
    return None


def _rows(answer: agent.Answer, key: str) -> None:
    known = {column.name: column for column in answer.plan.columns}
    units = {name: column.unit for name, column in known.items()}
    shown, config = answer.rows.copy(), {}
    if len(shown) > 1:  # "At risk: Yes" on every row only repeats the question
        flags = [n for n in shown if pd.api.types.is_bool_dtype(shown[n])]
        same = [n for n in flags if shown[n].nunique() == 1]
        shown = shown.drop(columns=same)
    order = list(shown)  # the supplier right after the item, in view at 1280 px without scrolling
    for name in [n for n in order[1:] if SHORT.get(n) == "Supplier"]:
        order.insert(1, order.pop(order.index(name)))
    shown = shown[order]
    labels = {
        name: SHORT.get(name) or (known[name].label if name in known
                                  else name.replace("_", " ").capitalize())
        for name in shown
    }  # fmt: skip
    targets = _targets(answer.rows)
    room = TABLE_WIDTH - (OPEN_WIDTH if targets else 0)
    widths = _widths(shown, labels, room) if len(shown) else {}
    for name in shown:
        if name == "reasons" and _chips(shown):
            shown[name] = [
                [text.REASONS[code] for code in codes.split(", ") if code]
                for codes in shown[name].fillna("")
            ]
            config[name] = parts.chips_column(
                labels[name], list(text.REASONS.values()), width=_chips_width(answer.rows[name])
            )
            continue
        numeric = pd.api.types.is_numeric_dtype(shown[name])
        dates = pd.api.types.is_datetime64_any_dtype(shown[name])
        unit = known[name].unit if name in known else "number" if numeric else "text"
        if not numeric and unit not in ("date", "text"):
            unit = "text"
        if pd.api.types.is_bool_dtype(shown[name]):
            shown[name], unit = shown[name].map({True: "Yes", False: "No"}), "text"
        elif dates:
            unit = "date"
        elif unit == "percent":
            shown[name] = shown[name] * 100
        config[name] = parts.column(
            unit, labels[name], width=widths.get(name), help=text.SAP_FIELDS.get(name)
        )
    totals = [
        f"{labels.get(h.column, h.label)} "
        f"{agent.show(agent.headline_value(h, answer.rows), units[h.column])}"
        for h in answer.plan.headlines[:2]
        if h.how == "sum" and len(shown) > 1
    ]
    parts.table(
        shown,
        config,
        key=key,
        title=answer.question,
        send_label="Export to Sheets",
        targets=targets,
        total=" · ".join([*totals, text.count(len(shown), "row")]) if totals else "",
        empty="Nothing in the data matches this question.",
    )


def _show(answer: agent.Answer, index: int) -> None:
    if answer.kind == "answer":
        _answer_card(answer, index)
    elif answer.kind == "limit":
        st.info(answer.message, icon=":material/hourglass_bottom:")
    else:
        if answer.saved:
            written = text.day(date.fromisoformat(answer.saved))
            st.caption(f"Saved answer: the model wrote this reply on {written}. The checks ran "
                       "again just now.")  # fmt: skip
        icon = ":material/help:" if answer.kind == "clarify" else ":material/chat_info:"
        st.info(text.md(answer.message), icon=icon)
        if answer.kind == "refuse":
            st.caption(text.READ_ONLY)
        st.feedback("thumbs", key=f"thumbs_{index}", on_change=_rate,
                    args=(f"thumbs_{index}", index))  # fmt: skip
        if answer.saved:
            st.html(brand.spent_line(text.SAVED_NO_CALL))


def _checks(answer: agent.Answer, result: verify.Result) -> list[tuple[bool, str]]:
    """What this answer went through, in words: the SQL checks, then the page comparison."""
    tries = f", on try {answer.attempts}" if answer.attempts > 1 else ""
    lines = [
        (True, f"The SQL is read only and passed the plan checks{tries}."),
        (True, "Every number in the sentence was found in the rows.")
        if agent.grounded(answer)
        else (False, "Some numbers in the sentence were not found in the rows."),
    ]
    for check in result.checks:
        lines.append(
            (
                check.matches,
                f"{check.what.capitalize()}: {check.answer:,.0f} here, {check.page:,.0f} on "
                f"{result.page}.",
            )
        )
    if not result.checks:
        lines.append((True, "No page shows this exact total, so there is nothing to compare."))
    return lines


def _answer_card(answer: agent.Answer, index: int) -> None:
    _interpretation(answer)
    if answer.saved:
        written = text.day(date.fromisoformat(answer.saved))
        st.caption(f"Saved answer: the model wrote this plan on {written}. The SQL ran again just "
                   "now.")  # fmt: skip
    result = verify.check(answer, data.load(queries.page_totals))
    card = st.container(border=True)
    with card, st.container(horizontal=True, vertical_alignment="top"):
        for label, value in answer.headlines:
            st.metric(label, value, width="content")
        badge = brand.verified(result.passed, result.detail, f"totals against {result.page}")
        if badge:
            st.html(f'<div style="text-align:right">{badge}</div>', width="stretch")
    card.container(key=f"yp_say_{index}").markdown(text.md(answer.explanation))
    lines = _checks(answer, result)
    passed = sum(ok for ok, _ in lines)
    tabs = [
        f"Rows ({len(answer.rows)})",
        "SQL",
        f"Definitions used ({len(answer.plan.metrics)})",
        f"Checks ({passed} passed)"
        if passed == len(lines)
        else f"Checks ({passed} of {len(lines)})",
    ]
    rows, sql, used, checked = card.tabs(tabs, key=f"tabs_{index}")
    with checked:
        st.html(brand.check_list(lines))
    with card:
        st.feedback("thumbs", key=f"thumbs_{index}", on_change=_rate,
                    args=(f"thumbs_{index}", index))  # fmt: skip
    with rows:
        _rows(answer, f"answer_{index}")
    with sql:
        st.caption(
            "This is the query that ran, read only. Copy it with the icon at its top right."
            + (f" Try {answer.attempts}: earlier SQL failed a check." if answer.problems else "")
        )
        st.code(answer.sql, language="sql", height=300)
    with used:
        if not answer.plan.metrics:
            st.markdown("This answer lists records. It uses no metric.")
        parts.definition_list(dict.fromkeys(answer.plan.metrics, ""))
    if answer.saved:
        st.html(brand.spent_line(text.SAVED_NO_CALL))
    elif answer.spent:
        st.html(brand.spent_line(text.spent(answer.spent)))


# -------------------------------------------------------------------- the page


def _reply(question: str, model: llm.LLM | None) -> agent.Answer:
    """A saved answer if there is one, else the model's, within the caps (ui/limits.py)."""
    entry = saved.load().get(question.strip())
    line = st.empty()

    def show_step(current: str) -> None:
        done = agent.STEPS.index(current) + 1
        words = f"Counting… {current.lower()} · {done} of {len(agent.STEPS)} steps"
        line.html(brand.loader(done, len(agent.STEPS), words))

    if entry:
        return saved.replay(entry, data.connection(), show_step)
    if model is None:
        return agent.Answer(question, "limit", message=limits.NO_KEY)
    stop = limits.take()
    if stop:
        return agent.Answer(question, "limit", message=stop)
    chat = st.session_state["chat"]
    previous = next((a for a in reversed(chat) if a.kind in ("answer", "clarify")), None)
    return agent.answer(question, data.connection(), model, previous, show_step)


def _actions() -> None:
    st.button("New question", key="new_question", on_click=_start_over,
              help="Forget the earlier questions")  # fmt: skip
    if st.button("Hand off to Sheets", key="hand_off", type="primary",
                 icon=":material/arrow_forward:", icon_position="right"):  # fmt: skip
        sheets.send_workbook(data.connection())


def _suggest(chat: list[agent.Answer], label: str) -> None:
    """The suggested questions not asked yet: they work without the model and its caps."""
    asked = {answer.question for answer in chat}
    left = [question for question in SUGGESTED if question not in asked] or SUGGESTED
    key = f"suggested_{len(chat)}"
    st.pills(label, left, key=key, on_change=_pick, args=(key,))


def _next(chat: list[agent.Answer], model: llm.LLM | None) -> None:
    """Follow up chips that keep the context, or suggested questions when the model can't answer."""
    follow_ups = chat[-1].plan.follow_ups[:3] if chat[-1].plan else []
    if chat[-1].kind == "limit" or model is None:
        _suggest(chat, "Try a suggested question")
    elif follow_ups:
        key = f"follow_{len(chat)}"
        st.pills("Ask next", follow_ups, key=key, on_change=_pick, args=(key,))


def page() -> None:
    chat: list[agent.Answer] = st.session_state.setdefault("chat", [])
    parts.title_row(
        "Analyst",
        "Ask in plain English. Every answer shows its rows, SQL and definitions.",
        step=3,
        actions=_actions,
    )

    model = None
    try:
        model = llm.from_env()
    except llm.NoKey:
        pass  # suggested questions still work: they replay saved answers

    question = st.chat_input("Ask about spend, suppliers, deliveries, quality or builds",
                             max_chars=limits.MAX_CHARS)  # fmt: skip
    question = question or st.session_state.pop("ask", None)
    if not chat and not question:
        st.html(brand.state("Hi. I check the data before I answer.",
                            "Pick a question below, or type your own."))  # fmt: skip
        st.pills("Try one of these", SUGGESTED, key="suggested", on_change=_pick,
                 args=("suggested",))  # fmt: skip

    for index, answer in enumerate(chat):
        st.html(brand.bubble(answer.question))
        with st.chat_message("assistant", avatar=str(brand.MARK)):
            _show(answer, index)
    if question:
        st.html(brand.bubble(question))
        with st.chat_message("assistant", avatar=str(brand.MARK)):
            chat.append(_reply(question, model))
        st.rerun()
    if chat:
        tour.under_answer()
        _next(chat, model)
    drawers.show()


page()

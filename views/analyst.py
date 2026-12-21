"""Analyst: ask in plain English, get a number with its rows, SQL and definitions (UI.md 6)."""

import pandas as pd
import streamlit as st

from ai import agent, feedback, llm
from ui import data, drawers, parts, queries, text

SUGGESTED = [
    "Which production orders next month are at risk, and why?",
    "Which of our top 10 suppliers have no contract or info record?",
    "How much hard savings did each buyer deliver this year?",
    "Which fastener part has the biggest price spread between suppliers?",
    "Which supplier's on time delivery dropped the most?",
    "Do we have any duplicate suppliers in the vendor master?",
]
TABLE_WIDTH = 1080  # pixels for an answer's columns in a 1440 pixel window
REASONS = {*text.REASONS, ""}
CHIPS_WIDTH = 440  # four reasons side by side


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
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown("I read this as:", width="content")
        read = agent.reading(answer.plan)
        for words in (
            f"metric: {read['metric']}",
            *answer.plan.filters,
            f"by: {read['by']}" if read["by"] else "",
            f"period: {read['period']}" if read["period"] else "",
        ):
            if words:
                st.badge(words, color="gray")
    if answer.changed:
        st.caption(f"Changed: {' · '.join(answer.changed)}")


def _column(name: str, unit: str, label: str, width: int | None):
    more = {"width": width, "help": text.SAP_FIELDS.get(name)}
    if unit == "usd":
        return parts.money_column(label, **more)
    if unit == "price":
        return st.column_config.NumberColumn(label, format="$%,.4f", **more)
    if unit == "percent":
        return parts.percent_column(label, **more)
    if unit in ("count", "ppm"):
        return st.column_config.NumberColumn(label, format="%,d", **more)
    if unit in ("days", "points", "number"):
        return st.column_config.NumberColumn(label, format="%,.1f", **more)
    if unit == "date":
        return parts.date_column(label, **more)
    return st.column_config.TextColumn(label, **more)


def _widths(rows: pd.DataFrame, labels: dict[str, str]) -> dict[str, int]:
    """Column widths that keep every column on screen: long texts give up room first."""
    longest = {
        n: max(len(labels[n]), 10)
        if pd.api.types.is_numeric_dtype(rows[n]) or pd.api.types.is_datetime64_any_dtype(rows[n])
        else max(len(labels[n]), *rows[n].astype(str).str.len())
        for n in rows
    }
    wanted = {n: 8 * size + 24 for n, size in longest.items() if n != "reasons"}
    room = TABLE_WIDTH - (CHIPS_WIDTH if "reasons" in rows else 0)
    limit = max(wanted.values(), default=0)
    while sum(min(w, limit) for w in wanted.values()) > room and limit > 110:
        limit -= 10
    return {n: min(w, limit) for n, w in wanted.items() if w > limit}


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
    labels = {
        name: known[name].label if name in known else name.replace("_", " ").capitalize()
        for name in shown
    }
    widths = _widths(shown, labels) if len(shown) else {}
    for name in shown:
        if name == "reasons" and set(", ".join(shown[name].dropna()).split(", ")) <= REASONS:
            shown[name] = [
                [text.REASONS[code] for code in codes.split(", ") if code]
                for codes in shown[name].fillna("")
            ]
            config[name] = parts.chips_column(
                labels[name], list(text.REASONS.values()), width=CHIPS_WIDTH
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
        config[name] = _column(name, unit, labels[name], widths.get(name))
    parts.table(
        shown,
        config,
        key=key,
        targets=_targets(answer.rows),
        empty="Nothing in the data matches this question.",
    )
    if len(shown) > 1:
        totals = [text.count(len(shown), "row")]
        for headline in answer.plan.headlines[:2]:
            if headline.how == "sum":
                total = agent.headline_value(headline, answer.rows)
                totals.append(
                    f"Total {labels[headline.column]} {agent.show(total, units[headline.column])}"
                )
        st.caption(" · ".join(totals))


def _show(answer: agent.Answer, index: int) -> None:
    if answer.kind == "answer":
        _answer_card(answer, index)
    else:
        st.info(text.md(answer.message), icon=":material/chat_info:")
    st.feedback("thumbs", key=f"thumbs_{index}", on_change=_rate, args=(f"thumbs_{index}", index))


def _answer_card(answer: agent.Answer, index: int) -> None:
    _interpretation(answer)
    if answer.headlines:
        with st.container(horizontal=True, gap="large"):
            for label, value in answer.headlines:
                st.metric(label, value, width="content")
    st.markdown(text.md(answer.explanation))
    rows, sql, used = st.tabs(["Rows", "SQL", "Definitions used"], key=f"tabs_{index}")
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


# -------------------------------------------------------------------- the page


def _work(question: str, model: llm.LLM) -> agent.Answer:
    """Ask, and show which step is running."""
    chat = st.session_state["chat"]
    previous = next((a for a in reversed(chat) if a.kind in ("answer", "clarify")), None)
    line = st.empty()

    def show_step(current: str) -> None:
        line.markdown(
            " → ".join(f"**{s}…**" if s == current else f":gray[{s}]" for s in agent.STEPS)
        )

    return agent.answer(question, data.connection(), model, previous, show_step)


def _next(chat: list[agent.Answer], enabled: bool) -> None:
    """Follow up chips that keep the context, and the button that clears it."""
    follow_ups = chat[-1].plan.follow_ups[:3] if chat[-1].plan else []
    with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
        if follow_ups:
            key = f"follow_{len(chat)}"
            st.pills("Ask next", follow_ups, key=key, on_change=_pick, args=(key,),
                     disabled=not enabled)  # fmt: skip
        st.button("New question", icon=":material/restart_alt:", on_click=_start_over,
                  help="Forget the earlier questions")  # fmt: skip


def page() -> None:
    chat: list[agent.Answer] = st.session_state.setdefault("chat", [])
    parts.title_row(
        "Analyst", "Ask in plain English. Every answer shows its rows, SQL and definitions."
    )

    model = None
    try:
        model = llm.from_env()
    except llm.NoKey as error:
        st.info(f"{error} The other pages work without it.", icon=":material/key_off:")

    question = st.chat_input("Ask about spend, suppliers, deliveries, quality or builds",
                             disabled=model is None)  # fmt: skip
    question = question or st.session_state.pop("ask", None)
    if not chat and not question:
        st.pills("Try one of these", SUGGESTED, key="suggested", on_change=_pick,
                 args=("suggested",), disabled=model is None)  # fmt: skip

    for index, answer in enumerate(chat):
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(text.md(answer.question))
        with st.chat_message("assistant", avatar=":material/calculate:"):
            _show(answer, index)
    if question and model:
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(text.md(question))
        with st.chat_message("assistant", avatar=":material/calculate:"):
            chat.append(_work(question, model))
        st.rerun()
    if chat:
        _next(chat, enabled=model is not None)
    drawers.show()


page()

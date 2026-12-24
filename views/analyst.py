"""Analyst: ask in plain English, get a number with its rows, SQL and definitions (UI.md 6)."""

import math
from datetime import date

import pandas as pd
import streamlit as st

from ai import agent, feedback, llm, saved
from ai.entities import entity
from ui import brand, data, drawers, limits, parts, queries, sheets, text, tour, verify

SUGGESTED = saved.QUESTIONS  # each has a saved answer, so they work without a model key
# Pixels for an answer's columns in a 1280 pixel window, inside the card (918 measured in
# Chromium). A wider window stretches them. The server can't know the window, so the narrower
# common laptop width decides.
TABLE_WIDTH = 912
WRAP_ROW = 76  # four lines of text or two of chips: Streamlit wraps a cell only above 64 pixels
# Pixels in the table's font, measured in Chromium: a letter of a name or other words, of an ID,
# number or date (digits are wider), and of a header; and a cell's padding.
LETTER, CODE_LETTER, HEADER_LETTER, PADDING = 6.2, 7.4, 6, 22
REASONS = {*text.REASONS, ""}
CHIPS_WIDTH = 440  # four reasons side by side, the most a row has
OPEN_WIDTH = parts.OPEN_WIDTH  # the Details column of Open buttons
SCORE_HELP = parts.definition("negotiation_priority")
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


def _supplier_names(rows: pd.DataFrame, labels: dict[str, str], name: str) -> bool:
    """A column of supplier names (not LIFNR codes): it never gives up room, so every name in it
    can be read whole."""
    names = rows[name].dropna().astype(str)
    return entity(name, labels[name]) == "supplier" and names.str.contains(r"[A-Za-z]{3}").any()


def _text(values: pd.Series) -> bool:
    """Words, not numbers, dates or yes and no (pandas 3 keeps text as its own string type)."""
    return not (pd.api.types.is_numeric_dtype(values) or pd.api.types.is_bool_dtype(values)
                or pd.api.types.is_datetime64_any_dtype(values))  # fmt: skip


def _plain_words(values: pd.Series) -> bool:
    """Text with spaces in it, which can wrap: a name, not an ID or a code."""
    return _text(values) and values.dropna().astype(str).str.contains(" ").any()


def _one_line(rows: pd.DataFrame, labels: dict[str, str], name: str) -> int:
    """The width of a column with every cell on one line, and its header."""
    header = HEADER_LETTER * len(labels[name]) + PADDING
    values = rows[name]
    if not _text(values):  # $2,636,783 or Dec 30, 2026
        return round(max(header, CODE_LETTER * 11 + PADDING))
    longest = max(values.fillna("").astype(str).str.len().max(), 1)
    letter = LETTER if _plain_words(values) else CODE_LETTER
    return round(max(header, letter * longest + PADDING))


def _wrapped(rows: pd.DataFrame, labels: dict[str, str], name: str, lines: int) -> int:
    """The width that fits each cell of a text column on `lines` lines: never narrower than its
    header or its longest word. Words do not break evenly, so a fifth more."""
    cells = rows[name].fillna("").astype(str)
    word = max((len(w) for cell in cells for w in cell.split()), default=1)
    longest = max(cells.str.len().max(), 1)
    header = HEADER_LETTER * len(labels[name]) + PADDING
    return round(max(header, LETTER * word + PADDING,
                     LETTER * math.ceil(longest / lines) * 1.2 + PADDING))  # fmt: skip


def _chips_two_lines(reasons: pd.Series) -> int:
    """Room for each row's reason chips on at most two lines (sizes as in _chips_width)."""
    widest = 0
    for codes in reasons.fillna(""):
        sizes = [6 * len(text.REASONS[code]) + 16 for code in codes.split(", ") if code]
        if not sizes:
            continue

        def line(chips: list[int]) -> int:
            return sum(chips) + 6 * max(len(chips) - 1, 0)

        widest = max(widest, min(max(line(sizes[:i]), line(sizes[i:]))
                                 for i in range(1, len(sizes) + 1)))  # fmt: skip
    return widest + 24


def _layout(rows: pd.DataFrame, labels: dict[str, str], room: int) -> tuple[dict[str, int], bool]:
    """Column widths that keep every column on screen at 1280 pixels, and whether cells wrap.

    When every cell fits on one line, Streamlit sizes the columns. Otherwise rows hold four lines
    and text wraps: IDs, numbers and dates keep one line, reason chips take two, other text three.
    Supplier names get room for two lines, and if the table is still too wide, for three, which
    still shows every name whole (a row has a line to spare). Only then does other text give up
    room."""
    chips = _chips(rows)
    columns = [n for n in rows if not (n == "reasons" and chips)]
    one_line = {n: _one_line(rows, labels, n) for n in columns}
    if sum(one_line.values()) + (_chips_width(rows["reasons"]) if chips else 0) <= room:
        return {}, False
    widths, flexible, suppliers = {}, {}, {}
    for name in columns:
        if not _plain_words(rows[name]):
            widths[name] = one_line[name]  # an ID, a code, a number or a date
        elif _supplier_names(rows, labels, name):
            widths[name] = _wrapped(rows, labels, name, 2)
            suppliers[name] = _wrapped(rows, labels, name, 3)
        else:
            widths[name] = flexible[name] = _wrapped(rows, labels, name, 3)
    if chips:
        widths["reasons"] = _chips_two_lines(rows["reasons"])
    for name, narrower in suppliers.items():
        over = sum(widths.values()) - room
        if over > 0:
            widths[name] = max(narrower, widths[name] - over)
    over = sum(widths.values()) - room
    if over > 0 and flexible:
        floor = {n: round(HEADER_LETTER * len(labels[n]) + PADDING) for n in flexible}
        spare = sum(max(flexible[n] - floor[n], 0) for n in flexible)
        for name in flexible:
            give = max(flexible[name] - floor[name], 0) * min(over / spare, 1) if spare else 0
            widths[name] = round(flexible[name] - give)
    return widths, True


def _same_everywhere(rows: pd.DataFrame) -> list[str]:
    """Text columns with one value in every row of several: they only repeat it, so the table
    says it once above the rows instead (the export keeps them)."""
    if len(rows) < 2:
        return []
    return [n for n in rows if _text(rows[n]) and n != "reasons"
            and rows[n].notna().all() and rows[n].astype(str).nunique() == 1]  # fmt: skip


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


def _frame(answer: agent.Answer) -> tuple[pd.DataFrame, dict[str, str]]:
    """The answer's rows as the table shows them, in their order, and the header of each."""
    known = {column.name: column for column in answer.plan.columns}
    shown = answer.rows.copy()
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
    return shown, labels


def _rows(answer: agent.Answer, key: str) -> None:
    known = {column.name: column for column in answer.plan.columns}
    units = {name: column.unit for name, column in known.items()}
    (shown, labels), config = _frame(answer), {}
    scores = answer.plan._out_of_100  # a 0 to 100 score says its scale in its header
    labels |= {
        n: f"{labels[n]} (0 to 100)" for n in scores if n in labels and "100" not in labels[n]
    }
    targets = _targets(answer.rows)
    room = TABLE_WIDTH - (OPEN_WIDTH if targets else 0)
    once = _same_everywhere(shown)
    widths, wrap = _layout(shown.drop(columns=once), labels, room) if len(shown) else ({}, False)
    points = agent.point_changes(answer.plan)
    for name in shown:
        if name == "reasons" and _chips(shown):
            shown[name] = [
                [text.REASONS[code] for code in codes.split(", ") if code]
                for codes in shown[name].fillna("")
            ]
            config[name] = parts.chips_column(
                labels[name],
                list(text.REASONS.values()),
                width=widths.get(name, _chips_width(answer.rows[name])),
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
        elif name in points:
            shown[name], unit = shown[name] * 100, "pts"
        elif unit == "percent":
            shown[name] = shown[name] * 100
        config[name] = parts.column(
            unit, labels[name], width=widths.get(name),
            help=SCORE_HELP if name in scores else text.SAP_FIELDS.get(name),
        )  # fmt: skip
    totals = [
        f"{labels.get(h.column, h.label)} "
        f"{agent.show(agent.headline_value(h, answer.rows), units[h.column])}"
        for h in answer.plan.headlines[:2]
        if h.how == "sum" and len(shown) > 1
    ]
    if once:
        same = " · ".join(f"{labels[n]} {shown[n].iloc[0]}" for n in once)
        st.caption(text.md(f"In every row: {same}"))
    parts.table(
        shown,
        config,
        key=key,
        title=answer.question,
        send_label="Export to Sheets",
        targets=targets,
        total=" · ".join([*totals, text.count(len(shown), "row")]) if totals else "",
        empty="Nothing in the data matches this question.",
        row_height=WRAP_ROW if wrap else parts.ROW_HEIGHT,
        hidden=once,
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


def _turn() -> bool:
    return bool(st.session_state.get(tour.YOUR_TURN))


def _same_question(words: str) -> str:
    """A question without case, punctuation or extra spaces, to see that two are the same."""
    return " ".join("".join(c if c.isalnum() else " " for c in words.lower()).split())


def fresh_follow_ups(chat: list[agent.Answer]) -> list[str]:
    """The last answer's follow ups, without a question already asked here: neither the one just
    asked nor one the Analyst declined (refused, asked back about, or could not answer)."""
    if not chat or chat[-1].plan is None:
        return []
    asked = {_same_question(answer.question) for answer in chat}
    chips = [c for c in chat[-1].plan.follow_ups if _same_question(c) not in asked]
    return list(dict.fromkeys(chips))[:3]


def _your_turn() -> None:
    """Right after the tour, one line above the chips; a question, chip or typed, hides it."""
    if st.session_state.get(tour.YOUR_TURN):
        st.html(brand.your_turn(tour.TURN))


def _next(chat: list[agent.Answer], model: llm.LLM | None) -> None:
    """Follow up chips that keep the context, or suggested questions when the model can't answer
    (and right after the tour, when there is no follow up to offer)."""
    follow_ups = fresh_follow_ups(chat)
    if chat[-1].kind == "limit" or model is None or (not follow_ups and _turn()):
        _your_turn()
        _suggest(chat, "Try a suggested question")
    elif follow_ups:
        _your_turn()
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
    if question:
        st.session_state.pop(tour.YOUR_TURN, None)
    if not chat and not question:
        st.html(brand.state("Hi. I check the data before I answer.",
                            "Pick a question below, or type your own."))  # fmt: skip
        _your_turn()
        st.pills("Try one of these", SUGGESTED, key="suggested", on_change=_pick,
                 args=("suggested",))  # fmt: skip

    for index in tour.drawing_order(chat):
        st.html(brand.bubble(chat[index].question))
        with st.chat_message("assistant", avatar=str(brand.MARK)):
            _show(chat[index], index)
        if index == tour.answer_index(chat):
            tour.under_answer()
    if question:
        st.html(brand.bubble(question))
        with st.chat_message("assistant", avatar=str(brand.MARK)):
            chat.append(_reply(question, model))
        st.rerun()
    if chat:
        tour.show_top()
        _next(chat, model)
    tour.show_end()
    drawers.show()


page()

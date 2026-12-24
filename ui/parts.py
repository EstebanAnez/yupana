"""Building blocks shared by every page: title row, KPIs, tables, totals and definitions."""

import hashlib
import re
from collections.abc import Callable, Sequence

import pandas as pd
import streamlit as st

from engine.config import definitions
from ui import brand, data, motion, queries, sheets, text

ROW_HEIGHT = 32
OPEN_WIDTH = 64  # the "Details" column of Open buttons: its header shows whole
OWNER_WIDTH = {False: 75, True: 115}  # wider when it starts with a buyer's name
STATUSES = ["Open", "In progress", "Done"]


def definition(name: str) -> str:
    """Plain definition of a metric or a data quality check, from data/metrics.yaml."""
    document = definitions()
    entry = document["metrics"].get(name) or document["data_quality_checks"][name]
    return entry["description"]


def why_it_matters(check: str) -> str:
    why = definitions()["data_quality_checks"][check]["why_it_matters"]
    return f"{why[0].upper()}{why[1:]}."


def why_short(check: str) -> str:
    """One line on a check card: the in_short of the check in metrics.yaml."""
    return definitions()["data_quality_checks"][check]["in_short"]


def title_row(
    title: str,
    answers: str,
    step: int = 0,
    actions: Callable[[], None] | None = None,
):
    """Step eyebrow (pages 1 to 3), the title with the page's question, and the page's buttons.

    `actions` draws the buttons on the right: at most one primary button, the one that moves the
    demo flow forward. Returns the place of the buttons, for a page that knows them only later.
    The data date sits above the title on every page, since the sidebar folds away on a phone.
    """
    touring = "tour" in st.session_state  # the tour card shows the steps then, not the page too
    st.html(brand.header(as_of(), 0 if touring else step))
    left, right = st.columns([3, 2], vertical_alignment="center")
    with left:
        st.markdown(f"# {title}")
        st.markdown(answers)
    slot = right.container(horizontal=True, horizontal_alignment="right")
    if actions:
        with slot:
            actions()
    return slot


def as_of() -> str:
    """The date of the data, "Dec 20, 2026": every "next 30 days" counts from it."""
    return text.day(data.load(queries.health_card)["as_of"])


def say(sentence: str, sources: Sequence[str], badge: str = "") -> None:
    """The analyst sentence that answers the page's question, built by the page from the engine."""
    with st.container(key="yp_say"):  # the tour rings it by this key
        st.html(brand.say(sentence, list(sources), badge))


def next_page(label: str, page: str, key: str, quiet: bool = False) -> None:
    """The one primary button of a page: it opens the next page of the demo flow. Not during the
    tour, whose card has its own next button: two next buttons with two labels leave a visitor
    unsure which one the tour wants. `quiet` makes it secondary, while another button on screen
    is the one to press (the welcome card's tour)."""
    if "tour" in st.session_state:
        return
    if st.button(label, key=key, type="secondary" if quiet else "primary",
                 icon=":material/arrow_forward:", icon_position="right"):  # fmt: skip
        st.switch_page(page)


def _entry(source: str) -> dict:
    """The metrics.yaml entry a KPI's source names, or nothing when it names tables."""
    document = definitions()
    return document["metrics"].get(source) or document["data_quality_checks"].get(source) or {}


def how(math: str, rows: pd.DataFrame | None = None, sql: str = "") -> dict:
    """The "ƒx how?" popover of a KPI (POLISH.md 5.1): the arithmetic with the engine's values,
    the rows behind the number with plain column names, and the SQL that ran. The formula and the
    input tables come from metrics.yaml through the KPI's source."""
    return {"how": {"math": math, "rows": rows, "sql": sql}}


def _how(kpi: dict, source: str, found: dict) -> None:
    label = str(kpi["label"])
    entry = _entry(source)
    formula = entry.get("formula") or entry.get("rule") or kpi.get("help") or ""
    tables = entry.get("tables") or []
    rows, slug = found["rows"], re.sub(r"\W+", "_", label.lower())
    with st.popover("ƒx how?", type="tertiary", key=f"yp_how_{slug}"):
        st.markdown(f"**{text.md(label)} · how it's calculated**")
        st.html(f'<div class="yp-how">{brand.e(" ".join(formula.split()))}'
                f"<b>= {brand.e(found['math'])}</b></div>")  # fmt: skip
        inputs = ", ".join(tables) or source
        if rows is not None:
            inputs += f" · {text.count(len(rows), 'row')}"
        st.caption(f"Inputs: {inputs}")
        if rows is not None and len(rows):
            st.session_state.setdefault("yp_rows", {})[slug] = (label, rows)
            st.button(f"Open the {text.count(len(rows), 'row')}", key=f"yp_how_rows_{slug}",
                      on_click=_open_rows, args=(slug,))  # fmt: skip
        if found["sql"]:
            st.caption("Copy SQL with the icon at the top right of the query.")
            st.code(found["sql"], language="sql", height=140)


def _open_rows(slug: str) -> None:
    st.session_state["drawer"] = ("rows", slug)


def kpi_row(kpis: Sequence[dict]) -> None:
    """At most four cards, the most important first. Each dict goes to st.metric, except "note"
    (a gray line of context), "source" (the definition or tables, in mono) shown under it, and
    "how" (see how())."""
    counted = st.session_state.setdefault("yp_counted", set())
    for index, (column, kpi) in enumerate(zip(st.columns(4), kpis, strict=False)):
        kpi = dict(kpi)
        words, source = kpi.pop("note", ""), kpi.pop("source", "")
        found = kpi.pop("how", None)
        key = "yp_kpi_" + re.sub(r"\W+", "_", str(kpi["label"]).lower()) if index == 0 else None
        with column, st.container(border=True, height="stretch", gap="xxsmall", key=key):
            if key and kpi["label"] not in counted:  # the headline counts up once per visit
                counted.add(kpi["label"])
                if css := motion.count_up(key, str(kpi["value"])):
                    st.html(f"<style>{css}</style>")
            st.metric(**kpi)
            lines = f'<div class="yp-kpi-note">{brand.e(words)}</div>' if words else ""
            lines += f'<div class="yp-mono">{brand.e(source)}</div>' if source else ""
            if lines:
                st.html(lines)
            if found:
                _how(kpi, source, found)


def note(words: str) -> dict:
    """A gray line under a KPI: context, not a change."""
    return {"note": words}


def definition_list(metrics: dict[str, str]) -> None:
    """Definition from metrics.yaml for each metric name, with its SQL when there is one."""
    document = definitions()
    for name, sql in metrics.items():
        entry = document["metrics"].get(name) or document["data_quality_checks"][name]
        st.markdown(f"**{name}** · {entry['description']}")
        detail = entry.get("formula") or entry.get("rule")
        if detail:
            st.caption(detail)
        if sql:  # full height and wrapped: a box that scrolls cannot be reached by keyboard
            st.code(sql, language="sql", wrap_lines=True)


def how_calculated(metrics: dict[str, str]) -> None:
    """Trust footer under every computed figure that matters."""
    with st.expander("How this was calculated", icon=":material/function:"):
        definition_list(metrics)


# -------------------------------------------------------------------- tables


def _open(click_key: str, targets: list[tuple]) -> None:
    st.session_state["drawer"] = targets[st.session_state[click_key]["row"]]


def _save_edits(editor_key: str, records: list[str]) -> None:
    tracker = st.session_state.setdefault("tracker", {})
    for row, edits in st.session_state[editor_key]["edited_rows"].items():
        tracker.setdefault(records[int(row)], {}).update(edits)


def _plain(frame: pd.DataFrame, config: dict) -> pd.DataFrame:
    """The table as shown: same columns, plain English headers, lists as text."""
    labels = {name: (column.get("label") or name) for name, column in config.items()}
    out = frame[[c for c in frame if c in config]].copy()
    for name in out:
        if out[name].map(lambda v: isinstance(v, list)).any():
            out[name] = out[name].map(lambda v: "; ".join(str(x) for x in v))
    return out.rename(columns=labels)


def table(
    frame: pd.DataFrame,
    config: dict,
    key: str,
    targets: list[tuple] | None = None,
    records: Sequence[str] | None = None,
    statuses: Sequence[str] = STATUSES,
    total: str = "",
    empty: str = "Nothing to show.",
    rows: int = 10,
    owners: Sequence[str] | None = None,
    title: str = "",
    send: Callable[[], None] | None = None,
    send_label: str = "Send to Sheets",
    row_height: int = ROW_HEIGHT,
    hidden: Sequence[str] = (),
) -> None:
    """A dense table with an optional "Open" button per row and Owner and Status columns.

    `targets` holds what each row opens in the drawer. `records` turns on Owner and Status and gives
    the key they are remembered by; `owners` fills Owner until someone types another name. `total`
    is the totals line under the table, and `rows` how many show before the table scrolls.
    "Send to Sheets" writes the same columns as the CSV to a tab named after `title`, unless `send`
    does something else (the fix list refreshes the whole workbook). Columns in `hidden` are not
    drawn but stay in the CSV and Sheets. A `row_height` over 64 pixels lets text wrap in a cell.
    """
    if frame.empty:
        st.info(empty, icon=":material/check_circle:")
        return
    shown = frame[[c for c in config if c in frame]].copy()
    config = dict(config)
    if records is not None:
        tracker = st.session_state.get("tracker", {})
        shown["Owner"] = [
            tracker.get(r, {}).get("Owner", owner)
            for r, owner in zip(records, owners or [""] * len(shown), strict=True)
        ]
        shown["Status"] = [tracker.get(r, {}).get("Status", statuses[0]) for r in records]
        config["Owner"] = st.column_config.TextColumn(
            "Owner",
            width=OWNER_WIDTH[owners is not None],
            help="Type a name. Kept for this session and in the CSV.",
        )
        config["Status"] = st.column_config.SelectboxColumn(
            "Status",
            options=list(statuses),
            required=True,
            width=78 if statuses is STATUSES else 95,
        )
    plain = _plain(shown, config)  # what the CSV and Sheets get: the columns as shown
    file = plain.to_csv(index=False).encode("utf-8-sig")
    name = title or key.replace("_", " ").capitalize()
    if targets is not None:
        shown.insert(0, "open", "Open")
        config["open"] = st.column_config.ButtonColumn(
            "Details", width=OPEN_WIDTH, help="Open this row in the side panel", type="tertiary",
            key=f"{key}_open", on_click=_open, args=(f"{key}_open", targets),
        )  # fmt: skip
    height = "content" if len(shown) <= rows else row_height * rows + ROW_HEIGHT + 3
    settings = {
        "column_config": config, "hide_index": True, "row_height": row_height, "height": height,
        "placeholder": "–", "column_order": [c for c in shown if c not in hidden],
    }  # fmt: skip
    if records is None:
        st.dataframe(shown, key=key, **settings)
    else:
        locked = [c for c in shown if c not in ("Owner", "Status")]
        # Streamlit keeps edits by row number, so a different list of records needs its own editor.
        key += "_" + hashlib.md5("|".join(records).encode()).hexdigest()[:8]
        st.session_state.setdefault("yp_editors", set()).add(key)  # Demo reset clears them
        st.data_editor(
            shown, key=key, disabled=locked, on_change=_save_edits, args=(key, list(records)),
            **settings,
        )  # fmt: skip
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="right"):
        st.markdown(text.md(f"**Total** · {total}") if total else text.count(len(shown), "row"))
        st.download_button(
            "Download CSV", file, file_name=f"{key}.csv", mime="text/csv", key=f"{key}_csv",
            icon=":material/download:", type="tertiary", on_click="ignore",
        )  # fmt: skip
        clicked = st.button(send_label, key=f"{key}_sheets", icon=":material/table_view:",
                            type="tertiary")  # fmt: skip
    if clicked:
        if send is None:
            as_of = text.day(data.load(queries.options)["as_of"])
            sheets.send_table(name, plain, f"{name} · data as of {as_of}")
        else:
            send()


def money_column(label: str, help: str | None = None, **kwargs):
    return st.column_config.NumberColumn(label, format="$%,d", help=help, **kwargs)


def percent_column(label: str, help: str | None = None, **kwargs):
    """Expects values already multiplied by 100."""
    return st.column_config.NumberColumn(label, format="%.1f%%", help=help, **kwargs)


def date_column(label: str, help: str | None = None, **kwargs):
    return st.column_config.DateColumn(label, format="MMM D, YYYY", help=help, **kwargs)


def column(unit: str, label: str, **kwargs):
    """The column format for a unit, for tables whose columns are not known in advance."""
    if unit == "usd":
        return money_column(label, **kwargs)
    if unit == "percent":
        return percent_column(label, **kwargs)
    if unit == "date":
        return date_column(label, **kwargs)
    formats = {"price": "$%,.4f", "count": "%,d", "ppm": "%,d", "pts": "%+.1f pts"}
    if unit in ("days", "points", "number", *formats):  # pts: a change of a rate, times 100
        return st.column_config.NumberColumn(label, format=formats.get(unit, "%,.1f"), **kwargs)
    return st.column_config.TextColumn(label, **kwargs)


def chips_column(label: str, chips: Sequence[str], help: str | None = None, **kwargs):
    """Colored chips: color and word together. The first words decide the color (text.py)."""
    chips = list(dict.fromkeys(chips))
    return st.column_config.MultiselectColumn(
        label, options=chips, color=[text.chip_color(c) for c in chips], help=help, **kwargs
    )


def as_chips(values) -> list[list[str]]:
    """A column of words as one chip per row (empty rows get none), for chips_column."""
    return [[v] if isinstance(v, str) and v not in ("", "–") else [] for v in values]

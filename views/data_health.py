"""Data health: can we trust the data?"""

import streamlit as st

from ui import charts, data, drawers, parts, queries, sheets, text
from ui.filters import filter_bar

FIX_STATUSES = ["Open", "Fixed in SAP", "Not an error"]


def page() -> None:
    parts.title_row(
        "Data health", "Can we trust the data? Four checks run on the raw SAP tables first."
    )
    kpis = st.container()
    filters = filter_bar(note="filters apply to the fix list, not to the score")
    health = data.load(queries.data_health, filters)
    score, stake, checks = health["score"], health["stake"], health["checks"]
    failing = sum(c["count"] > 0 for c in checks.values())

    with kpis:
        parts.kpi_row(
            [
                {
                    "label": "Health score",
                    "value": text.percent(score["score"]),
                    "help": parts.definition("data_health_score"),
                }
                | parts.note(f"{score['total_lines']:,} PO lines, 12 months"),
                {
                    "label": "Flagged lines",
                    "value": f"{score['flagged_lines']:,}",
                    "help": "PO lines that fail at least one check, each counted once.",
                }
                | parts.note("Last 12 months"),
                {
                    "label": "Spend at stake",
                    "value": text.money(stake["spend_at_stake"]),
                    "help": parts.definition("spend_at_stake"),
                }
                | parts.note(f"{text.money(stake['expected_spend'])} at expected prices"),
                {
                    "label": "Checks failing",
                    "value": f"{failing} of {len(checks)}",
                    "help": "A check fails when it flags at least one record.",
                }
                | parts.note("Details below"),
            ]
        )

    _check_cards(checks)
    _duplicate_callout(health["rank"])
    _fix_list(health["fixes"])

    totals = health["by_buyer"].sum(axis=1)
    title = f"{totals.index[-1]} has the most PO lines to fix: {totals.iloc[-1]} of {totals.sum()}"
    fig = charts.records_by_buyer(health["by_buyer"], text.CHECKS)
    charts.draw(fig, title, key="records_by_buyer", height=330)
    parts.how_calculated(health["sql"])
    drawers.show()


def _check_cards(checks: dict) -> None:
    for column, (name, check) in zip(st.columns(len(checks)), checks.items(), strict=True):
        with column, st.container(border=True, height="stretch", gap="xsmall"):
            state = "🔴 Fail" if check["count"] else "🟢 OK"
            st.markdown(f"**{text.CHECKS[name]}** · {state}")
            noun = "record" if name == "duplicate_vendor" else "line"
            stake = f"**{text.count(check['count'], noun)}**, {text.money(check['spend_at_stake'])}"
            if check["expected_spend"] is None:
                stake += " at stake"
            else:
                stake += f" as keyed, {text.money(check['expected_spend'])} expected"
            st.markdown(text.md(stake))
            st.caption(parts.why_it_matters(name))


def _duplicate_callout(rank) -> None:
    if rank.empty:
        return
    merged = rank.iloc[0]
    before = " and ".join(f"#{r}" for r in rank["rank_before"])
    amounts = " + ".join(text.money(s) for s in rank["spend_before"])
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        st.markdown(
            text.md(
                f":material/merge: **{merged['NAME1']} appears twice.** Merged, it moves from "
                f"{before} to **#{merged['rank_after']}** by 12 month spend "
                f"({amounts} = {text.money(merged['spend_after'])})."
            ),
            width="stretch",
        )
        if st.button("Open duplicate", key="open_duplicate"):
            st.session_state["drawer"] = ("record", "duplicate_vendor", None, None)


def _fix_list(fixes) -> None:
    keyed, expected = queries.fix_list_totals(fixes)
    st.markdown("#### Fix list")
    shown = fixes.assign(check_label=fixes["check"].map(text.CHECKS))
    records = shown[["check", "EBELN", "EBELP"]].to_dict("records")
    parts.table(
        shown,
        {
            "check_label": st.column_config.TextColumn("Check", width=115),
            "record": st.column_config.TextColumn(
                "Record",
                help="PO number and item (EKPO.EBELN, EBELP), or supplier (LFA1.LIFNR)",
                width=112,
            ),
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=195),
            "issue": st.column_config.TextColumn("Issue", width=195),
            "fix": st.column_config.TextColumn("Suggested fix", width=155),
            "spend": parts.money_column(
                "At stake", help="Spend as keyed: NETPR x MENGE / PEINH", width=90
            ),
            "expected_spend": parts.money_column(
                "Expected", help="The same line at the usual price for the part", width=85
            ),
        },
        key="fix_list",
        targets=[
            ("record", r["check"], None, None)
            if r["check"] == "duplicate_vendor"
            else ("record", r["check"], r["EBELN"], int(r["EBELP"]))
            for r in records
        ],
        records=[
            f"{check}:{record}"
            for check, record in zip(fixes["check"], fixes["record"], strict=True)
        ],
        statuses=FIX_STATUSES,
        owners=list(fixes["buyer_name"]),
        send=lambda: sheets.send_workbook(data.connection()),
        send_label="Send fix list to Sheets",
        total=f"{text.count(len(fixes), 'record')} · {text.money(keyed)} as keyed · "
        f"{text.money(expected)} expected, each PO line counted once",
        empty="No flagged records match these filters.",
        rows=8,
    )


page()

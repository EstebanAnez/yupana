"""Data health: can we trust the data?"""

import streamlit as st

from engine import upload
from ui import brand, charts, data, drawers, parts, queries, sentences, sheets, text, tour
from ui import upload as own_file
from ui.filters import filter_bar

FIX_STATUSES = ["Open", "Fixed in SAP", "Not an error"]


def _actions(welcome: bool) -> None:
    """While the welcome card shows, its "Take the 60 second tour" is the one primary button."""
    parts.next_page("Next: supply risk", "views/supply_risk.py", key="next_supply_risk",
                    quiet=welcome)  # fmt: skip


def page() -> None:
    welcome = tour.welcome()
    parts.title_row(
        "Data health",
        "Can we trust the data? Four checks run on the raw SAP tables before anything else.",
        step=1,
        actions=lambda: _actions(welcome),
    )
    said, kpis = st.container(), st.container()
    filters = filter_bar(
        note="the filters choose the fix list. The checks cover all the data; the health score "
        "and flagged lines, the last 12 months",
        period=False,
    )
    health = data.load(queries.data_health, filters)
    score, stake, checks = health["score"], health["stake"], health["checks"]
    review = sum(c["count"] > 0 for c in checks.values())
    fixes = health["fixes"].assign(check_label=health["fixes"]["check"].map(text.CHECKS))
    fix_rows = fixes[["check_label", "record", "vendor_name", "issue", "spend"]].rename(
        columns={"check_label": "Check", "record": "Record", "vendor_name": "Supplier",
                 "issue": "Issue", "spend": "At stake"}
    )  # fmt: skip
    counts = " + ".join(f"{text.CHECKS[n]} {c['count']}" for n, c in checks.items())
    line_checks = sum(c["count"] for n, c in checks.items() if n != "duplicate_vendor")

    with said:
        parts.say(*sentences.data_health(health))
    with kpis:
        parts.kpi_row(
            [
                {
                    "label": "Health score",
                    "value": text.percent(score["score"]),
                    "help": parts.definition("data_health_score"),
                    "source": "data_health_score",
                }
                | parts.note(f"{score['total_lines']:,} PO lines, 12 months")
                | parts.how(
                    f"1 − {score['flagged_lines']:,} ÷ {score['total_lines']:,} = "
                    f"{text.percent(score['score'])}",
                    sql=health["sql"]["data_health_score"],
                ),
                {
                    "label": "Flagged lines",
                    "value": f"{score['flagged_lines']:,}",
                    "help": "PO lines that fail at least one check, each counted once.",
                    "source": "data_quality_checks · raw views",
                }
                | parts.note(
                    f"Last 12 months · {score['duplicate_lines']:,} on the duplicate record"
                )
                | parts.how(
                    f"{score['flagged_lines']:,} PO lines, each counted once: "
                    f"{score['duplicate_lines']:,} posted to the duplicate supplier record and "
                    f"{score['flagged_lines'] - score['duplicate_lines']:,} from the line checks. "
                    "The check cards and the fix list cover all the data: "
                    f"{line_checks:,} lines from the line checks, and the duplicate as its "
                    f"{checks['duplicate_vendor']['count']} records",
                    fix_rows,
                    health["sql"]["data_health_score"],
                ),
                {
                    "label": "Spend at stake",
                    "value": text.money(stake["spend_at_stake"]),
                    "help": parts.definition("spend_at_stake"),
                    "source": "spend_at_stake",
                }
                | parts.note(f"{text.money(stake['expected_spend'])} at expected prices")
                | parts.how(
                    f"${stake['spend_at_stake']:,.0f} as keyed; "
                    f"${stake['expected_spend']:,.0f} at expected prices",
                    fix_rows,
                    health["sql"]["spend_at_stake"],
                ),
                {
                    "label": "Checks needing review",
                    "value": f"{review} of {len(checks)}",
                    "help": "A check needs review when it flags at least one record.",
                    "source": "data_quality_checks",
                }
                | parts.note("Details below")
                | parts.how(f"{counts}; {review} of {len(checks)} above 0", fix_rows),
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
    _own_export()
    drawers.show()


def _check_cards(checks: dict) -> None:
    scale = max(c["count"] for c in checks.values())
    for column, (name, check) in zip(st.columns(len(checks)), checks.items(), strict=True):
        with column, st.container(border=True, height="stretch"):
            noun = "record" if name == "duplicate_vendor" else "line"
            if check["expected_spend"] is None:
                stake = f"{text.money3(check['spend_at_stake'])} at stake"
            else:
                stake = (
                    f"{text.money3(check['spend_at_stake'])} as keyed · "
                    f"{text.money3(check['expected_spend'])} expected"
                )
            st.html(
                brand.check_card(
                    text.CHECKS[name], check["count"], noun, stake, parts.why_short(name), scale
                )
            )


def _duplicate_callout(rank) -> None:
    if rank.empty:
        return
    merged = rank.iloc[0]
    before = " and ".join(f"#{r}" for r in rank["rank_before"])
    amounts = " + ".join(text.money3(s) for s in rank["spend_before"])
    sentence = (
        f"**{merged['NAME1']} appears twice.** Merged, it moves from {before} to "
        f"**#{merged['rank_after']}** by 12 month spend: {amounts} = "
        f"{text.money3(merged['spend_after'])}."
    )
    story, action = st.container(border=True, key="merge").columns(
        [6, 1], vertical_alignment="center"
    )
    story.html(brand.merge_story(list(rank["rank_before"]), int(merged["rank_after"]), sentence))
    if action.button("Open duplicate", key="open_duplicate", width="stretch"):
        st.session_state["drawer"] = ("record", "duplicate_vendor", None, None)


def _fix_list(fixes) -> None:
    keyed, expected = queries.fix_list_totals(fixes)
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.markdown("### Fix list", width="stretch")
        ranked = f"Ranked by dollars at stake · {text.count(len(fixes), 'record')}"
        st.caption(ranked, width="content")
    shown = fixes.assign(check_label=fixes["check"].map(text.CHECKS))
    records = shown[["check", "EBELN", "EBELP"]].to_dict("records")
    parts.table(
        shown,
        {
            "check_label": st.column_config.TextColumn("Check", width=128),
            "record": st.column_config.TextColumn(
                "Record",
                help="PO number and item (EKPO.EBELN, EBELP), or supplier (LFA1.LIFNR)",
                width=132,
            ),
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=170),
            "issue": st.column_config.TextColumn("Issue", width=205),
            "fix": st.column_config.TextColumn("Suggested fix", width=135),
            "spend": parts.money_column(
                "At stake", help="Spend as keyed: NETPR x MENGE / PEINH", width=90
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
        empty="No flagged records for these filters. The score above still covers all data.",
        rows=8,
    )


CANNOT = "Yupana could not check this file. Start from the template and paste your lines in."
PRIVACY = (
    "Checked in memory on this page. The file is never stored, logged or sent to a language model."
)


def _own_export() -> None:
    """Check your own export: the same four checks on an uploaded CSV of PO lines."""
    with st.expander("Upload your own PO lines"):
        st.markdown(
            "Run the four checks on your own export: one row per PO line, with the columns of "
            "the template (EKKO, EKPO and LFA1, plus the promised date from EKET and the receipt "
            "date from EKBE). Up to 5 MB."
        )
        st.download_button(
            "Download the CSV template",
            upload.template_csv(),
            file_name="yupana_po_lines_template.csv",
            mime="text/csv",
            icon=":material/download:",
            key="own_template",
        )
        file = st.file_uploader(
            "Your PO lines (CSV)", type=["csv"], max_upload_size=5, key="own_po_lines"
        )
        st.caption(PRIVACY)
        if file is None:
            return
        try:
            checked = own_file.check(upload.read(file.getvalue()))
        except upload.UploadError as error:
            st.warning(str(error), icon=":material/error:")
            return
        except Exception:  # never a traceback: it would carry the file's values into the log
            st.warning(CANNOT, icon=":material/error:")
            return
        score, fixes = checked["score"], checked["fixes"]
        st.markdown(
            f"**Your file is {text.percent(score['score'])} healthy.** "
            f"{score['flagged_lines']:,} of {score['total_lines']:,} PO lines in the 12 months "
            f"to {text.day(checked['as_of'])} fail a check."
        )
        _check_cards(checked["checks"])
        if fixes.empty:
            st.markdown("No flagged records. Nothing to fix.")
            return
        st.dataframe(
            fixes.assign(check=fixes["check"].map(text.CHECKS))[
                ["check", "record", "vendor_name", "issue", "fix", "spend"]
            ],
            column_config={
                "check": st.column_config.TextColumn("Check"),
                "record": st.column_config.TextColumn("Record"),
                "vendor_name": st.column_config.TextColumn("Supplier"),
                "issue": st.column_config.TextColumn("Issue"),
                "fix": st.column_config.TextColumn("Suggested fix"),
                "spend": st.column_config.NumberColumn("At stake", format="dollar"),
            },
            hide_index=True,
            key="own_fix_list",
        )
        st.caption(
            f"Fix list: {text.count(len(fixes), 'record')}, ranked by dollars at stake as keyed."
        )


page()

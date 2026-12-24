"""The right side drawer: one record, header facts first, then sections (UI.md section 2.6).

Any page sets st.session_state["drawer"] = (kind, *arguments) and calls show() at its end. A button
inside a drawer can point to another record the same way, so one drawer leads to the next.
"""

import re
import urllib.parse

import pandas as pd
import streamlit as st

from ai import brief, llm
from engine.config import param
from ui import brand, charts, data, echarts, limits, parts, queries, sheets, text, tour
from ui.weights import current_weights

STEADY = 0.05  # smaller changes are called steady in chart titles
TREND_NOTE = (
    "By month of receipt. Titles compare the last 90 days with the 12 months before (lead time) "
    "and with 15 to 6 months ago (on time)."
)


def show() -> None:
    target = st.session_state.pop("drawer", None)
    if target is None:
        return
    kind, *arguments = target
    title, body = {
        "order": ("Production order", _order),
        "supplier": ("Supplier", _supplier),
        "brief": ("Negotiation brief", _brief),
        "record": ("Flagged record", _record),
        "rows": ("Rows behind the number", _rows),
    }[kind]

    def with_tour(*args) -> None:
        with st.container(key="yp_drawer"):  # the tour card's CSS keeps its buttons beside it
            tour.in_drawer(target)  # first, so the tour's Next is in view without scrolling
            body(*args)

    st.dialog(title, position="right", width=640)(with_tour)(*arguments)


def _rows(slug: str) -> None:
    """The rows behind a KPI, as its "ƒx how?" popover left them for this session."""
    label, rows = st.session_state.get("yp_rows", {}).get(slug, ("", None))
    if rows is None:
        st.info("Open the number's ƒx how? again to see its rows.", icon=":material/info:")
        return
    st.markdown(f"### {text.md(label)}")
    st.caption(text.count(len(rows), "row"))
    st.dataframe(rows, hide_index=True, height=min(420, 38 + 35 * len(rows)))


def _go(*target) -> None:
    """Close this drawer and open another one."""
    st.session_state["drawer"] = target
    st.rerun()


def _facts(facts: list[tuple[str, str]], columns: int = 3) -> None:
    for start in range(0, len(facts), columns):
        cells = st.columns(columns)
        for cell, (label, value) in zip(cells, facts[start : start + columns], strict=False):
            cell.markdown(f":gray[{label}]  \n**{text.md(value)}**")


# -------------------------------------------------------------------- production order


def reason_text(reason: str, supplier: dict, drift: pd.DataFrame) -> str:
    """The number behind a reason."""
    if reason == "late_supplier":
        on_time = supplier["on_time"]
        before, now = (text.percent(on_time[f"on_time_{k}"], 0) for k in ("before", "recent"))
        change = on_time["on_time_recent"] - on_time["on_time_before"]  # a rate's change: points
        moved = f" ({text.points(change)})" if pd.notna(change) else ""
        return f"on time {before} → {now}{moved}"
    if reason == "lead_time_rising":
        lead = supplier["lead_time"]
        days = f"{lead['lead_time_before']:.0f} → {lead['lead_time_recent']:.0f} days"
        return f"{days} ({text.change(lead['lead_time_trend'])})"
    if reason == "quality_drift":
        worst = drift.sort_values("defect_share").iloc[-1]
        return f"{worst['defect_share']:.2%} defects, limit {worst['upper_limit']:.2%}"
    return "no agreement for this part"


REASON_KIND = {"late_supplier": "at_risk", "quality_drift": "at_risk",
               "lead_time_rising": "needs_review", "no_contract": "needs_review"}  # fmt: skip


def order_chain(detail: dict) -> str:
    """Order -> component -> supplier -> reasons as a Graphviz graph, in the status colors."""
    order = detail["order"]
    fills = {"at_risk": ("#BB0000", "#FBE9E9"), "needs_review": ("#E9730C", "#FDF1E6"),
             "none": ("#BFBDD4", "#FFFFFF")}  # fmt: skip

    def node(name, label, kind):
        label = label.replace('"', "'")
        line, fill = fills[kind]
        return f'"{name}" [label="{label}", color="{line}", fillcolor="{fill}"];'

    lines = [
        "digraph { rankdir=LR; nodesep=0.18; ranksep=0.35; bgcolor=transparent;",
        'node [shape=box, style="rounded,filled", penwidth=1.4, fontname="Inter", fontsize=11, '
        'fontcolor="#17153A", margin="0.12,0.07"];',
        'edge [color="#BFBDD4", arrowsize=0.6, style=dotted, penwidth=2];',
        node("order", f"Order {order['AUFNR']}\\n{order['PSMNG']} units", "at_risk"),
    ]
    for part in detail["parts"].itertuples():
        supplier = detail["suppliers"][part.LIFNR]
        drift = detail["drift"][detail["drift"]["LIFNR"] == part.LIFNR]
        name = "\\n".join(part.component.rsplit(" ", 1))
        short = f"{name}\\nshort {part.short_qty:,} of {part.need:,}"
        lines.append(node(part.MATNR, short, "at_risk"))
        vendor = "\\n".join(part.vendor_name.split(" ", 1))
        lines.append(node(part.LIFNR, vendor, "none"))
        lines.append(f'"order" -> "{part.MATNR}" -> "{part.LIFNR}";')
        for reason in part.reasons:
            key = f"{part.LIFNR}-{reason}"
            words = f"{text.REASONS[reason]}\\n{reason_text(reason, supplier, drift)}"
            lines.append(node(key, words, REASON_KIND[reason]))
            lines.append(f'"{part.LIFNR}" -> "{key}";')
    return "\n".join([*lines, "}"])


def _order_table(aufnr: str, short: pd.DataFrame) -> pd.DataFrame:
    """What the drawer says about one order, as a table for Sheets."""
    columns = {"component": "Component", "vendor_name": "Supplier", "need": "This order needs",
               "total_need": "Needed up to this order", "stock": "In stock",
               "arriving_in_time": "Arriving in time", "short_qty": "Missing",
               "next_promised": "Next promised", "next_expected": "Likely arrival"}  # fmt: skip
    table = short[[c for c in columns if c in short]].rename(columns=columns)
    return table.assign(Order=aufnr)[["Order", *table.columns]]


def _shortage_sentence(part) -> str:
    """The number first: how many are missing, then when the next delivery comes (BRAND voice)."""
    verb = "is" if part.short_qty == 1 else "are"
    words = f"**{part.short_qty:,} of {part.need:,}** {part.component} {verb} missing."
    if not part.open_qty:
        return words + f" Nothing more is on order from {text.short_name(part.vendor_name)}."
    words += (
        f" The next {text.short_name(part.vendor_name)} delivery is promised "
        f"{text.day(part.next_promised)} and likely {text.day(part.next_expected)}"
    )
    if part.usual_delay:
        words += f", {text.count(int(part.usual_delay), 'day')} late as usual"
    return words + "."


def _arithmetic(part) -> list[str]:
    """The missing quantity as the actual arithmetic, shown only when it adds up."""
    earlier = part.total_need - part.need
    covered = part.stock - earlier + part.arriving_in_time
    if part.short_qty != part.need - covered:  # earlier orders took more than the stock: no line
        return []
    lines = [
        "missing = need - (stock - earlier demand + open POs in time)",
        f"        = {part.need:,} - ({part.stock:,} - {earlier:,} + {part.arriving_in_time:,})"
        f" = {part.short_qty:,}",
    ]
    if part.open_qty and part.usual_delay:
        lines.append(
            f"expected = promised + supplier's average delay ({part.usual_delay:.0f} days)"
        )
    return lines


def _order(aufnr: str) -> None:
    detail = data.load(queries.order_detail, aufnr)
    order, short = detail["order"], detail["parts"]
    st.html(brand.record_header(aufnr, "at_risk" if len(short) else "ok"))
    as_of = pd.Timestamp(data.load(queries.options)["as_of"])
    days = (pd.Timestamp(order["GSTRP"]) - as_of).days
    _facts(
        [
            ("Product", order["product"]),
            ("Starts", f"{text.day(order['GSTRP'])} · in {text.count(days, 'day')}"),
            ("Order value", f"{text.money(order['order_value'])} · {order['PSMNG']} units"),
        ]
    )
    if short.empty:
        st.html(brand.panel("Stock and purchase orders arriving in time cover every component."))
        return
    st.html(brand.panel(_shortage_sentence(short.iloc[0])))
    st.markdown("#### Why this order is at risk")
    with st.container(key="yp_trace"):  # motion: the chain appears left to right
        st.graphviz_chart(order_chain(detail), width="stretch")
    first = short.iloc[0]
    with st.container(horizontal=True):
        if st.button(f"Open supplier {text.short_name(first.vendor_name)}", key="open_first",
                     type="primary"):  # fmt: skip
            _go("supplier", first.LIFNR)
        problem = brief_problem()
        if st.button("Write a brief", key="order_brief", disabled=bool(problem),
                     help=problem or None):  # fmt: skip
            _ask_for_brief(first.LIFNR)
            _go("brief", first.LIFNR)
        for part in short.drop_duplicates("LIFNR").iloc[1:].itertuples():
            if st.button(f"Open supplier {text.short_name(part.vendor_name)}",
                         key=f"open_{part.LIFNR}"):  # fmt: skip
                _go("supplier", part.LIFNR)
        if st.button("Send to Sheets", key="order_to_sheets", icon=":material/table_view:"):
            sheets.send_table(f"Order {aufnr}", _order_table(aufnr, short),
                              f"Production order {aufnr}: its short components")  # fmt: skip

    _take_it(aufnr, detail["incoming"])

    if len(short) > 1:
        st.markdown("#### Short components")
        for part in short.itertuples():
            with st.container(border=True):
                st.markdown(f"**{part.component}** from {part.vendor_name}")
                st.markdown(text.md(_shortage_sentence(part)))

    st.markdown("#### Purchase orders on the way")
    incoming = detail["incoming"]
    if len(incoming):
        delays = short.drop_duplicates("LIFNR").set_index("LIFNR")["usual_delay"].fillna(0)
        late = incoming["LIFNR"].map(delays).fillna(0).round().astype(int)
        states = {"open": "Open", "overdue": "Overdue", "no_schedule": "No promised date"}
        incoming = incoming.assign(
            state=parts.as_chips(incoming["state"].map(states)),
            expected=pd.to_datetime(incoming["EINDT"]) + pd.to_timedelta(late, unit="D"),
        )
    parts.table(
        incoming,
        {
            "EBELN": st.column_config.TextColumn("PO", help="EKKO.EBELN", width=95),
            "material_name": st.column_config.TextColumn("Component", help="MARA.MAKTX"),
            "MENGE": st.column_config.NumberColumn(
                "Qty", help="EKPO.MENGE", format="%,d", width=60
            ),
            "EINDT": parts.date_column("Promised", help="EKET.EINDT", width=100),
            "expected": parts.date_column(
                "Expected", help="Promised date plus the supplier's average delay", width=100
            ),
            "state": parts.chips_column(
                "Status", ["Open", "Overdue", "No promised date"], width=95
            ),
        },
        key="order_incoming",
        title=f"Order {aufnr} purchase orders",
        total=f"{int(incoming['MENGE'].sum()) if len(incoming) else 0:,} units",
        empty="No purchase orders are open for these components.",
    )
    sums = _arithmetic(first)
    with st.expander("How this was calculated", icon=":material/function:", expanded=bool(sums)):
        if sums:
            st.html(brand.formula(sums, "Sources: RESB, MARD, EKET, EKBE · definition: "
                                        "production_order_risk"))  # fmt: skip
        parts.definition_list({"production_order_risk": detail["sql"]})


def _keep(aufnr: str, lines: list[str]) -> None:
    """Status, Owner and Note of an order, for this session and the workbook's tracker."""
    tracker = st.session_state.setdefault("tracker", {})
    tracker.pop(aufnr, None)  # the latest change comes last, so it wins on a shared PO line
    tracker[aufnr] = {
        "Status": st.session_state[f"take_status_{aufnr}"] or parts.STATUSES[0],
        "Owner": st.session_state[f"take_owner_{aufnr}"] or "",
        "Notes": st.session_state[f"take_note_{aufnr}"].strip(),
    }
    st.session_state.setdefault("order_lines", {})[aufnr] = lines


def _take_it(aufnr: str, incoming: pd.DataFrame) -> None:
    """Design 10, 3: act on the order where it is explained."""
    kept = st.session_state.get("tracker", {}).get(aufnr, {})
    lines = [f"{n}/{i}" for n, i in zip(incoming["EBELN"], incoming["EBELP"], strict=True)]
    buyers = ["", *sorted(data.load(queries.options)["buyer"].values())]
    owner = kept.get("Owner", "")
    with st.container(border=True, key="take_it"):
        st.markdown("#### Take it from here")
        st.segmented_control("Status", parts.STATUSES, key=f"take_status_{aufnr}",
                             default=kept.get("Status", parts.STATUSES[0]),
                             on_change=_keep, args=(aufnr, lines))  # fmt: skip
        st.selectbox("Owner", buyers, index=buyers.index(owner) if owner in buyers else 0,
                     format_func=lambda name: name or "Unassigned", key=f"take_owner_{aufnr}",
                     on_change=_keep, args=(aufnr, lines))  # fmt: skip
        st.text_input("Note", kept.get("Notes", ""), key=f"take_note_{aufnr}", max_chars=200,
                      placeholder="What was agreed, and by when", on_change=_keep,
                      args=(aufnr, lines))  # fmt: skip
        st.caption("Kept for this session. Send to Sheets writes it to the Owner, Status and "
                   "Notes beside this order's PO lines in Open_PO_Exceptions.")  # fmt: skip


# -------------------------------------------------------------------- supplier


def _signed(value) -> str:
    return "–" if value is None or pd.isna(value) else f"{value:+.1%}"


def _supplier(lifnr: str, tab: str = "Delivery") -> None:
    profile = data.load(queries.supplier_profile, lifnr)
    vendor, contract = profile["vendor"], profile["contract"]
    st.markdown(f"### {vendor['NAME1']}")
    st.caption(
        f"{vendor['ORT01']}, {vendor['LAND1']} · {', '.join(profile['categories'])} · "
        f"{'Preferred' if vendor['preferred_flag'] else 'Not preferred'} · Supplier {lifnr}"
    )
    ends = "" if pd.isna(contract["KDATE"]) else f", ends {text.day(contract['KDATE'])}"
    rank = "" if profile["spend_rank"] is None else f" (#{profile['spend_rank']})"
    ppm = profile["defect_ppm"]
    _facts(
        [
            ("12 month spend", text.money(profile["spend"]) + rank),
            ("Contract", text.CONTRACTS[contract["contract_status"]] + ends),
            ("Price change, 12 months", _signed(profile["price_trend"])),
            ("On time in full (OTIF), 12 months", text.percent(profile["otif"])),
            ("Defects per million", "Not inspected" if pd.isna(ppm) else f"{ppm:,.0f}"),
            ("Orders at risk", text.count(len(profile["at_risk_orders"]), "order")),
        ]
    )
    _brief_button(lifnr)
    names = {lifnr: vendor["NAME1"]}
    tabs = st.tabs(["Delivery", "Quality", "Prices", "Priority", "PO lines"], default=tab)
    with tabs[0]:
        _supplier_delivery(profile, names)
    with tabs[1]:
        _supplier_quality(profile)
    with tabs[2]:
        _supplier_prices(profile)
    with tabs[3]:
        _supplier_priority(lifnr)
    with tabs[4]:
        _supplier_lines(profile)


def lead_time_title(name: str, row) -> str:
    before, now = row["lead_time_before"], row["lead_time_recent"]
    if pd.isna(now) or pd.isna(before):
        return f"{name}: too few deliveries for a lead time trend"
    if abs(now / before - 1) < STEADY:
        return f"{name} lead time is steady at about {now:.0f} days"
    return (
        f"{name} lead time {'rose' if now > before else 'fell'} from {before:.0f} to {now:.0f} days"
    )


def on_time_title(name: str, row) -> str:
    """The on_time metric over its own window, never read as OTIF: a reviewer saw "On time and in
    full 91.7%" above "Halvorsen delivers 96% on time" and took them for one number."""
    before, now = row["on_time_before"], row["on_time_recent"]
    days = int(param("on_time_trend", "recent_days"))
    if pd.isna(now):
        return f"{name}: no deliveries in the last {days} days"
    if pd.isna(before) or abs(now - before) < STEADY:
        return f"{name} on time, last {days} days: {now:.0%}"
    return f"{name} on time {'rose' if now > before else 'fell'} from {before:.0%} to {now:.0%}"


def _supplier_delivery(profile: dict, names: dict) -> None:
    short = text.short_name(next(iter(names.values())))
    lead, on_time = profile["lead_time"], profile["on_time"]
    if lead.empty and on_time.empty:
        st.info("No deliveries in the last 90 days, so there is no trend to show.")
        return
    if len(lead):
        spec = echarts.lead_time_lines(profile["history"], names)
        echarts.draw(spec, lead_time_title(short, lead.iloc[0]), key="drawer_lead", height=270)
    if len(on_time):
        limit = param("production_order_risk", "late_supplier_below")
        spec = echarts.on_time_lines(profile["history"], names, limit)
        echarts.draw(spec, on_time_title(short, on_time.iloc[0]), key="drawer_on_time", height=270)
    st.caption(TREND_NOTE)
    parts.how_calculated(
        {"lead_time_trend": lead.attrs["sql"], "on_time_trend": on_time.attrs["sql"]}
    )


def _supplier_quality(profile: dict) -> None:
    chart = profile["p_chart"]
    if chart.empty:
        st.info("This supplier's parts are not inspected on receipt.", icon=":material/info:")
        return
    above = int(chart["drift"].sum())
    title = (
        f"Defects went over the limit in {above} of the last {len(chart)} months"
        if above
        else "Defects stayed within the normal limit"
    )
    charts.draw(charts.p_chart(chart), title, key="drawer_p_chart", height=300)
    parts.how_calculated({"defect_p_chart": chart.attrs.get("sql", "")})


def _supplier_prices(profile: dict) -> None:
    prices = profile["prices"]
    if prices.empty:
        st.info("No part was bought in both periods, so there is no price trend yet.")
        return
    title = f"Prices changed {_signed(profile['price_trend'])} over 12 months"
    charts.draw(charts.price_index(prices), title, key="drawer_prices", height=340)
    parts.how_calculated({"price_trend_12m": prices.attrs.get("sql", "")})


def _supplier_priority(lifnr: str) -> None:
    """How the negotiation score adds up, factor by factor."""
    ranked = data.load(queries.negotiation, current_weights())
    row = ranked[ranked["LIFNR"] == lifnr]
    if row.empty:
        st.info("Nothing was bought from this supplier in the last 12 months, so it has no score.")
        return
    row = row.iloc[0]
    st.markdown(f"**{row['score']:.1f} of 100 points**, #{row['rank']} of {len(ranked)} suppliers")
    st.dataframe(
        pd.DataFrame(
            [(text.FACTORS[name], words, points) for name, words, points in row["factors"]],
            columns=["Factor", "This supplier", "Points"],
        ),
        column_config={"Points": st.column_config.NumberColumn(format="%.1f")},
        hide_index=True,
        row_height=parts.ROW_HEIGHT,
    )
    st.caption(
        "Points are the weight of a factor times the share of suppliers with a lower value. "
        "Suppliers with the same value get the same points."
    )
    parts.how_calculated({"negotiation_priority": ranked.attrs.get("sql", "")})


def _supplier_lines(profile: dict) -> None:
    lines = profile["lines"]
    parts.table(
        lines,
        {
            "EBELN": st.column_config.TextColumn("PO number", help="EKKO.EBELN"),
            "BEDAT": parts.date_column("Ordered", help="EKKO.BEDAT"),
            "material_name": st.column_config.TextColumn("Part", help="MARA.MAKTX"),
            "MENGE": st.column_config.NumberColumn("Quantity", format="%,d", help="EKPO.MENGE"),
            "spend": parts.money_column("Spend", help="NETPR x MENGE / PEINH"),
            "days_late": st.column_config.NumberColumn("Days late", help="EKBE.BUDAT - EKET.EINDT"),
        },
        key="supplier_lines",
        total=f"latest {len(lines)} PO lines, {text.money(lines['spend'].sum())}",
    )


# -------------------------------------------------------------------- negotiation brief


def _model() -> tuple[llm.LLM | None, str]:
    try:
        return llm.from_env(), ""
    except llm.NoKey as error:
        return None, str(error)


def _briefs() -> dict[str, brief.Result]:
    """Briefs of this session. New data starts a new, empty set."""
    kept = st.session_state.get("briefs")
    if kept is None or kept["version"] != data.version():
        kept = st.session_state["briefs"] = {"version": data.version(), "results": {}}
    return kept["results"]


def brief_problem() -> str:
    """Why no brief can be written now, or nothing."""
    return _model()[1]


def _ask_for_brief(lifnr: str) -> None:
    st.session_state["write_brief"] = lifnr


def _brief_button(lifnr: str) -> None:
    earlier = _briefs().get(lifnr)
    written = earlier is not None and earlier.brief is not None
    problem = "" if written else _model()[1]
    if st.button(
        "Open brief" if written else "Write brief",
        icon=":material/edit_document:",
        type="primary",
        disabled=bool(problem),
        help=problem or "One page for the next talk. Every number links to its source.",
    ):
        if not written:
            _ask_for_brief(lifnr)
        _go("brief", lifnr)


def _brief(lifnr: str) -> None:
    """The brief with its footnotes. Without a brief that passes the check, only the facts."""
    st.markdown(f"### {data.load(queries.options)['vendor'][lifnr]}")
    if st.session_state.pop("write_brief", None) == lifnr:
        _write_brief(lifnr)
    result = _briefs().get(lifnr) or brief.Result(data.load(queries.brief_facts, lifnr))
    if result.message:  # also above an earlier brief, when writing a new one failed
        st.info(text.md(result.message), icon=":material/info:")
    if result.brief:
        _brief_card(lifnr, result.brief)
    with st.container(horizontal=True):
        if st.button("Back to supplier", icon=":material/arrow_back:"):
            _go("supplier", lifnr)
        tried = lifnr in _briefs()  # "Try again" only after a try: the tour opens the facts first
        st.button(
            "Write it again" if result.brief else "Try again" if tried else "Write brief",
            icon=":material/refresh:" if tried else ":material/edit_document:",
            on_click=_ask_for_brief, args=(lifnr,),
        )  # fmt: skip
    _footnotes(result.cited or result.facts, "Sources" if result.brief else "Facts")


def plain_brief(name: str, written: brief.Brief, found: list[brief.Fact]) -> str:
    """The brief as plain text for a copy or an email: no [F3] marks, its sources at the end."""
    lines = [f"Supplier brief: {name}", ""]
    for section in brief.Brief.model_fields:
        lines.append(section.replace("_", " ").capitalize())
        points = getattr(written, section)
        lines += [f"- {brief.CITATION.sub('', point).strip()}" for point in points]
        lines.append("")
    cited = brief.Result(found, written).cited
    lines += ["Sources (Kestrova Motors SAP data, checked by Yupana)"]
    lines += [f"- {fact.text}" for fact in cited]
    return "\n".join(lines)


def brief_rows(written: brief.Brief, found: list[brief.Fact]) -> pd.DataFrame:
    """The brief as rows for the workbook: section, point, and the facts the point cites."""
    known = {fact.id: fact.text for fact in found}
    rows = [
        {
            "Section": section.replace("_", " ").capitalize(),
            "Point": brief.CITATION.sub("", point).strip(),
            "Sources": " | ".join(known[i] for i in brief.cited_ids(point) if i in known),
        }
        for section in brief.Brief.model_fields
        for point in getattr(written, section)
    ]
    return pd.DataFrame(rows)


def _brief_card(lifnr: str, written: brief.Brief) -> None:
    """Design 10, 4: a Cream card. "Numbers checked" shows only when the brief passes its check
    again now, against facts loaded fresh from the engine."""
    found = data.load(queries.brief_facts, lifnr)
    passed = not brief.check(written, found)
    name = data.load(queries.options)["vendor"][lifnr]
    with st.container(key="yp_brief_card"):
        st.html(brand.brief_head(f"Supplier brief · {text.short_name(name)}", passed))
        for section in brief.Brief.model_fields:
            points = "\n".join(f"- {_cite(point)}" for point in getattr(written, section))
            st.markdown(f"**{section.replace('_', ' ').capitalize()}**\n{points}")
        st.caption(
            "Written by AI. Python checked that every number stands in a fact the point cites. "
            "The wording and the advice are for you to check."
        )
        plain = plain_brief(name, written, found)
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.popover("Copy", icon=":material/content_copy:"):
                st.caption("Copy it with the icon at the top right.")
                st.code(plain, language=None, wrap_lines=True, height=260)
            subject = urllib.parse.quote(f"Brief: {name}")
            st.link_button("Open as email", f"mailto:?subject={subject}&body="
                           f"{urllib.parse.quote(plain)}", icon=":material/mail:")  # fmt: skip
            if st.button("Add to workbook", key="brief_to_sheets", type="tertiary",
                         icon=":material/table_view:"):  # fmt: skip
                sheets.send_table(f"Brief {text.short_name(name)}", brief_rows(written, found),
                                  f"Negotiation brief for {name}, with its sources")  # fmt: skip


def _write_brief(lifnr: str) -> None:
    """Write a brief. If that fails, an earlier good one stays, with a line that says so."""
    found, briefs = data.load(queries.brief_facts, lifnr), _briefs()
    model, problem = _model()
    problem = problem or limits.take()  # a brief is a question to the model, and counts as one
    if model is None or problem:
        if lifnr not in briefs or briefs[lifnr].brief is None:
            briefs[lifnr] = brief.Result(found, message=problem)
        else:
            briefs[lifnr].message = f"{problem} Below is the brief from before."
        return
    place = st.empty()
    with place.status("Writing the brief…") as status:
        result = brief.write(found, model, lambda step: status.update(label=f"{step}…"))
    place.empty()
    earlier = briefs.get(lifnr)
    if result.brief is None and earlier is not None and earlier.brief is not None:
        earlier.message = f"{result.message} Below is the brief from before."
    else:
        briefs[lifnr] = result


def _cite(point: str) -> str:
    """Each [F3] becomes a link to its source below, a space apart: "[F1][F2]" read "F1F2"."""
    return re.sub(
        rf"(?:{brief.CITATION.pattern})+",
        lambda match: " ".join(f"[{i}](#source-{i.lower()})" for i in brief.cited_ids(match[0])),
        text.md(point),
    )


def _footnotes(found: list[brief.Fact], title: str) -> None:
    """Each cited fact with the rows it was calculated from."""
    st.markdown(f"#### {title}")
    for fact in found:
        st.html(f'<div id="source-{fact.id.lower()}"></div>')
        with st.expander(text.md(f"**{fact.id}** {fact.text}")):
            if len(fact.rows):
                st.dataframe(
                    fact.rows.assign(
                        **{n: fact.rows[n] * 100 for n, u in fact.units.items() if u == "percent"}
                    ),
                    column_config={n: parts.column(u, n) for n, u in fact.units.items()},
                    hide_index=True,
                    row_height=parts.ROW_HEIGHT,
                )
                if fact.total_rows > len(fact.rows):
                    st.caption(f"First {len(fact.rows)} of {fact.total_rows} rows")
            if fact.metric:
                parts.definition_list({fact.metric: ""})


# -------------------------------------------------------------------- flagged record


def _record(check: str, ebeln: str | None, ebelp: int | None) -> None:
    detail = data.load(queries.flagged_record, check, ebeln, ebelp)
    st.markdown(f"### {text.CHECKS[check]}")
    st.caption(parts.why_it_matters(check))
    if check == "duplicate_vendor":
        _duplicate(detail["rank"])
    else:
        _flagged_line(check, detail)
    if st.button("Open supplier", type="primary"):
        _go("supplier", detail["golden"])
    parts.how_calculated({check: detail["sql"]})


def _duplicate(rank: pd.DataFrame) -> None:
    for row in rank.itertuples():
        with st.container(border=True):
            st.markdown(f"**{row.NAME1}** · Supplier {row.LIFNR}")
            spend = text.md(text.money3(row.spend_before))
            st.markdown(f"{spend} in 12 months, #{row.rank_before} by spend")
    merged = rank.iloc[0]
    st.markdown(
        text.md(
            f"**Merged:** {text.money3(merged['spend_after'])}, #{merged['rank_after']} by spend"
        )
    )


def _flagged_line(check: str, detail: dict) -> None:
    line = detail["line"]
    _facts(
        [
            ("PO line", f"{line['EBELN']} / {line['EBELP']}"),
            ("Supplier", line["vendor_name"]),
            ("Buyer", line["buyer_name"]),
            ("Part", line["material_name"]),
            ("Spend as keyed", text.money(line["spend"])),
            ("Price as keyed", text.price(line["NETPR"])),
            ("Ordered", text.day(line["BEDAT"])),
            ("Promised", text.day(line["EINDT"])),
            ("Received", text.day(line["BUDAT"])),
        ]
    )
    if check == "price_unit_error":
        st.markdown(
            text.md(
                f"The usual price is **{text.price(line['median_price'])}**, so this line should "
                f"be worth about **{text.money3(line['expected_spend'])}** instead of "
                f"{text.money3(line['spend'])}."
            )
        )
    st.markdown("#### Other orders for this part")
    parts.table(
        detail["others"],
        {
            "EBELN": st.column_config.TextColumn("PO number", help="EKKO.EBELN"),
            "BEDAT": parts.date_column("Ordered", help="EKKO.BEDAT"),
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1"),
            "NETPR": st.column_config.NumberColumn("Price", format="$%.4f", help="EKPO.NETPR"),
            "EINDT": parts.date_column("Promised", help="EKET.EINDT"),
            "BUDAT": parts.date_column("Received", help="EKBE.BUDAT"),
        },
        key="record_others",
        empty="No other orders for this part.",
    )

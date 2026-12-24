"""Supply risk: what will break next month, and why?"""

import pandas as pd
import streamlit as st

from engine.config import param
from ui import data, drawers, echarts, parts, queries, sentences, sheets, text, whatif
from ui.filters import PERIODS, filter_bar

ASK = "Which production orders next month are at risk, and why?"  # a suggested question


def _actions() -> None:
    if st.button("Send to Sheets", key="send_workbook", icon=":material/table_view:"):
        sheets.send_workbook(data.connection())
    if st.button("Ask the analyst why", key="ask_why", type="primary",
                 icon=":material/arrow_forward:", icon_position="right"):  # fmt: skip
        st.session_state["ask"] = ASK
        st.switch_page("views/analyst.py")


def _scenario_actions(result) -> None:
    """With a scenario on, the title row hands the scenario on (design 08)."""
    if st.button("Send scenario to Sheets", key="send_scenario", icon=":material/table_view:"):
        whatif.send(result)
    if st.button("Save scenario", key="save_scenario", type="primary",
                 icon=":material/bookmark_add:"):  # fmt: skip
        whatif.save(result)


def page() -> None:
    days = int(param("production_order_risk", "horizon_days"))
    slot = parts.title_row("Supply risk", "What will break next month, and why?", step=2)
    said, kpis = st.container(), st.container()
    filters = filter_bar(note="the period applies to the trend charts")
    scenario = whatif.active(filters)
    with slot:
        if scenario:
            _scenario_actions(scenario)
        else:
            _actions()
    risk = data.load(queries.supply_risk, filters)
    orders = risk["orders"]
    rows = orders.assign(suppliers=orders["suppliers"].map(", ".join))[
        ["AUFNR", "product", "GSTRP", "PSMNG", "value_at_risk", "suppliers"]
    ].rename(
        columns={
            "AUFNR": "Order",
            "product": "Product",
            "GSTRP": "Starts",
            "PSMNG": "Units",
            "value_at_risk": "Value at risk",
            "suppliers": "Suppliers",
        }
    )
    sql = risk["sql"]["production_order_risk"]
    names = data.load(queries.options)["vendor"]
    involved = [text.short_name(names.get(v, v)) for v in risk["suppliers_involved"]]
    with said:
        health = data.load(queries.health_card)["score"]
        parts.say(*sentences.supply_risk(risk, days, health))

    with kpis:
        parts.kpi_row(
            [
                {
                    "label": f"Orders at risk, next {days} days",
                    "value": len(orders),
                    "help": parts.definition("production_order_risk"),
                    "source": "production_order_risk",
                }
                | parts.note(f"of {risk['orders_in_horizon']} orders starting")
                | parts.how(
                    f"{len(orders)} of {risk['orders_in_horizon']} orders starting in the next "
                    f"{days} days have a component that is not covered",
                    rows,
                    sql,
                ),
                {
                    "label": "Value at risk",
                    "value": text.money(risk["value_at_risk"]),
                    "help": "Units on at risk orders times the product's standard cost.",
                    "source": "AFKO.PSMNG × STD_COST",
                }
                | parts.note("At standard cost")
                | parts.how(
                    f"{int(orders['PSMNG'].sum()):,} units on {len(orders)} orders × standard "
                    f"cost = ${risk['value_at_risk']:,.0f}",
                    rows,
                    sql,
                ),
                {
                    "label": "Short components",
                    "value": risk["short_components"],
                    "help": "Parts that stock and purchase orders do not cover in time.",
                    "source": "RESB · MARD · EKET",
                }
                | parts.note("Stock and open POs are not enough")
                | parts.how(
                    f"{risk['short_components']} components where stock + open POs due in time "
                    "< need",
                    sql=sql,
                ),
                {
                    "label": "Suppliers involved",
                    "value": len(risk["suppliers_involved"]),
                    "help": "Suppliers of the short components.",
                    "source": "production_order_risk · LFA1",
                }
                | parts.note(f"of {risk['active_suppliers']} active suppliers")
                | parts.how(
                    f"{len(involved)} of {risk['active_suppliers']} active suppliers: "
                    + ", ".join(involved),
                    sql=sql,
                ),
            ]
        )
    whatif.section(filters)
    _orders_table(risk, days)
    _trends(risk, filters)
    _delivery_table(risk["delivery"])
    parts.how_calculated(risk["sql"])
    drawers.show()


def _orders_table(risk: dict, days: int) -> None:
    orders = risk["orders"]
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("### Orders at risk", width="stretch")
        covered = st.toggle(f"Also show the {len(risk['covered'])} covered orders", key="covered")
    if covered:
        orders = pd.concat([orders, risk["covered"]], ignore_index=True)
    chips = [[text.REASONS[r] for r in reasons] for reasons in orders["reasons"]]
    shown = orders.assign(
        reasons=[
            chip or ([text.OTHER_REASON] if at_risk else [text.COVERED])
            for chip, at_risk in zip(chips, orders["at_risk"], strict=True)
        ],
        short_components=orders["short_components"].map(text.short_parts),
        suppliers=[", ".join(map(text.short_name, names)) for names in orders["suppliers"]],
        product=orders["product"].map(text.short_product),
    )
    parts.table(
        shown,
        {
            "AUFNR": st.column_config.TextColumn("Order", help="AFKO.AUFNR", width=66),
            "GSTRP": parts.date_column("Starts", help="AFKO.GSTRP", width=96),
            "product": st.column_config.TextColumn(
                "Product", help="MARA.MAKTX. Full name in the drawer", width=78
            ),
            "short_components": st.column_config.TextColumn(
                "Short component", help="RESB.MATNR. All parts in the drawer", width=150
            ),
            "suppliers": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=125),
            "reasons": parts.chips_column(
                "Why",
                [*text.REASONS.values(), text.OTHER_REASON, text.COVERED],
                width=440,
                help="Every reason that applies to a supplier of a short component",
            ),
            "value_at_risk": parts.money_column(
                "Value at risk", help="AFKO.PSMNG x standard cost", width=98
            ),
        },
        key="orders_at_risk",
        targets=[("order", a) for a in orders["AUFNR"]],
        total=f"{text.count(len(orders), 'order')} · {int(orders['PSMNG'].sum()):,} units · "
        f"{text.money(orders['value_at_risk'].sum())} at risk",
        empty=f"No orders at risk in the next {days} days for these filters.",
    )


def _trends(risk: dict, filters) -> None:
    delivery = risk["delivery"]
    if delivery.empty:
        return
    names = dict(zip(delivery["LIFNR"], delivery["vendor_name"], strict=True))
    # Suppliers behind at risk orders come first; the table is already sorted by urgency.
    default = [v for v in names if v in risk["suppliers_involved"]][:3] or list(names)[:1]
    st.markdown("### Supplier trends")
    picked = st.multiselect(
        "Suppliers in the charts",
        list(names),
        default=default,
        format_func=names.get,
        key=f"trend_suppliers_{'_'.join(default)}",
        max_selections=5,
        help="The first supplier is the main line, with its normal range shaded.",
    )
    if not picked:
        st.info("Pick a supplier to see its trends.", icon=":material/info:")
        return
    history = data.load(queries.lead_time_history, tuple(picked), filters.months)
    chosen = {v: names[v] for v in picked}
    first = picked[0]
    short = text.short_name(names[first])
    left, right = st.columns(2)
    with left:
        title = drawers.on_time_title(short, history["on_time_trend"].loc[first])
        limit = param("production_order_risk", "late_supplier_below")
        echarts.draw(echarts.on_time_lines(history, chosen, limit), title, key="on_time_trend")
    with right:
        title = drawers.lead_time_title(short, history["normal"].loc[first])
        echarts.draw(echarts.lead_time_lines(history, chosen), title, key="lead_time_trend")
    st.caption(f"{PERIODS[filters.months]}. {drawers.TREND_NOTE}")


def _delivery_table(delivery) -> None:
    st.markdown("### Supplier delivery performance")
    percents = ["on_time_before", "on_time_recent", "lead_time_trend"]
    shown = delivery.assign(
        **{c: delivery[c] * 100 for c in percents}, why=parts.as_chips(delivery["why"])
    )
    parts.table(
        shown,
        {
            "why": parts.chips_column(
                "Status",
                [*text.REASONS.values(), text.OK],
                width=130,
                help="The main reason. Red: late supplier or quality drift. Orange: lead time "
                "rising.",
            ),
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=175),
            "LAND1": st.column_config.TextColumn("Country", help="LFA1.LAND1", width=70),
            "on_time_before": parts.percent_column(
                "On time before", help="Lines received 15 to 6 months ago", width=110
            ),
            "on_time_recent": parts.percent_column("On time now", help="Last 90 days", width=100),
            "on_time_by_month": st.column_config.LineChartColumn(
                "On time by month", y_min=0, y_max=1, help="Last 12 months", width=105
            ),
            "lead_time_before": st.column_config.NumberColumn(
                "Lead time before",
                format="%.0f days",
                help="Mean of the 12 months before",
                width=120,
            ),
            "lead_time_recent": st.column_config.NumberColumn(
                "Lead time now", format="%.0f days", help="Mean of the last 90 days", width=110
            ),
            "lead_time_trend": st.column_config.NumberColumn(
                "Change", format="%+.1f%%", help=parts.definition("lead_time_trend"), width=80
            ),
            "lead_time_variability": st.column_config.NumberColumn(
                "Variability",
                format="%.2f",
                help=parts.definition("lead_time_variability"),
                width=90,
            ),
        },
        key="supplier_delivery",
        targets=[("supplier", v) for v in delivery["LIFNR"]],
        empty="No deliveries match these filters.",
    )


page()

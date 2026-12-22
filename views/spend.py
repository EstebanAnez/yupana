"""Spend and savings: where does the money go?"""

import streamlit as st

from ui import charts, data, drawers, parts, queries, sentences, text
from ui.filters import filter_bar


def _buttons() -> None:
    parts.next_page("Next: suppliers", "views/suppliers.py", key="next_suppliers")


def page() -> None:
    parts.title_row(
        "Spend and savings",
        "Where does the money go, and which savings are real?",
        actions=_buttons,
    )
    said, kpis = st.container(), st.container()
    filters = filter_bar()
    spend = data.load(queries.spend_and_savings, filters)
    if not spend["pareto"].empty:
        with said:
            parts.say(*sentences.spend(spend, filters.months))

    with kpis:
        maverick = text.money(spend["maverick_spend"])
        sql, pareto = spend["sql"], spend["pareto"]
        by_supplier = pareto[["vendor_name", "spend", "po_lines"]].rename(
            columns={"vendor_name": "Supplier", "spend": "Spend", "po_lines": "PO lines"}
        )
        by_buyer = spend["savings"][["buyer_name", "hard_savings", "cost_avoidance"]].rename(
            columns={"buyer_name": "Buyer", "hard_savings": "Hard savings",
                     "cost_avoidance": "Cost avoidance"}
        )  # fmt: skip

        def sparkline(name: str) -> dict:
            points = spend["trends"][name]
            return {"chart_data": points, "chart_type": "line"} if len(points) > 1 else {}

        parts.kpi_row(
            [
                {
                    "label": f"{filters.months} month spend",
                    "value": text.money(spend["spend"]),
                    "help": parts.definition("spend"),
                    "source": "spend",
                }
                | parts.note(text.count(len(spend["pareto"]), "supplier"))
                | sparkline("spend")
                | parts.how(
                    f"{text.count(len(pareto), 'supplier')}, {int(pareto['po_lines'].sum()):,} "
                    f"PO lines = ${spend['spend']:,.0f}",
                    by_supplier,
                    sql["spend"],
                ),
                {
                    "label": "Hard savings",
                    "value": text.money(spend["hard_savings"]),
                    "help": parts.definition("hard_savings"),
                    "source": "hard_savings",
                }
                | parts.note("Lower prices paid")
                | sparkline("hard_savings")
                | parts.how(
                    f"{text.count(len(by_buyer), 'buyer')} = ${spend['hard_savings']:,.0f}",
                    by_buyer,
                    sql["hard_savings"],
                ),
                {
                    "label": "Cost avoidance",
                    "value": text.money(spend["cost_avoidance"]),
                    "help": parts.definition("cost_avoidance"),
                    "source": "cost_avoidance",
                }
                | parts.note("Increases talked down, not savings")
                | sparkline("cost_avoidance")
                | parts.how(
                    f"{text.count(len(by_buyer), 'buyer')} = ${spend['cost_avoidance']:,.0f}",
                    by_buyer,
                    sql["cost_avoidance"],
                ),
                {
                    "label": "Spend under management",
                    "value": text.percent(spend["spend_under_management"]),
                    "help": parts.definition("spend_under_management"),
                    "source": "spend_under_management",
                }
                | parts.note(f"{maverick} maverick spend")
                | sparkline("spend_under_management")
                | parts.how(
                    f"${spend['managed_spend']:,.0f} ÷ ${spend['addressable_spend']:,.0f} = "
                    f"{text.percent(spend['spend_under_management'])}",
                    sql=sql["spend_under_management"],
                ),
            ]
        )
    if spend["pareto"].empty:
        st.info("No purchase orders match these filters.", icon=":material/info:")
    else:
        _actions(spend)
        _suppliers(spend)
        _breakdowns(spend)
        parts.how_calculated(spend["sql"])
    drawers.show()


def _actions(spend: dict) -> None:
    st.markdown("### Agreements that need a decision")
    actions = spend["actions"]
    percents = ["spend_under_management", "price_trend_12m"]
    shown = actions.assign(
        **{c: actions[c] * 100 for c in percents}, problem=parts.as_chips(actions["problem"])
    )
    around = text.money(actions["maverick_spend"].sum())
    above = text.money(actions["paid_above_contract"].sum())
    parts.table(
        shown,
        {
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=205),
            "problem": parts.chips_column(
                "Why it matters",
                sorted({p for p in actions["problem"] if p}),
                width=190,
                help="From contract_status and maverick_spend",
            ),
            "addressable_spend": parts.money_column(
                "Spend", help=parts.definition("addressable_spend"), width=100
            ),
            "KDATE": parts.date_column("Contract ends", help="EKKO.KDATE", width=100),
            "spend_under_management": parts.percent_column(
                "Managed", help=parts.definition("spend_under_management"), width=75
            ),
            "maverick_spend": parts.money_column(
                "Maverick spend", help=parts.definition("maverick_spend"), width=105
            ),
            "paid_above_contract": parts.money_column(
                "Above contract", help="(Price paid - contract price) x quantity", width=110
            ),
            "price_trend_12m": st.column_config.NumberColumn(
                "Price change",
                format="%+.1f%%",
                help=parts.definition("price_trend_12m"),
                width=95,
            ),
        },
        key="agreements",
        targets=[("supplier", v) for v in actions["LIFNR"]],
        records=[f"agreement:{v}" for v in actions["LIFNR"]],
        total=f"{text.money(actions['addressable_spend'].sum())} spend · {around} maverick spend, "
        f"{above} above contract prices",
        empty="Every supplier here has a running agreement, and nothing was bought around one.",
        rows=6,
    )


def _suppliers(spend: dict) -> None:
    st.markdown("### Spend by supplier")
    pareto, focus = spend["pareto"], spend["concentration"]
    title = (
        f"{int(focus['top_vendors'])} of {text.count(int(focus['vendors']), 'supplier')} hold "
        f"{focus['supplier_concentration']:.0%} of spend"
    )
    charts.draw(charts.pareto(pareto), title, key="pareto", height=400)
    if len(pareto) > charts.PARETO_BARS:
        st.caption(f"The chart shows the top {charts.PARETO_BARS}; the table has every supplier.")
    shown = pareto.assign(
        share=pareto["spend"] / pareto["spend"].sum() * 100,
        cumulative_share=pareto["cumulative_share"] * 100,
        contract_status=parts.as_chips(pareto["contract_status"].map(text.CONTRACTS)),
    )
    parts.table(
        shown,
        {
            "rank": st.column_config.NumberColumn("Rank", width=55),
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=250),
            "contract_status": parts.chips_column(
                "Contract",
                list(text.CONTRACTS.values()),
                help=parts.definition("contract_status"),
                width=130,
            ),
            "spend": parts.money_column("Spend", help=parts.definition("spend"), width=120),
            "share": parts.percent_column("Share", width=80),
            "cumulative_share": parts.percent_column("Running share", width=110),
            "po_lines": st.column_config.NumberColumn(
                "PO lines", format="%,d", help="EKPO items", width=80
            ),
            "spend_by_month": st.column_config.LineChartColumn(
                "Spend by month", width=170, y_min=0, help="Full months only"
            ),
        },
        key="spend_by_supplier",
        targets=[("supplier", v) for v in pareto["LIFNR"]],
        total=f"{text.count(len(pareto), 'supplier')} · {text.money(pareto['spend'].sum())} · "
        f"{int(pareto['po_lines'].sum()):,} PO lines",
    )


def _savings_title(savings) -> str:
    total = savings["hard_savings"].sum()
    if total <= 0:
        return "No hard savings in this selection"
    top = savings[savings["hard_savings"] > 0].head(2)
    who = " and ".join(name.split(" ")[0] for name in top["buyer_name"])
    verb = "deliver" if len(top) > 1 else "delivers"
    return f"{who} {verb} {top['hard_savings'].sum() / total:.0%} of hard savings"


def _breakdowns(spend: dict) -> None:
    left, right = st.columns(2)
    with left:
        savings = spend["savings"]
        charts.draw(
            charts.savings_by_buyer(savings), _savings_title(savings), key="savings", height=380
        )
        st.caption("Hard savings and cost avoidance are different things and are never added up.")
    with right:
        _spend_by(spend)


def _spend_by(spend: dict) -> None:
    """One chart, three ways to cut spend."""
    by = st.segmented_control(
        "Spend by",
        ["category", "buyer", "month"],
        default="category",
        required=True,
        format_func=str.capitalize,
        key="spend_by",
        label_visibility="collapsed",
    )
    frame = spend["by"][by]
    if by == "month":
        peak = frame.loc[frame["spend"].idxmax()]
        fig = charts.spend_by_month(frame)
        title = f"Spend peaked in {peak['month']:%B %Y}"
    else:
        name = {"category": "category_name", "buyer": "buyer_name"}[by]
        frame = frame.sort_values("spend")
        top = frame.iloc[-1]
        fig = charts.bars_across(frame[name], frame["spend"], "Spend (USD)")
        title = f"Largest {by}: {top[name]}, {top['spend'] / frame['spend'].sum():.0%} of spend"
    charts.draw(fig, title, key="spend_by_chart", height=360)
    if by == "month":
        st.caption("The first and the last month are partial.")


page()

"""Suppliers: who should we talk to first?"""

import streamlit as st

from ui import charts, data, drawers, parts, queries, text
from ui.filters import filter_bar
from ui.weights import are_custom, weight_sliders


def page() -> None:
    parts.title_row("Suppliers", "Who should we talk to first, and what is the approach?")
    kpis = st.container()
    filters = filter_bar(
        "Filters choose the suppliers. Spend and scores here always cover 12 months"
    )
    heading = st.container()
    table = st.container()
    result = data.load(queries.suppliers, filters, weight_sliders())
    ranked = result["ranked"]
    with kpis:
        _kpis(result)
    heading.markdown("#### Negotiation priority")
    if are_custom():
        heading.caption(
            ":material/tune: With your own weights. The Analyst page uses the default weights."
        )
    with table:
        _ranking(ranked)
    _kraljic(result["quadrants"])
    parts.how_calculated(result["sql"])
    drawers.show()


def _kpis(result: dict) -> None:
    ranked, quadrants = result["ranked"], result["quadrants"]
    strategic = quadrants[quadrants["quadrant"] == "strategic"]
    missing, missing_spend = result["no_agreement"]
    expiring, expiring_spend = result["expiring"]
    first = ranked.iloc[0] if len(ranked) else None
    parts.kpi_row(
        [
            {
                "label": "Talk to first",
                "value": "–" if first is None else text.short_name(first["vendor_name"]),
                "help": parts.definition("negotiation_priority"),
            }
            | parts.note(
                "No supplier matches" if first is None else f"{first['score']:.1f} points"
            ),
            {
                "label": "Suppliers without agreement",
                "value": f"{missing}",
                "help": "Neither a contract nor a valid info record. Counts all categories, also "
                "maintenance and IT.",
            }
            | parts.note(f"{text.money(missing_spend)} spend in 12 months"),
            {
                "label": "Contracts ending in 90 days",
                "value": f"{expiring}",
                "help": parts.definition("contract_status"),
            }
            | parts.note(f"{text.money(expiring_spend)} spend in 12 months"),
            {
                "label": "Strategic categories",
                "value": f"{len(strategic)} of {len(quadrants)}",
                "help": parts.definition("kraljic_quadrant"),
            }
            | parts.note(
                f"{text.percent(strategic['profit_impact'].sum(), 0)} of addressable spend"
            ),
        ]
    )


def _ranking(ranked) -> None:
    shown = ranked.assign(
        contract=ranked["contract_status"].map(text.CONTRACTS),
        price_trend_12m=ranked["price_trend_12m"] * 100,
        otif=ranked["otif"] * 100,
    )
    parts.table(
        shown,
        {
            "rank": st.column_config.NumberColumn("#", width=40),
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=195),
            "score": st.column_config.ProgressColumn(
                "Score", min_value=0, max_value=100, format="%.1f", width=115,
                help=parts.definition("negotiation_priority"),
            ),
            "reasons": st.column_config.TextColumn(
                "Main reasons", width=270, help="What adds the most points, largest first"
            ),
            "annual_spend": parts.money_column(
                "Spend, 12 months", help=parts.definition("spend"), width=120
            ),
            "contract": st.column_config.TextColumn(
                "Contract", help=parts.definition("contract_status"), width=110
            ),
            "price_trend_12m": st.column_config.NumberColumn(
                "Price change", format="%+.1f%%", help=parts.definition("price_trend_12m"),
                width=90,
            ),
            "otif": parts.percent_column("OTIF", help=parts.definition("otif"), width=65),
        },
        key="priority",
        targets=[("supplier", vendor, "Priority") for vendor in ranked["LIFNR"]],
        records=[f"negotiation:{vendor}" for vendor in ranked["LIFNR"]],
        total=f"{text.money(ranked['annual_spend'].sum())} spend, {len(ranked)} suppliers",
        empty="No supplier matches these filters.",
        rows=8,
    )  # fmt: skip


def _kraljic(quadrants) -> None:
    st.markdown("#### Approach by category")
    strategic = quadrants[quadrants["quadrant"] == "strategic"]["category_name"].tolist()
    left, right = st.columns([1.1, 1])
    with left:
        names = [name.split(" ")[0] for name in strategic]
        title = (
            f"{', '.join(names)}: high spend and hard to replace, so partner with these"
            if names
            else "No category is both high in spend and hard to replace"
        )
        charts.draw(charts.kraljic(quadrants, text.QUADRANTS), title, key="kraljic", height=430)
    with right:
        shown = quadrants.assign(
            quadrant=quadrants["quadrant"].map(text.QUADRANTS),
            profit_impact=quadrants["profit_impact"] * 100,
            single_source_share=quadrants["single_source_share"] * 100,
        )
        parts.table(
            shown,
            {
                "category_name": st.column_config.TextColumn(
                    "Category", help="T023T.WGBEZ", width=165
                ),
                "quadrant": st.column_config.TextColumn("Quadrant and approach", width=165),
                "profit_impact": parts.percent_column(
                    "Spend", width=60, help="Share of addressable spend, 12 months"
                ),
                "vendors": st.column_config.NumberColumn("Suppliers", width=70),
                "single_source_share": parts.percent_column(
                    "One source", width=80, help="Share of spend on parts with a single supplier"
                ),
            },
            key="categories",
            total=f"{text.money(quadrants['addressable_spend'].sum())} addressable spend",
            rows=12,
        )


page()

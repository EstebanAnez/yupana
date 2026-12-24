"""Suppliers: who should we talk to first?"""

import streamlit as st

from engine.config import param
from ui import charts, data, drawers, parts, queries, sentences, text
from ui.filters import filter_bar
from ui.weights import are_custom, weight_sliders


def _write_brief(first) -> None:
    """The page's primary button: a brief for the supplier to talk to first."""
    problem = drawers.brief_problem()
    if first is not None and st.button(
        f"Write a brief for {text.short_name(first['vendor_name'])}", key="brief_first",
        type="primary", icon=":material/arrow_forward:", icon_position="right",
        disabled=bool(problem), help=problem or None,
    ):  # fmt: skip
        st.session_state["write_brief"] = first["LIFNR"]
        st.session_state["drawer"] = ("brief", first["LIFNR"])


def page() -> None:
    buttons = parts.title_row("Suppliers", "Who should we talk to first, and what is the approach?")
    said, kpis = st.container(), st.container()
    filters = filter_bar(
        "Filters choose the suppliers. Spend and scores here always cover 12 months"
    )
    heading = st.container()
    table = st.container()
    result = data.load(queries.suppliers, filters, weight_sliders())
    ranked = result["ranked"]
    with buttons:
        _write_brief(ranked.iloc[0] if len(ranked) else None)
    with said:
        parts.say(*sentences.suppliers(ranked))
    with kpis:
        _kpis(result)
    heading.markdown("### Negotiation priority")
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
    sql = result["sql"]
    points = ""
    if first is not None:
        parts_of = [c for c in ranked.columns if c.startswith("points_")]
        points = " + ".join(f"{first[c]:.1f}" for c in parts_of) + f" = {first['score']:.1f} of 100"
    agreements = result["no_agreement_rows"][["vendor_name", "annual_spend"]].rename(
        columns={"vendor_name": "Supplier", "annual_spend": "Spend, 12 months"}
    )
    ending = result["expiring_rows"][["vendor_name", "days_left", "annual_spend"]].rename(
        columns={"vendor_name": "Supplier", "days_left": "Days left",
                 "annual_spend": "Spend, 12 months"}
    )  # fmt: skip
    categories = quadrants[["category_name", "quadrant", "profit_impact", "supply_risk"]].rename(
        columns={"category_name": "Category", "quadrant": "Quadrant",
                 "profit_impact": "Profit impact", "supply_risk": "Supply risk"}
    )  # fmt: skip
    medians = quadrants.iloc[0] if len(quadrants) else None
    parts.kpi_row(
        [
            {
                "label": "Talk to first",
                "value": "–" if first is None else text.short_name(first["vendor_name"]),
                "help": parts.definition("negotiation_priority"),
                "source": "negotiation_priority",
            }
            | parts.note("No supplier matches" if first is None else f"{first['score']:.1f} of 100")
            | (parts.how(points, sql=sql["negotiation_priority"]) if points else {}),
            {
                "label": "Suppliers without agreement",
                "value": f"{missing}",
                "help": "Neither a contract nor a valid info record. Counts all categories, also "
                "maintenance and IT.",
                "source": "contract_status · EINA",
            }
            | parts.note(f"{text.money(missing_spend)} spend in 12 months")
            | parts.how(
                f"{missing} suppliers with no contract and no info record; "
                f"${missing_spend:,.0f} spend",
                agreements,
                sql["negotiation_priority"],
            ),
            {
                "label": "Contracts ending in 90 days",
                "value": f"{expiring}",
                "help": parts.definition("contract_status"),
                "source": "contract_status",
            }
            | parts.note(f"{text.money(expiring_spend)} spend in 12 months")
            | parts.how(
                f"{expiring} suppliers with a contract ending in 90 days; "
                f"${expiring_spend:,.0f} spend",
                ending,
                sql["negotiation_priority"],
            ),
            {
                "label": "Strategic categories",
                "value": f"{len(strategic)} of {len(quadrants)}",
                "help": parts.definition("kraljic_quadrant"),
                "source": "kraljic_quadrant",
            }
            | parts.note(
                f"{text.percent(strategic['profit_impact'].sum(), 0)} of addressable spend"
            )
            | (
                parts.how(
                    f"{len(strategic)} of {len(quadrants)} categories above both medians: "
                    f"profit impact {text.percent(medians['profit_impact_median'])}, "
                    f"supply risk {medians['supply_risk_median']:.2f}",
                    categories,
                    sql["kraljic_quadrant"],
                )
                if medians is not None
                else {}
            ),
        ]
    )


def _ranking(ranked) -> None:
    target = param("negotiation_priority", "otif_target")
    shown = ranked.assign(
        contract=parts.as_chips(ranked["contract_status"].map(text.CONTRACTS)),
        price_trend_12m=ranked["price_trend_12m"] * 100,
        otif=parts.as_chips(ranked["otif"].map(text.otif)),
    )
    parts.table(
        shown,
        {
            "rank": st.column_config.NumberColumn("#", width=36),
            "vendor_name": st.column_config.TextColumn("Supplier", help="LFA1.NAME1", width=205),
            "score": st.column_config.ProgressColumn(
                "Priority score (0 to 100)", min_value=0, max_value=100, format="%.1f", width=170,
                help=parts.definition("negotiation_priority"),
            ),
            "reasons": st.column_config.TextColumn(
                "Main reasons", width=225, help="What adds the most points, largest first"
            ),
            "annual_spend": parts.money_column(
                "Spend, 12 months", help=parts.definition("spend"), width=112
            ),
            "contract": parts.chips_column(
                "Contract", list(text.CONTRACTS.values()),
                help=parts.definition("contract_status"), width=105,
            ),
            "price_trend_12m": st.column_config.NumberColumn(
                "Price change", format="%+.1f%%", help=parts.definition("price_trend_12m"),
                width=85,
            ),
            "otif": parts.chips_column(
                "OTIF", [text.otif(v) for v in ranked["otif"]],
                help=f"{parts.definition('otif')} Needs review: below {target:.0%}.", width=140,
            ),
        },
        key="priority",
        targets=[("supplier", vendor, "Priority") for vendor in ranked["LIFNR"]],
        records=[f"negotiation:{vendor}" for vendor in ranked["LIFNR"]],
        total=f"{text.money(ranked['annual_spend'].sum())} spend, {len(ranked)} suppliers",
        empty="No supplier matches these filters.",
        rows=8,
    )  # fmt: skip


def _kraljic(quadrants) -> None:
    st.markdown("### Approach by category")
    strategic = quadrants[quadrants["quadrant"] == "strategic"]["category_name"].tolist()
    left, right = st.columns([1.1, 1])
    with left:
        names = [name.split(" ")[0] for name in strategic]
        title = (
            f"Partner with {', '.join(names)}: costly and hard to replace"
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

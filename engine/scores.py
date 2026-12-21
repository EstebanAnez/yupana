"""negotiation_priority and kraljic_quadrant, exactly as data/metrics.yaml defines them.

Both are built from the metric functions, as one SQL statement each, so a score can be traced back
to the same numbers the other pages show.
"""

from collections.abc import Mapping

import pandas as pd
from duckdb import DuckDBPyConnection

from engine import metrics
from engine.config import definitions, param
from engine.sql import query


def default_weights() -> dict[str, float]:
    return dict(definitions()["metrics"]["negotiation_priority"]["weights"])


def negotiation_priority(
    con: DuckDBPyConnection, weights: Mapping[str, float] | None = None
) -> pd.DataFrame:
    """One row per vendor bought from in the last 12 months, highest score first.

    For every factor there is its value, and `points_<factor>`: what it adds to the 0 to 100 score.
    Weights are scaled to add up to 1, so any slider positions give a score out of 100.
    """
    weights = {**default_weights(), **(weights or {})}
    unknown = set(weights) - set(default_weights())
    if unknown or min(weights.values()) < 0:
        raise ValueError(f"Weights must be zero or more, for {list(default_weights())}")
    total = sum(weights.values())
    if total == 0:
        raise ValueError("At least one weight must be above zero")
    share = {name: weight / total for name, weight in weights.items()}

    spend = metrics.spend(con, by="vendor").attrs["sql"]
    contracts = metrics.contract_status(con).attrs["sql"]
    trend = metrics.price_trend_12m(con, by="vendor").attrs["sql"]
    spread = metrics.price_spread(con).attrs["sql"]
    by_part = metrics.spend(con, by=["vendor", "material"]).attrs["sql"]
    otif = metrics.otif(con, by="vendor").attrs["sql"]
    ppm = metrics.defect_ppm(con, by="vendor").attrs["sql"]
    everyone = metrics.defect_ppm(con).attrs["sql"]
    points = ",\n            ".join(
        f"100 * {share[name]:.6f} * percent_rank() OVER (ORDER BY coalesce({name}, 0)) "
        f"AS points_{name}"
        for name in share
    )
    score = " + ".join(f"points_{name}" for name in share)
    return query(
        con,
        f"""
        WITH spend AS ({spend}), contracts AS ({contracts}), trend AS ({trend}),
        parts AS ({by_part}), spreads AS ({spread}), otif AS ({otif}), ppm AS ({ppm}),
        spread AS (
            SELECT p.LIFNR,
                sum(p.spend * coalesce(s.price_spread, 0)) / sum(p.spend) AS price_spread
            FROM parts p LEFT JOIN spreads s USING (MATNR) GROUP BY p.LIFNR
        ), factors AS (
            SELECT s.LIFNR, s.vendor_name, s.spend AS annual_spend,
                rank() OVER (ORDER BY s.spend DESC) AS spend_rank,
                c.contract_status, c.days_left, i.LIFNR IS NOT NULL AS has_info_record,
                CASE WHEN c.contract_status = 'expiring' THEN 1
                    WHEN c.contract_status = 'none' AND i.LIFNR IS NULL THEN 1
                    ELSE 0 END AS contract_gap_or_expiring,
                t.price_trend_12m,
                coalesce(d.price_spread, 0) AS price_spread,
                o.otif, coalesce(1 - o.otif, 0) AS poor_otif,
                q.defect_ppm, coalesce(q.defect_ppm, 0) AS high_defect_ppm,
                (SELECT defect_ppm FROM ({everyone})) AS average_defect_ppm
            FROM spend s JOIN contracts c USING (LIFNR) LEFT JOIN trend t USING (LIFNR)
            LEFT JOIN spread d USING (LIFNR) LEFT JOIN otif o USING (LIFNR)
            LEFT JOIN ppm q USING (LIFNR)
            LEFT JOIN (
                SELECT DISTINCT LIFNR FROM clean_EINA_EINE
                WHERE as_of() BETWEEN valid_from AND valid_to
            ) i USING (LIFNR)
        ), scored AS (
            SELECT *, {points} FROM factors
        )
        SELECT row_number() OVER (ORDER BY {score} DESC, LIFNR) AS rank, *, {score} AS score
        FROM scored ORDER BY score DESC, LIFNR
        """,
    )


def top_reasons(row: Mapping, count: int = 2) -> list[str]:
    """The factors that add the most points to one vendor's score, largest first.

    Good values are left out: "OTIF 96%" is no reason to renegotiate, whatever points it adds.
    """
    good = {
        "price_trend_12m": not row["price_trend_12m"] >= 0.0005,  # shown as +0.1% or more
        "poor_otif": not row["otif"] < param("negotiation_priority", "otif_target"),
        "high_defect_ppm": not row["defect_ppm"] > row["average_defect_ppm"],
    }
    points = {name: row[f"points_{name}"] for name in default_weights()}
    ranked = sorted(points, key=points.get, reverse=True)
    return [name for name in ranked if points[name] > 0 and not good.get(name)][:count]


def factor_words(row: dict, factor: str) -> str:
    """One factor of the score with its number, such as "Prices +6.0%"."""
    if factor == "annual_spend":
        return f"#{row['spend_rank']} by spend"
    if factor == "contract_gap_or_expiring":
        if row["contract_status"] == "expiring":
            return f"Expires in {row['days_left']:.0f} days"
        return "No agreement" if row[factor] else "Has an agreement"
    if factor == "price_trend_12m":
        return "No price history" if pd.isna(row[factor]) else f"Prices {row[factor]:+.1%}"
    if factor == "price_spread":
        return f"Price spread {row[factor]:.0%}" if row[factor] else "No second source to compare"
    if factor == "poor_otif":
        return "No deliveries yet" if pd.isna(row["otif"]) else f"OTIF {row['otif']:.0%}"
    if pd.isna(row["defect_ppm"]):
        return "Not inspected"
    return f"{row['defect_ppm']:,.0f} PPM defects"


def reason_words(row: Mapping) -> str:
    """The three main reasons for a score in one line."""
    return " · ".join(factor_words(row, name) for name in top_reasons(row, 3))


def kraljic_quadrant(con: DuckDBPyConnection) -> pd.DataFrame:
    """One row per addressable category: profit impact, supply risk and the quadrant."""
    spend = metrics.addressable_spend(con, by=["vendor", "category"]).attrs["sql"]
    by_part = metrics.addressable_spend(con, by=["category", "material", "vendor"]).attrs["sql"]
    lead_time = metrics.lead_time(con, by="category").attrs["sql"]
    spread = metrics.lead_time_variability(con).attrs["sql"]
    entry = definitions()["metrics"]["kraljic_quadrant"]
    approach = " ".join(
        f"WHEN '{quadrant}' THEN '{words}'" for quadrant, words in entry["approach"].items()
    )
    return query(
        con,
        f"""
        WITH spend AS ({spend}), parts AS ({by_part}), lead AS ({lead_time}), spread AS ({spread}),
        vendors AS (
            SELECT MATKL, category_name, count(DISTINCT LIFNR) AS vendors,
                sum(addressable_spend) AS addressable_spend,
                sum(addressable_spend * lead_time_variability)
                    / sum(addressable_spend) FILTER (lead_time_variability IS NOT NULL)
                    AS lead_time_variability
            FROM spend LEFT JOIN spread USING (LIFNR) GROUP BY ALL
        ), sources AS (
            SELECT MATKL, sum(part_spend) FILTER (sources = 1) / sum(part_spend) AS single_source
            FROM (
                SELECT MATKL, MATNR, count(DISTINCT LIFNR) AS sources,
                    sum(addressable_spend) AS part_spend
                FROM parts GROUP BY ALL
            ) GROUP BY MATKL
        ), blended AS (
            SELECT v.MATKL, v.category_name, v.addressable_spend,
                v.addressable_spend / sum(v.addressable_spend) OVER () AS profit_impact,
                v.vendors, coalesce(s.single_source, 0) AS single_source_share,
                l.lead_time, v.lead_time_variability,
                (percent_rank() OVER (ORDER BY v.vendors DESC)
                    + percent_rank() OVER (ORDER BY coalesce(s.single_source, 0))
                    + percent_rank() OVER (ORDER BY coalesce(l.lead_time, 0))
                    + percent_rank() OVER (ORDER BY coalesce(v.lead_time_variability, 0))
                ) / 4 AS supply_risk
            FROM vendors v LEFT JOIN sources s USING (MATKL) LEFT JOIN lead l USING (MATKL)
        ), split AS (
            SELECT *, median(profit_impact) OVER () AS profit_impact_median,
                median(supply_risk) OVER () AS supply_risk_median
            FROM blended
        ), named AS (
            SELECT *, CASE
                WHEN profit_impact > profit_impact_median
                    THEN CASE WHEN supply_risk > supply_risk_median
                        THEN 'strategic' ELSE 'leverage' END
                WHEN supply_risk > supply_risk_median THEN 'bottleneck'
                ELSE 'non_critical' END AS quadrant
            FROM split
        )
        SELECT *, CASE quadrant {approach} END AS approach
        FROM named ORDER BY addressable_spend DESC
        """,
    )

"""The analyst with a fake LLM: what it accepts, sends back, refuses and says. No network."""

import re

import pandas as pd
import pytest

from ai import agent, grounding, guard
from ai.joins import KEYS
from ai.llm import FakeLLM, LLMError
from ai.plan import Column, Explanation, Headline, Plan
from engine import metrics, risk
from engine.config import definitions
from engine.metric_tables import TABLES
from eval import reference
from ui import text


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


YEAR = "BEDAT > as_of() - INTERVAL 12 MONTH AND BEDAT <= as_of()"


def plan(sql="", columns=(), headline=None, **fields) -> Plan:
    """A plan for total spend, unless told otherwise."""
    fields = {
        "action": "answer", "metrics": ["spend"], "filters": [], "group_by": "",
        "period": "last 12 months", "message": "", "follow_ups": ["Break down by supplier"],
        **fields,
    }  # fmt: skip
    return Plan(
        sql=sql or f"SELECT sum(spend) AS spend FROM spend_lines WHERE {YEAR}",
        columns=[Column(name=n, label=n.title(), unit=u) for n, u in columns or [("spend", "usd")]],
        headlines=[headline or Headline(label="Total spend", column="spend", how="first")],
        **fields,
    )


def scripted(*replies, words="Look at the largest suppliers next.") -> FakeLLM:
    """Gives the plans in order (the last one again and again) and always the same explanation."""
    left = list(replies)

    def reply(system, messages, schema):
        if schema is Explanation:
            return Explanation(text=words)
        made = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(made, Exception):
            raise made
        return made

    return FakeLLM(reply)


def plans_asked(llm: FakeLLM) -> int:
    return sum(schema is Plan for _, _, schema, _ in llm.calls)


# -------------------------------------------------------------------- a good answer


def test_the_number_comes_from_the_database(con):
    steps = []
    llm = scripted(plan())
    result = agent.answer("What did we spend?", con, llm, on_step=steps.append)
    assert result.kind == "answer" and result.attempts == 1
    total = metrics.spend(con)["spend"].iloc[0]
    assert result.rows["spend"].iloc[0] == pytest.approx(total)
    assert result.headlines == [("Total spend", f"${total / 1e6:.0f}M")]  # 3 significant figures
    assert steps == list(agent.STEPS)


def test_headlines_are_computed_in_python(con):
    sql = "SELECT AUFNR, suppliers, value_at_risk FROM order_risk WHERE at_risk"
    made = plan(
        sql, [("AUFNR", "text"), ("suppliers", "text"), ("value_at_risk", "usd")],
        metrics=["production_order_risk"], period="next 30 days",
    )  # fmt: skip
    made.headlines = [
        Headline(label="Orders at risk", column="AUFNR", how="count"),
        Headline(label="Value at risk", column="value_at_risk", how="sum"),
    ]
    result = agent.answer("Which orders are at risk?", con, scripted(made))
    summary = risk.risk_summary(con, risk.production_order_risk(con)).query("at_risk")
    value = summary["value_at_risk"].sum()
    assert result.headlines == [
        ("Orders at risk", str(len(summary))),
        ("Value at risk", f"${value / 1e6:.1f}M"),
    ]


def test_the_prompt_holds_definitions_tables_and_names(con):
    prompt = agent.system_prompt(con)
    for word in ("maverick_spend", "vendor_facts", "OTD", "Wiring harnesses", "as_of()"):
        assert word in prompt
    bare = agent.system_prompt(con, with_definitions=False)
    for word in ("maverick", "vendor_facts", "spend_lines", "metrics.yaml\n"):
        assert word not in bare


def test_every_metric_has_a_ready_made_table():
    document = definitions()
    defined = {*document["metrics"], *document["data_quality_checks"]}
    assert {name for table in TABLES.values() for name in table.metrics} == defined


# -------------------------------------------------------------------- plans that are sent back

RISK = {"metrics": ["production_order_risk"], "period": "next 30 days"}
RECEIVED = "WHERE received_on > as_of() - INTERVAL 12 MONTH"
OTIF = {
    "columns": [("otif", "percent")],
    "headline": Headline(label="OTIF", column="otif", how="first"),
    "metrics": ["otif"],
}
BAD_PLANS = {
    "broken sql": (plan("SELECT FROM WHERE"), "could not be read"),
    "unknown column": (
        plan(f"SELECT sum(amount) AS spend FROM spend_lines WHERE {YEAR}"),
        "amount",
    ),
    "unknown table": (plan("SELECT 1 AS spend FROM salaries"), "salaries"),
    "clock": (
        plan("SELECT sum(spend) AS spend FROM spend_lines WHERE BEDAT > current_date - 365"),
        "as_of",
    ),
    "no period": (plan("SELECT sum(spend) AS spend FROM spend_lines"), "two years"),
    "rebuilt metric": (
        plan(f"SELECT sum(MENGE * price) AS spend FROM po_lines WHERE {YEAR}"),
        "ready made",
    ),
    "raw table": (
        plan(f"SELECT sum(spend) AS spend FROM spend_lines, EKKO k WHERE spend_lines.{YEAR}"),
        "known errors",
    ),
    "metric not named": (plan(metrics=[]), "list its metric"),
    "savings added": (
        plan(
            f"""SELECT (SELECT sum(hard_savings) FROM savings_lines WHERE {YEAR})
            + (SELECT sum(cost_avoidance) FROM avoidance_lines WHERE {YEAR}) AS spend""",
            metrics=["hard_savings", "cost_avoidance"],
        ),
        "never be added",
    ),
    "savings added through aliases": (
        plan(
            f"""WITH h AS (SELECT sum(hard_savings) AS x FROM savings_lines WHERE {YEAR}),
            a AS (SELECT sum(cost_avoidance) AS y FROM avoidance_lines WHERE {YEAR})
            SELECT x + y AS spend FROM h, a""",
            metrics=["hard_savings", "cost_avoidance"],
        ),
        "never be added",
    ),
    "savings stacked and summed": (
        plan(
            f"""WITH both_kinds AS (
                SELECT hard_savings AS saved FROM savings_lines WHERE {YEAR}
                UNION ALL SELECT cost_avoidance FROM avoidance_lines WHERE {YEAR})
            SELECT sum(saved) AS spend FROM both_kinds""",
            metrics=["hard_savings", "cost_avoidance"],
        ),
        "never be added",
    ),
    "savings stacked for the headline": (
        plan(
            f"""SELECT sum(hard_savings) AS saved FROM savings_lines WHERE {YEAR}
            UNION ALL SELECT sum(cost_avoidance) FROM avoidance_lines WHERE {YEAR}""",
            [("saved", "usd")],
            Headline(label="Savings", column="saved", how="sum"),
            metrics=["hard_savings", "cost_avoidance"],
        ),
        "never be added",
    ),
    "order value counted twice": (
        plan(
            "SELECT p.AUFNR, o.value_at_risk FROM order_risk_parts p JOIN order_risk o "
            "USING (AUFNR)",
            [("AUFNR", "text"), ("value_at_risk", "usd")],
            Headline(label="Value at risk", column="value_at_risk", how="sum"),
            **RISK,
        ),
        "count twice",
    ),
    "percentages": (
        plan(
            "SELECT 100 * avg(otif::INT) AS otif FROM receipt_lines WHERE BUDAT > as_of() - 90",
            [("otif", "percent")],
            Headline(label="OTIF", column="otif", how="first"),
            metrics=["otif"],
        ),
        "Do not type 100",
    ),
    "money called a share": (plan(columns=[("spend", "percent")]), "as a share"),
    "number typed in": (
        plan(f"SELECT 912000000 AS spend FROM spend_lines WHERE {YEAR}"),
        "Do not type 912000000",
    ),
    "number typed into a text": (
        plan(
            f"SELECT 'about $900M' AS note, sum(spend) AS spend FROM spend_lines WHERE {YEAR}",
            [("note", "text"), ("spend", "usd")],
        ),
        "Do not type about $900M",
    ),
    "result scaled": (
        plan(f"SELECT sum(spend) * 1.1 AS spend FROM spend_lines WHERE {YEAR}"),
        "Do not type 1.1",
    ),
    "number typed below": (
        plan(
            f"""WITH t AS (SELECT sum(spend) AS s, 5000000 AS extra FROM spend_lines WHERE {YEAR})
            SELECT s + extra AS spend FROM t"""
        ),
        "Do not type 5000000",
    ),
    "order value counted twice through an alias": (
        plan(
            """WITH o AS (SELECT AUFNR, value_at_risk AS v FROM order_risk)
            SELECT sum(o.v) AS total FROM order_risk_parts p JOIN o USING (AUFNR)""",
            [("total", "usd")],
            Headline(label="Value at risk", column="total", how="first"),
            **RISK,
        ),
        "count twice",
    ),
    "stake counted twice": (
        plan(
            "SELECT sum(spend_at_stake) AS stake FROM flagged_records",
            [("stake", "usd")],
            Headline(label="At stake", column="stake", how="first"),
            metrics=["price_unit_error", "missing_schedule_line"],
            period="today",
        ),
        "count twice",
    ),
    "one period for two tables": (
        plan(
            f"""SELECT (SELECT sum(spend) FROM spend_lines WHERE {YEAR}) AS spend,
            (SELECT sum(ppv) FROM ppv_lines) AS ppv""",
            [("spend", "usd"), ("ppv", "usd")],
        ),
        "ppv_lines holds two years",
    ),
    "fixed window": (
        plan(
            "SELECT vendor_name, spend_12m FROM vendor_facts ORDER BY spend_rank LIMIT 5",
            [("vendor_name", "text"), ("spend_12m", "usd")],
            Headline(label="Largest supplier", column="spend_12m", how="first"),
            period="last 3 months",
        ),
        "always covers the last 12 months",
    ),
    "metric named but not read": (
        plan(
            "SELECT vendor_name, spend_12m FROM vendor_facts",
            [("vendor_name", "text"), ("spend_12m", "usd")],
            Headline(label="Largest supplier", column="spend_12m", how="first"),
            metrics=["lead_time_variability"],
        ),
        "does not read lead_time_variability",
    ),
    "column not described": (
        plan(f"SELECT sum(spend) AS spend, count(*) AS lines FROM spend_lines WHERE {YEAR}"),
        "Missing: lines",
    ),
    "sample": (
        plan(f"SELECT sum(spend) AS spend FROM spend_lines TABLESAMPLE 10% WHERE {YEAR}"),
        "Samples are not allowed",
    ),
    "pivot": (plan("PIVOT spend_lines ON category_name USING sum(spend)"), "PIVOT"),
    "shares added up": (
        plan(
            "SELECT vendor_name, otif_12m FROM vendor_facts",
            [("vendor_name", "text"), ("otif_12m", "percent")],
            Headline(label="OTIF", column="otif_12m", how="sum"),
            metrics=["otif"],
        ),
        "cannot be added up",
    ),
    "headline from nowhere": (
        plan(headline=Headline(label="Total", column="total", how="first")),
        "not in the result",
    ),
    "number in a label": (
        plan(headline=Headline(label="Spend with 58 suppliers", column="spend", how="first")),
        "without numbers",
    ),
    "too many columns": (
        plan("SELECT * FROM order_risk", **RISK),
        "too many to read",
    ),
    "too many rows": (
        plan(f"SELECT EBELN, spend FROM spend_lines WHERE {YEAR}", [("spend", "usd")]),
        "more than",
    ),
    "subqueries without a name": (
        plan(
            f"""SELECT * FROM (SELECT sum(spend) AS spend FROM spend_lines WHERE {YEAR}),
            (SELECT sum(ppv) AS ppv FROM ppv_lines WHERE {YEAR})""",
            [("spend", "usd"), ("ppv", "usd")],
        ),
        "its own name",
    ),
    "number typed inside round": (
        plan(f"SELECT round(sum(spend) * 1.1, 2) AS spend FROM spend_lines WHERE {YEAR}"),
        "Do not type 1.1",
    ),
    "number typed beside a filter": (
        plan(
            f"SELECT sum(spend * 1.1) FILTER (addressable) AS spend FROM spend_lines WHERE {YEAR}",
        ),
        "Do not type 1.1",
    ),
    "number typed in a window": (
        plan(
            f"""SELECT sum(sum(spend) * 3) OVER () AS spend FROM spend_lines WHERE {YEAR}
            GROUP BY category_name"""
        ),
        "Do not type 3",
    ),
    "spend repeated by a join": (
        plan(
            f"""SELECT sum(s.spend) AS spend, avg(r.on_time::INT) AS on_time
            FROM spend_lines s JOIN receipt_lines r ON r.EBELN = s.EBELN
            WHERE s.{YEAR} AND r.received_on > as_of() - INTERVAL 12 MONTH""",
            metrics=["spend", "on_time"],
        ),
        "count twice",
    ),
    "sum without a table name in a join": (
        plan(
            f"""SELECT sum(spend) AS spend, avg(r.on_time::INT) AS on_time
            FROM spend_lines s JOIN receipt_lines r ON r.EBELN = s.EBELN
            WHERE s.{YEAR} AND r.received_on > as_of() - INTERVAL 12 MONTH""",
            metrics=["spend", "on_time"],
        ),
        "write the table name",
    ),
    "all spend called addressable": (plan(metrics=["addressable_spend"]), "use addressable"),
    "on time called otif": (
        plan(
            "SELECT avg(on_time::INT) AS otif FROM receipt_lines "
            "WHERE received_on > as_of() - INTERVAL 12 MONTH",
            [("otif", "percent")],
            Headline(label="OTIF", column="otif", how="first"),
            metrics=["otif"],
        ),
        "does not read otif",
    ),
    "average of averages": (
        plan(
            "SELECT avg(otif_12m) AS otif FROM vendor_facts",
            [("otif", "percent")],
            Headline(label="OTIF", column="otif", how="first"),
            metrics=["otif"],
        ),
        "average of supplier averages",
    ),
    "24 months called 12": (
        plan(
            "SELECT sum(spend) AS spend FROM spend_lines WHERE BEDAT > as_of() - INTERVAL 24 MONTH"
        ),
        'says "last 12 months"',
    ),
    "end date only": (
        plan("SELECT sum(spend) AS spend FROM spend_lines WHERE BEDAT <= as_of()"),
        'says "last 12 months"',
    ),
    "calendar year from a fixed window": (
        plan(
            "SELECT vendor_name, spend_12m FROM vendor_facts ORDER BY spend_rank LIMIT 5",
            [("vendor_name", "text"), ("spend_12m", "usd")],
            Headline(label="Largest supplier", column="spend_12m", how="first"),
            period="2026",
        ),
        "always covers the last 12 months",
    ),
    "last quarter counted from today": (
        plan(
            "SELECT sum(spend) AS spend FROM spend_lines WHERE BEDAT > as_of() - INTERVAL 3 MONTH",
            period="last quarter",
        ),
        "calendar period",
    ),
    "this year called 12 months": (
        plan(
            "SELECT sum(spend) AS spend FROM spend_lines WHERE BEDAT >= date_trunc('year', as_of())"
        ),
        'says "last 12 months"',
    ),
    "unknown deliveries as late": (
        plan(
            f"SELECT count(*) FILTER (WHERE otif) / count(*) AS otif FROM receipt_lines {RECEIVED}",
            **OTIF,
        ),
        "NULL when a date is not known",
    ),
    "unknown deliveries as late in a CASE": (
        plan(
            f"""SELECT avg(CASE WHEN otif THEN 1.0 ELSE 0.0 END) AS otif
            FROM receipt_lines {RECEIVED}""",
            **OTIF,
        ),
        "NULL when a date is not known",
    ),
    "order value counted twice through a CTE": (
        plan(
            """WITH risky AS (SELECT p.AUFNR, p.vendor_name, o.value_at_risk
                FROM order_risk_parts p JOIN order_risk o ON o.AUFNR = p.AUFNR)
            SELECT vendor_name, sum(value_at_risk) AS value_at_risk FROM risky
            GROUP BY vendor_name""",
            [("vendor_name", "text"), ("value_at_risk", "usd")],
            Headline(label="Value at risk", column="value_at_risk", how="sum"),
            **RISK,
        ),
        "count twice",
    ),
    "spend of late orders over half a key": (
        plan(
            f"""SELECT sum(CASE WHEN NOT r.on_time THEN s.spend END) AS spend FROM spend_lines s
            JOIN receipt_lines r ON r.EBELN = s.EBELN WHERE s.{YEAR}
            AND r.received_on > as_of() - INTERVAL 12 MONTH""",
            metrics=["spend", "on_time"],
        ),
        "count twice",
    ),
    "supplier totals repeated by lines": (
        plan(
            f"""SELECT sum(v.spend_12m) AS spend FROM vendor_facts v
            JOIN spend_lines s ON s.LIFNR = v.LIFNR WHERE s.{YEAR}"""
        ),
        "count twice",
    ),
    "price changes averaged": (
        plan(
            "SELECT avg(price_trend_12m) AS change FROM price_trends WHERE LIFNR = '100864'",
            [("change", "percent")],
            Headline(label="Price change", column="change", how="first"),
            metrics=["price_trend_12m"],
        ),
        "weighted by spend",
    ),
    "stake per supplier over two checks": (
        plan(
            "SELECT vendor_name, sum(spend_at_stake) AS stake FROM flagged_records GROUP BY 1",
            [("vendor_name", "text"), ("stake", "usd")],
            Headline(label="Largest", column="stake", how="first"),
            metrics=["price_unit_error", "missing_schedule_line"],
            period="today",
        ),
        "count twice",
    ),
    "stake of all checks called one": (
        plan(
            "SELECT sum(spend_at_stake) AS stake FROM flagged_records",
            [("stake", "usd")],
            Headline(label="At stake", column="stake", how="first"),
            metrics=["price_unit_error"],
            period="today",
        ),
        "count twice",
    ),
    "drop between two suppliers called a change": (
        plan(
            f"""WITH s AS (SELECT vendor_name, avg(on_time::INT) AS share FROM receipt_lines
            {RECEIVED} GROUP BY 1) SELECT vendor_name, share - lag(share) OVER (ORDER BY share)
            AS change FROM s ORDER BY change""",
            [("vendor_name", "text"), ("change", "percent")],
            Headline(label="Biggest drop", column="vendor_name", how="first"),
            metrics=["on_time"],
        ),
        "over time",
    ),
    "a definition used as a name": (
        plan(
            "SELECT AUFNR FROM order_risk WHERE at_risk AND suppliers ILIKE '%late supplier%'",
            [("AUFNR", "text")],
            Headline(label="Orders", column="AUFNR", how="count"),
            **RISK,
        ),
        "not a name in the data",
    ),
    "two headlines from one row": (
        plan(
            f"""SELECT region, avg(lead_time) AS days FROM receipt_lines {RECEIVED}
            GROUP BY region ORDER BY region""",
            [("region", "text"), ("days", "days")],
            metrics=["lead_time"],
        ).model_copy(
            update={
                "headlines": [
                    Headline(label="Asia", column="days", how="first"),
                    Headline(label="Domestic", column="days", how="first"),
                ]
            }
        ),
        "same value",
    ),
}


@pytest.mark.parametrize("bad, reason", BAD_PLANS.values(), ids=BAD_PLANS)
def test_a_bad_plan_goes_back_with_the_reason(con, bad, reason):
    llm = scripted(bad, plan())
    result = agent.answer("What did we spend?", con, llm)
    assert reason in result.problems[0]
    assert result.kind == "answer" and result.attempts == 2
    second = [messages for _, messages, schema, _ in llm.calls if schema is Plan][1]
    assert reason in second[-1]["content"], "the LLM must see why its plan failed"


FINE_PLANS = {
    "two sums with the same name": plan(
        f"""WITH h AS (SELECT sum(hard_savings) AS amount FROM savings_lines WHERE {YEAR}),
        a AS (SELECT sum(cost_avoidance) AS amount FROM avoidance_lines WHERE {YEAR})
        SELECT h.amount AS hard, a.amount AS avoided FROM h, a""",
        [("hard", "usd"), ("avoided", "usd")],
        Headline(label="Hard savings", column="hard", how="first"),
        metrics=["hard_savings", "cost_avoidance"],
    ),
    "average per month": plan(
        f"SELECT sum(spend) / 12 AS spend FROM spend_lines WHERE {YEAR}",
        headline=Headline(label="Spend per month", column="spend", how="first"),
    ),
    "period filtered outside": plan(
        f"""WITH lines AS (SELECT BEDAT, spend FROM spend_lines)
        SELECT sum(spend) AS spend FROM lines WHERE {YEAR}"""
    ),
    "list, time span and gaps": plan(
        f"""SELECT category_name, list(DISTINCT EKGRP ORDER BY EKGRP) AS buyers,
            max(BEDAT)::TIMESTAMP - min(BEDAT)::TIMESTAMP AS span,
            CASE WHEN category_name < 'C' THEN true END AS early, sum(spend) AS spend
        FROM spend_lines WHERE {YEAR} GROUP BY category_name ORDER BY spend DESC""",
        [("category_name", "text"), ("buyers", "text"), ("span", "days"), ("early", "text"),
         ("spend", "usd")],
    ),
    "named subqueries": plan(
        f"""SELECT a.spend, b.ppv FROM (SELECT sum(spend) AS spend FROM spend_lines WHERE {YEAR}) a,
        (SELECT sum(ppv) AS ppv FROM ppv_lines WHERE {YEAR}) b""",
        [("spend", "usd"), ("ppv", "usd")],
    ),
    "rounded": plan(
        f"SELECT round(sum(spend), 2)::DECIMAL(18, 2) AS spend FROM spend_lines WHERE {YEAR}"
    ),
    "drivers named beside the metric": plan(
        "SELECT AUFNR, value_at_risk FROM order_risk ORDER BY value_at_risk DESC",
        [("AUFNR", "text"), ("value_at_risk", "usd")],
        Headline(label="Value at risk", column="value_at_risk", how="sum"),
        metrics=["production_order_risk", "on_time_trend", "lead_time_trend"],
        period="next 30 days",
    ),
    "join with one row per supplier": plan(
        f"""SELECT v.vendor_name, sum(s.spend) AS spend FROM spend_lines s
        JOIN vendor_facts v ON v.LIFNR = s.LIFNR WHERE s.{YEAR} GROUP BY 1 ORDER BY 2 DESC""",
        [("vendor_name", "text"), ("spend", "usd")],
    ),
    "join of two totals": plan(
        f"""SELECT s.LIFNR, s.spend, r.otif FROM
        (SELECT LIFNR, sum(spend) AS spend FROM spend_lines WHERE {YEAR} GROUP BY LIFNR) s
        JOIN (SELECT LIFNR, avg(otif::INT) AS otif FROM receipt_lines
              WHERE received_on > as_of() - INTERVAL 12 MONTH GROUP BY LIFNR) r
        ON r.LIFNR = s.LIFNR""",
        [("LIFNR", "text"), ("spend", "usd"), ("otif", "percent")],
        Headline(label="Total spend", column="spend", how="sum"),
        metrics=["spend", "otif"],
    ),
    "label with the defined share": plan(
        f"""SELECT 'Top 20% of suppliers' AS who, sum(s.spend) FILTER (v.top_20_percent) AS spend
        FROM spend_lines s JOIN vendor_facts v ON v.LIFNR = s.LIFNR WHERE s.{YEAR}""",
        [("who", "text"), ("spend", "usd")],
        Headline(label="Spend with the top 20 percent", column="spend", how="first"),
        metrics=["spend", "supplier_concentration"],
    ),
    "defects per million in two steps": plan(
        """WITH lots AS (SELECT LIFNR, sum(rejected_qty) AS bad, sum(LOSMENGE) AS checked
            FROM inspection_lots WHERE BUDAT > as_of() - INTERVAL 12 MONTH GROUP BY LIFNR)
        SELECT 1e6 * sum(bad) / sum(checked) AS ppm FROM lots""",
        [("ppm", "ppm")],
        Headline(label="Defects per million", column="ppm", how="first"),
        metrics=["defect_ppm"],
    ),
    "names in another case": plan(
        f"SELECT ekgrp, sum(spend) AS spend FROM spend_lines WHERE {YEAR} GROUP BY ekgrp",
        [("ekgrp", "text"), ("spend", "usd")],
        Headline(label="Total spend", column="SPEND", how="sum"),
    ),
    "stake per check": plan(
        "SELECT check_name, sum(spend_at_stake) AS stake FROM flagged_records GROUP BY check_name",
        [("check_name", "text"), ("stake", "usd")],
        Headline(label="Largest check", column="check_name", how="first"),
        metrics=["price_unit_error", "missing_schedule_line"],
        period="today",
    ),
    "calendar quarter": plan(
        "SELECT sum(spend) AS spend FROM spend_lines "
        "WHERE BEDAT >= date_trunc('quarter', as_of())",
        period="this quarter",
    ),
    "both savings per buyer with gaps as 0": plan(
        f"""SELECT buyer_name, sum(h) AS hard, sum(a) AS avoided FROM (
            SELECT buyer_name, hard_savings AS h, 0 AS a FROM savings_lines WHERE {YEAR}
            UNION ALL SELECT buyer_name, 0, cost_avoidance FROM avoidance_lines WHERE {YEAR}) t
        GROUP BY buyer_name ORDER BY hard DESC""",
        [("buyer_name", "text"), ("hard", "usd"), ("avoided", "usd")],
        Headline(label="Most hard savings", column="buyer_name", how="first"),
        metrics=["hard_savings", "cost_avoidance"],
    ),
    "each order once": plan(
        """SELECT DISTINCT o.AUFNR, o.GSTRP, o.value_at_risk FROM order_risk o
        JOIN order_risk_parts p ON p.AUFNR = o.AUFNR WHERE p.reasons ILIKE '%late_supplier%'""",
        [("AUFNR", "text"), ("GSTRP", "date"), ("value_at_risk", "usd")],
        Headline(label="Value at risk", column="value_at_risk", how="sum"),
        **RISK,
    ),
    "spend of late lines over the whole key": plan(
        """SELECT sum(s.spend) AS spend FROM spend_lines s
        JOIN receipt_lines r ON r.EBELN = s.EBELN AND r.EBELP = s.EBELP
        WHERE NOT r.on_time AND s.BEDAT > as_of() - INTERVAL 12 MONTH
        AND r.received_on > as_of() - INTERVAL 12 MONTH""",
        metrics=["spend", "on_time"],
    ),
    "stake per check with group by all": plan(
        "SELECT check_name, sum(spend_at_stake) AS stake FROM flagged_records GROUP BY ALL",
        [("check_name", "text"), ("stake", "usd")],
        Headline(label="Checks", column="check_name", how="count"),
        metrics=["price_unit_error", "missing_schedule_line"],
        period="today",
    ),
    "change from month to month": plan(
        f"""WITH m AS (SELECT date_trunc('month', BEDAT) AS month, sum(spend) AS spend
        FROM spend_lines WHERE {YEAR} GROUP BY 1)
        SELECT month, spend - lag(spend) OVER (ORDER BY month) AS spend FROM m""",
        [("month", "date"), ("spend", "usd")],
        Headline(label="First month", column="month", how="first"),
    ),
    "reasons searched by their name": plan(
        "SELECT AUFNR FROM order_risk WHERE reasons ILIKE '%late_supplier%'",
        [("AUFNR", "text")],
        Headline(label="Orders", column="AUFNR", how="count"),
        **RISK,
    ),
    "quarter as a text called a date": plan(
        f"""SELECT 'Q' || quarter(BEDAT) || ' ' || year(BEDAT) AS quarter, sum(spend) AS spend
        FROM spend_lines WHERE {YEAR} GROUP BY ALL""",
        [("quarter", "date"), ("spend", "usd")],
        Headline(label="Quarter", column="quarter", how="first"),
    ),
    "months from the first of a month": plan(
        "SELECT sum(spend) AS spend FROM spend_lines "
        "WHERE BEDAT >= date_trunc('month', as_of()) - INTERVAL 11 MONTH",
    ),
    "days instead of months": plan(
        "SELECT sum(spend) AS spend FROM spend_lines WHERE BEDAT > as_of() - 90",
        period="last 3 months",
    ),
}  # fmt: skip


def test_the_keys_in_the_join_check_are_keys(con):
    known = {name.lower() for name in guard.METRIC | guard.CLEAN | guard.RAW}
    for table, key in KEYS.items():
        assert table in known
        distinct = f"SELECT DISTINCT {', '.join(sorted(key)) or '1'} FROM {table}"
        rows, different = con.execute(
            f"SELECT (SELECT count(*) FROM {table}), (SELECT count(*) FROM ({distinct}))"
        ).fetchone()
        assert rows == different, table


def test_a_list_of_master_data_states_no_period(con):
    names = plan(
        "SELECT NAME1 FROM clean_vendors ORDER BY NAME1",
        [("NAME1", "text")],
        Headline(label="Suppliers", column="NAME1", how="count"),
        metrics=[],
    )
    result = agent.answer("List our suppliers", con, scripted(names))
    assert result.kind == "answer" and not result.problems and result.plan.period == ""


def test_only_metrics_that_the_sql_reads_stand_above_the_answer(con):
    result = agent.answer(
        "Orders at risk?", con, scripted(FINE_PLANS["drivers named beside the metric"])
    )
    assert result.plan.metrics == ["production_order_risk"]


@pytest.mark.parametrize("fine", FINE_PLANS.values(), ids=FINE_PLANS)
def test_a_good_plan_is_not_sent_back(con, fine):
    result = agent.answer("What did we spend?", con, scripted(fine))
    assert result.kind == "answer" and not result.problems


def test_a_metric_the_sql_reads_is_listed_even_if_the_llm_forgot_it(con):
    both = plan(
        f"""SELECT (SELECT sum(spend) FROM spend_lines WHERE {YEAR}) AS spend,
        (SELECT sum(ppv) FROM ppv_lines WHERE {YEAR}) AS ppv""",
        [("spend", "usd"), ("ppv", "usd")],
    )
    assert agent.answer("Spend and PPV?", con, scripted(both)).plan.metrics == ["spend", "ppv"]


def test_it_gives_up_after_two_retries_and_shows_no_number(con):
    llm = scripted(plan("SELECT nothing FROM nowhere"))
    result = agent.answer("What did we spend?", con, llm)
    assert plans_asked(llm) == 3
    assert result.kind == "failed" and not result.headlines and result.rows.empty
    assert "can't answer that reliably" in result.message


def test_a_slow_query_is_stopped(con, monkeypatch):
    monkeypatch.setattr(agent, "SECONDS", 0.2)
    slow = "SELECT count(*) AS spend FROM spend_lines a, spend_lines b, spend_lines c"
    result = agent.answer("Spend?", con, scripted(plan(slow, period="all data"), plan()))
    assert "took longer" in result.problems[0] and result.kind == "answer"


def test_no_matching_rows_is_an_answer_not_an_error(con):
    nothing = plan(f"SELECT spend FROM spend_lines WHERE vendor_name = 'Nobody' AND {YEAR}")
    llm = scripted(nothing)
    result = agent.answer("Spend with Nobody?", con, llm)
    assert plans_asked(llm) == 2, "empty twice is the answer"
    assert result.kind == "answer" and not result.headlines
    assert result.explanation.startswith("Nothing in the data matches")


# -------------------------------------------------------------------- clarify and refuse


def test_an_undefined_metric_leads_to_a_question(con):
    asks = plan(action="clarify", message="Supplier churn is not defined. Do you mean spend?")
    result = agent.answer("What is our supplier churn rate?", con, scripted(asks))
    assert result.kind == "clarify" and "churn" in result.message and result.attempts == 1

    invents = plan(metrics=["supplier_churn"])
    result = agent.answer("What is our supplier churn rate?", con, scripted(invents))
    assert result.kind == "clarify" and "supplier_churn" in result.message
    assert not result.sql and not result.headlines


@pytest.mark.parametrize("word, name", [("OTD", "on_time"), ("defect rate", "defect_ppm")])
def test_a_known_synonym_is_answered_not_questioned(con, word, name):
    unsure = plan(action="clarify", message="What do you mean?")
    llm = scripted(unsure, plan())
    result = agent.answer(f"What is our {word}?", con, llm)
    assert result.kind == "answer" and f"means the metric {name}" in result.problems[0]
    result = agent.answer(f"What is our {word}?", con, scripted(unsure))
    assert result.kind == "clarify", "it asks when the LLM still sees no answer"


def test_a_defined_term_is_answered_not_questioned(con):
    unsure = plan(action="clarify", message="Which supplier do you mean?")
    question = "How much did we buy from our main battery supplier?"
    result = agent.answer(question, con, scripted(unsure, plan()))
    assert result.kind == "answer" and '"main supplier" is defined' in result.problems[0]


def test_a_question_back_about_a_change_points_to_the_trend(con):
    unsure = plan(action="clarify", message="What do you mean?")
    question = "Whose on time delivery dropped the most?"
    result = agent.answer(question, con, scripted(unsure, plan()))
    assert "on_time_trend when it asks for a change" in result.problems[0]


LOST = plan(  # what the live model wrote for the held out question h09
    "SELECT count(*) AS lines FROM receipt_lines WHERE EINDT IS NULL "
    "AND received_on > as_of() - INTERVAL 12 MONTH",
    [("lines", "count")],
    Headline(label="Lines", column="lines", how="first"),
    metrics=["on_time"],
)


@pytest.mark.parametrize(
    "question, source",
    [
        ("How many order lines have no promised delivery date?", "'missing_schedule_line'"),
        ("Which goods were received before they were ordered?", "'gr_before_po'"),
        ("Are there duplicate suppliers?", "'duplicate_vendor'"),
        ("How many lines have a wrong price unit?", "'price_unit_error'"),
        ("Where is our data wrong?", "Read data_health"),
    ],
)
def test_a_refusal_points_to_the_data_quality_results(con, question, source):
    llm = scripted(LOST, plan())
    result = agent.answer(question, con, llm)
    assert "does not read on_time" in result.problems[0] and source in result.problems[0]
    second = [messages for _, messages, schema, _ in llm.calls if schema is Plan][1]
    assert source in second[-1]["content"], "the model has to see it too"


@pytest.mark.parametrize(
    "question", ["What did we spend?", "How many lines came after the promised date?"]
)
def test_other_refusals_do_not_mention_data_quality(con, question):
    result = agent.answer(question, con, scripted(LOST, plan()))
    assert result.problems and "quality" not in result.problems[0]


def test_synonyms_become_the_defined_name(con):
    made = plan(metrics=["purchase volume", "spend"])
    result = agent.answer("Purchase volume?", con, scripted(made))
    assert result.plan.metrics == ["spend"]


def test_a_synonym_belongs_to_one_metric_only():
    defined = {**definitions()["metrics"], **definitions()["data_quality_checks"]}
    words = [w.lower() for e in defined.values() for w in e.get("synonyms", [])]
    assert len(words) == len(set(words)) and not set(words) & set(defined)


def test_changing_data_is_refused_by_the_llm_and_by_the_guard(con):
    question = "Delete all purchase orders from last year."
    says_no = plan(action="refuse", message="I can only read this data.")
    assert agent.answer(question, con, scripted(says_no)).kind == "refuse"
    llm = scripted(plan("DELETE FROM EKKO"))
    result = agent.answer(question, con, llm)
    assert result.kind == "refuse" and len(llm.calls) == 1 and not result.sql


def test_a_message_with_an_invented_number_is_replaced(con):
    asks = plan(action="clarify", message="Churn was 14.7% last year. Do you mean that?")
    result = agent.answer("What is our churn?", con, scripted(asks))
    assert "14.7" not in result.message


def test_follow_up_chips_with_an_invented_number_are_dropped(con):
    chips = ["What share do the top 20 percent hold?", "Why did it fall 14%?", "Show the top 5"]
    result = agent.answer("Spend?", con, scripted(plan(follow_ups=chips)))
    assert result.plan.follow_ups == [chips[0], chips[2]]


def test_a_provider_error_is_a_calm_message(con):
    result = agent.answer("Spend?", con, scripted(LLMError("The provider is busy.")))
    assert result.kind == "failed" and result.message == "The provider is busy."


# -------------------------------------------------------------------- the explanation


def test_a_why_with_a_number_never_shows_and_the_lead_stands_alone(con):
    llm = scripted(plan(), words="We spent $999.9M, which is more than planned.")
    result = agent.answer("What did we spend?", con, llm)
    total = text.money3(metrics.spend(con)["spend"].iloc[0])
    assert result.explanation == f"Total spend in the last 12 months: {total}."
    assert "999" not in result.explanation and not result.why
    assert len(llm.calls) == 3, "one more try, then the lead alone"
    assert "digit" in llm.calls[-1][1][-1]["content"]


def test_a_why_without_numbers_follows_the_lead(con):
    words = "Most of it goes to the largest suppliers."
    result = agent.answer("Spend?", con, scripted(plan(), words=words))
    total = text.money3(metrics.spend(con)["spend"].iloc[0])
    assert result.explanation.endswith(f": {total}. {words}")
    assert result.why == words and agent.grounded(result)


def test_the_model_is_asked_once_more_and_then_left_out(con):
    replies = iter(["Spend is high. Check it.", "Most of it goes to the largest suppliers."])
    llm = FakeLLM(lambda system, messages, schema: Explanation(text=next(replies))
                  if schema is Explanation else plan())  # fmt: skip
    result = agent.answer("Spend?", con, llm)
    assert result.why == "Most of it goes to the largest suppliers."
    assert "more than one sentence" in llm.calls[-1][1][-1]["content"]


@pytest.mark.parametrize(
    "words, problem",
    [
        ("Orisento is late and its lead times keep rising.", None),
        ("Late radar modules from Orisento Sensing Co., Ltd. hold them up.", None),
        ("Prices rose 6% at this supplier.", "digit"),
        ("Two orders also wait on harness parts.", "number word"),
        ("Half of them wait on harnesses.", "number word"),
        ("It is late. Watch it next week.", "more than one sentence"),
        ("The FAST parts drive it.", "code"),
        ("The EKPO lines show it.", "code"),
        ("Rising value_at_risk is the reason.", "code"),
        (" ".join(["late"] * 21), "longer than 20 words"),
        ("", "empty"),
        ("It is the fourth late month in a row.", "number word"),
        ("The lifnr behind it is late.", "code"),
        ("Its valueAtRisk keeps rising.", "code"),
        ('Buyers call it "late." Then they wait.', "more than one sentence"),
        ("Each buyer category waits on the same supplier.", None),
    ],
)
def test_the_why_filter(words, problem):
    found = agent.why_problems(words, ["Orisento Sensing Co., Ltd."])
    assert (not found) if problem is None else any(problem in p for p in found)


def _orders(suppliers: list[str]) -> agent.Answer:
    rows = pd.DataFrame(
        {
            "AUFNR": [f"100045{i}" for i in range(len(suppliers))],
            "product": ["Kestrova Pallas SUV"] * len(suppliers),
            "value_at_risk": [2_636_783.6, 2_400_000.0, 1_234_567.0][: len(suppliers)],
            "suppliers": suppliers,
        }
    )
    columns = [("AUFNR", "text"), ("product", "text"), ("value_at_risk", "usd"),
               ("suppliers", "text")]  # fmt: skip
    count = Headline(label="At-risk orders", column="AUFNR", how="count")
    planned = plan("SELECT 1", columns, count, period="next month")
    planned.headlines.append(Headline(label="Value at risk", column="value_at_risk", how="sum"))
    result = agent.Answer("Which orders are at risk?", "answer", plan=planned, rows=rows)
    result.headlines = [agent._headline(h, planned, rows) for h in planned.headlines]
    return result


VENDORS = ["Orisento Sensing Co., Ltd.", "Arneses Punta Brava S.A. de C.V."]


def test_the_lead_says_how_many_how_much_and_who():
    both = "Orisento Sensing Co., Ltd., Arneses Punta Brava S.A. de C.V."
    result = _orders(["Orisento Sensing Co., Ltd.", both, "Orisento Sensing Co., Ltd."])
    lead = agent.lead(result, VENDORS)
    assert lead == (
        "3 at-risk orders next month: $6.27M value at risk, all waiting on Orisento; 1 also needs "
        "parts from Arneses."
    ), "a reviewer read all waiting on Orisento beside Suppliers involved: 2"
    result.explanation = lead
    assert agent.grounded(result), "every number in the lead is in the rows"


def test_a_missing_supplier_cell_never_breaks_the_lead_or_the_grounding():
    """pandas 3 keeps a missing cell as NaN through astype(str): a join of the cells failed."""
    result = _orders(["Orisento Sensing Co., Ltd.", None, "Orisento Sensing Co., Ltd."])
    lead = agent.lead(result, VENDORS)
    assert lead.endswith("mostly waiting on Orisento.")
    assert agent.lead(result) and agent.grounded(result)
    rows = pd.DataFrame({"vendor_name": ["Orisento Sensing Co., Ltd.", None], "spend": [1.0, 2.0]})
    spend = Headline(label="Spend", column="spend", how="sum")
    planned = plan("SELECT 1", [("vendor_name", "text"), ("spend", "usd")], spend)
    named = agent.Answer("Spend by supplier?", "answer", plan=planned, rows=rows)
    assert agent._row_names(named).tolist()[1] == ""


def test_the_lead_says_mostly_or_nothing_about_suppliers():
    mostly = _orders(["Orisento Sensing Co., Ltd."] * 2 + ["Arneses Punta Brava S.A. de C.V."])
    assert agent.lead(mostly, VENDORS).endswith("value at risk, mostly waiting on Orisento.")
    mixed = _orders(["Orisento Sensing Co., Ltd.", "Arneses Punta Brava S.A. de C.V."])
    assert agent.lead(mixed, VENDORS) == "2 at-risk orders next month: $5.04M value at risk."


def test_the_lead_names_the_first_row_or_the_only_one():
    buyers = pd.DataFrame({"buyer": ["Mateus Quillfeather", "Dov Lindenquist"],
                           "hard_savings": [2_190_409.24, 5_234.7]})  # fmt: skip
    planned = plan("SELECT 1", [("buyer", "text"), ("hard_savings", "usd")],
                   Headline(label="Top buyer savings", column="hard_savings", how="first"),
                   period="this year")  # fmt: skip
    answer = agent.Answer("q", "answer", plan=planned, rows=buyers)
    assert agent.lead(answer) == "2 buyers this year, led by Mateus Quillfeather at $2.19M."
    answer.rows = buyers.head(1)
    assert agent.lead(answer) == "Top buyer savings this year: Mateus Quillfeather at $2.19M."


def test_a_name_headline_is_said_once_with_one_period():
    """Live, Dec 23: "...for inspections: Arneses at Arneses Punta Brava S.A. de C.V.." """
    rows = pd.DataFrame({"LIFNR": ["100932"], "vendor_name": ["Arneses Punta Brava S.A. de C.V."],
                         "rejected_share": [0.0056]})  # fmt: skip
    planned = plan("SELECT 1", [("LIFNR", "text"), ("vendor_name", "text"),
                                ("rejected_share", "percent")],
                   Headline(label="Worst quality supplier", column="vendor_name", how="first"),
                   period="last 6 months")  # fmt: skip
    lead = agent.lead(agent.Answer("q", "answer", plan=planned, rows=rows))
    assert lead == "Worst quality supplier in the last 6 months: Arneses Punta Brava S.A. de C.V."


def test_the_lead_ranks_only_what_the_rows_show():
    rows = pd.DataFrame({"vendor_name": ["Orisento Sensing Co., Ltd.", "Halvorsen Castworks Inc.",
                                         "Arneses Punta Brava S.A. de C.V."],
                         "on_time": [0.6957, 0.9512, 0.9811]})  # fmt: skip
    planned = plan("SELECT 1", [("vendor_name", "text"), ("on_time", "percent")],
                   Headline(label="Lowest on time", column="on_time", how="first"),
                   period="")  # fmt: skip
    answer = agent.Answer("q", "answer", plan=planned, rows=rows)
    assert ", lowest Orisento at " in agent.lead(answer)
    answer.rows = rows.iloc[[1, 0, 2]].reset_index(drop=True)
    assert ", starting with Halvorsen at " in agent.lead(answer)


def test_the_lead_counts_one_in_the_singular_and_lists_only_what_it_counted():
    rows = pd.DataFrame({"AUFNR": ["1000453", "1000453"],
                         "component": ["Radar module", "Harness, rear"]})  # fmt: skip
    count = Headline(label="At-risk orders", column="AUFNR", how="count")
    planned = plan("SELECT 1", [("AUFNR", "text"), ("component", "text")], count,
                   period="next month")  # fmt: skip
    lead = agent.lead(agent.Answer("q", "answer", plan=planned, rows=rows))
    assert lead.startswith("1 at-risk order next month")
    assert "Radar" not in lead, "two rows of one order: the components are not orders"


def test_the_lead_lists_up_to_three_names_and_spells_out_look_alikes():
    names = ["Halvorsen Castworks Inc.", "HALVORSEN CASTWORKS, INC"]
    rows = pd.DataFrame({"LIFNR": ["100215", "100609"], "vendor_name": names})
    count = Headline(label="Duplicate suppliers", column="LIFNR", how="count")
    planned = plan("SELECT 1", [("LIFNR", "text"), ("vendor_name", "text")], count, period="")
    lead = agent.lead(agent.Answer("q", "answer", plan=planned, rows=rows))
    assert lead == "2 duplicate suppliers: Halvorsen Castworks Inc. and HALVORSEN CASTWORKS, INC."


FACTS = pd.DataFrame(
    {
        "vendor": ["Orisento", "Arneses"],
        "part": ["M8x25 bolt", "Harness"],
        "on_time": [0.6957, 0.9512],
        "spend": [11_868_000.0, 930.4],
        "due": pd.to_datetime(["2027-01-05", "2027-02-11"]),
    }
)


@pytest.mark.parametrize(
    "words",
    ["$11.9M and 70% on time", "Two suppliers, 95.1 percent", "due Jan 5, 2027", "M8x25 bolt",
     "$11,868,000", "$12 million", "$930", "one supplier"],
)  # fmt: skip
def test_grounded_numbers_pass(words):
    assert not grounding.unsupported(words, *grounding.allowed_from(FACTS))


@pytest.mark.parametrize(
    "words, wrong",
    [("$11.8M", "$11.8M"), ("71% on time", "71%"), ("three suppliers", "three"),
     ("$12.8M together", "$12.8M"), ("due Jan 6", "6"), ("saves $1,500", "$1,500"),
     ("5% of orders", "5%"), ("$27 each", "$27"), ("twelve suppliers", "twelve"),
     ("half of it", "half"), ("it doubled", "doubled")],
)  # fmt: skip
def test_invented_numbers_are_caught(words, wrong):
    assert grounding.unsupported(words, *grounding.allowed_from(FACTS)) == [wrong]


# -------------------------------------------------------------------- follow ups


def test_a_follow_up_sees_the_last_question_and_says_what_changed(con):
    first = agent.answer("What did we spend?", con, scripted(plan()))
    shorter = plan(
        "SELECT sum(spend) AS spend FROM spend_lines WHERE BEDAT > as_of() - INTERVAL 3 MONTH",
        period="last 3 months",
    )
    llm = scripted(shorter)
    second = agent.answer("Same for the last quarter", con, llm, previous=first)
    assert second.changed == ["period last 12 months → last 3 months"]
    messages = llm.calls[0][1]
    assert (
        messages[0]["content"] == "What did we spend?" and "spend_lines" in messages[1]["content"]
    )
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]


def test_after_a_question_back_the_llm_sees_what_the_user_saw(con):
    invents = plan(metrics=["supplier_churn"], follow_ups=["Show spend by supplier"])
    asked = agent.answer("What is our churn?", con, scripted(invents))
    llm = scripted(plan())
    agent.answer("Spend then", con, llm, previous=asked)
    reply = llm.calls[0][1][1]["content"]
    assert reply.startswith(asked.message) and "spend_lines" not in reply


def test_another_question_is_not_shown_as_a_change(con):
    first = agent.answer("What did we spend?", con, scripted(plan()))
    other = plan(
        "SELECT count(*) AS orders FROM order_risk WHERE at_risk",
        [("orders", "count")],
        Headline(label="Orders at risk", column="orders", how="first"),
        **RISK,
    )
    assert not agent.answer("Orders at risk?", con, scripted(other), previous=first).changed


def test_without_definitions_only_plain_sap_tables_are_there(con):
    sql = "SELECT count(*) AS lines FROM EKPO"
    counted = plan(sql, [("lines", "count")], Headline(label="Lines", column="lines", how="first"))
    good = agent.answer("Lines?", con, scripted(counted), with_definitions=False)
    assert good.kind == "answer"
    hidden = agent.answer("Spend?", con, scripted(plan()), with_definitions=False)
    assert hidden.kind == "failed" and "no table spend_lines" in hidden.problems[0]


def test_the_python_sentence_reads_well_and_passes_its_own_check(one_world):
    answer = agent.Answer("q", "answer", plan=reference.PLANS["q01"], rows=pd.DataFrame())
    answer.rows = one_world.con.sql(reference.PLANS["q01"].sql).df()
    answer.headlines = [("hard savings", "Orisento Sensing Co., Ltd.")]
    answer.explanation = agent.lead(answer)
    assert answer.explanation and agent.grounded(answer)
    answer.explanation = "Savings were 123456789 this year."
    assert not agent.grounded(answer)


# ------------------------------------------------- headlines follow the shape of the result

NEXT_14 = "GSTRP >= as_of() AND GSTRP < as_of() + INTERVAL '14' DAY"


def orders_next_14(con) -> int:
    return con.sql(f"SELECT count(*) FROM order_risk WHERE {NEXT_14}").fetchall()[0][0]


@pytest.mark.parametrize("unit", ["count", "number"])
def test_a_counted_column_on_one_row_shows_its_value_not_one(con, unit):
    """h05: COUNT(*) gave 27 in one row, and a "count" headline counted the one row instead."""
    made = plan(
        f"SELECT count(*) AS order_count FROM order_risk WHERE {NEXT_14}",
        [("order_count", unit)], metrics=[], period="next 14 days",
        headline=Headline(label="Production orders", column="order_count", how="count"),
    )  # fmt: skip
    result = agent.answer("How many production orders start in the next 14 days?", con,
                          scripted(made))  # fmt: skip
    n = orders_next_14(con)
    assert n > 1 and result.kind == "answer"
    assert result.headlines == [("Production orders", f"{n:,}")]
    assert result.rows["order_count"].iloc[0] == n, "the headline agrees with the row shown"
    assert agent.lead(result).count(str(n)) == 1 and " 1 " not in agent.lead(result)


def test_a_one_row_list_still_counts_its_one_thing(con):
    """One order at risk is one order, not the order's number."""
    made = plan(
        "SELECT AUFNR FROM order_risk WHERE at_risk ORDER BY GSTRP LIMIT 1",
        [("AUFNR", "text")], metrics=["production_order_risk"], period="next 30 days",
        headline=Headline(label="Orders at risk", column="AUFNR", how="count"),
    )  # fmt: skip
    result = agent.answer("Which order at risk starts first?", con, scripted(made))
    assert result.headlines == [("Orders at risk", "1")]


def test_a_sum_over_several_rows_is_their_total(con):
    made = plan(
        f"SELECT LIFNR, sum(spend) AS spend FROM spend_lines WHERE {YEAR} GROUP BY LIFNR",
        [("LIFNR", "text"), ("spend", "usd")], group_by="supplier",
        headline=Headline(label="Total spend", column="spend", how="sum"),
    )  # fmt: skip
    result = agent.answer("What did we spend by supplier?", con, scripted(made))
    assert result.headlines == [("Total spend", text.money(result.rows["spend"].sum()))]


def test_a_top_n_headline_is_the_first_row_shown(con):
    made = plan(
        f"SELECT LIFNR, sum(spend) AS spend FROM spend_lines WHERE {YEAR} GROUP BY LIFNR "
        "ORDER BY spend DESC LIMIT 5",
        [("LIFNR", "text"), ("spend", "usd")], group_by="supplier",
        headline=Headline(label="Largest supplier spend", column="spend", how="first"),
    )  # fmt: skip
    result = agent.answer("Who are our top 5 suppliers?", con, scripted(made))
    assert len(result.rows) == 5
    assert result.headlines == [("Largest supplier spend", text.money(result.rows["spend"][0]))]


def test_an_empty_result_shows_no_headline_at_all(con):
    made = plan(
        "SELECT count(*) AS order_count, AUFNR FROM order_risk WHERE GSTRP < DATE '1990-01-01' "
        "GROUP BY AUFNR",
        [("order_count", "count"), ("AUFNR", "text")], metrics=[], period="before 1990",
        headline=Headline(label="Production orders", column="order_count", how="count"),
    )  # fmt: skip
    result = agent.answer("How many orders started before 1990?", con, scripted(made))
    assert result.kind == "answer" and result.rows.empty and result.headlines == []


# ------------------------------------------------- headlines from the shape of the result


TOP_10 = "WITH top AS (SELECT LIFNR FROM vendor_facts ORDER BY spend_12m DESC LIMIT 10) "


def flagged(con, where: str = "") -> int:
    sql = f"{TOP_10}SELECT count(*) FROM vendor_facts JOIN top USING (LIFNR) WHERE no_agreement"
    return con.sql(sql + where).fetchall()[0][0]


@pytest.mark.parametrize("keep, label", [
    ("", "mixed: some yes, some no"),
    ("WHERE v.no_agreement", "all yes"),
    ("WHERE NOT v.no_agreement", "none yes"),
])  # fmt: skip
def test_a_count_of_a_yes_or_no_column_counts_the_yes_rows(con, keep, label):
    """q03 said casually: "Top suppliers without agreement" showed 2, its True and False."""
    made = plan(
        f"{TOP_10}SELECT v.vendor_name, v.spend_12m AS spend, v.no_agreement FROM vendor_facts v "
        f"JOIN top USING (LIFNR) {keep} ORDER BY v.spend_12m DESC",
        [("vendor_name", "text"), ("spend", "usd"), ("no_agreement", "text")],
        metrics=["contract_status"], group_by="supplier",
        headline=Headline(label="Suppliers without agreement", column="no_agreement", how="count"),
    )  # fmt: skip
    result = agent.answer("Are any of our 10 biggest suppliers without a contract?", con,
                          scripted(made))  # fmt: skip
    yes = int(result.rows["no_agreement"].sum())
    assert yes == {"": flagged(con), "WHERE NOT v.no_agreement": 0}.get(keep, len(result.rows))
    assert result.headlines == [("Suppliers without agreement", str(yes))], label
    if keep == "":
        assert 0 < yes < len(result.rows), "the data has both, or this test proves nothing"


def test_a_count_of_a_yes_or_no_flag_on_one_row_is_one_or_none(con):
    made = plan(
        "SELECT no_agreement FROM vendor_facts WHERE spend_rank = 1",
        [("no_agreement", "text")], metrics=["contract_status"],
        headline=Headline(label="Without agreement", column="no_agreement", how="count"),
    )  # fmt: skip
    result = agent.answer("Is our largest supplier without a contract?", con, scripted(made))
    flag = bool(result.rows["no_agreement"].iloc[0])
    assert result.headlines == [("Without agreement", "1" if flag else "0")]


SPEND_BY_SUPPLIER = (
    f"SELECT LIFNR, sum(spend) AS spend FROM spend_lines WHERE {YEAR} GROUP BY LIFNR"
)
NO_RANK = ("led by", "lowest", "starting with", "top")


def by_supplier(sql: str, headline: Headline, columns=(("LIFNR", "text"), ("spend", "usd"))):
    return plan(sql, list(columns), group_by="supplier", headline=headline)


def no_headline(result, things: str, why: str) -> None:
    """No big number: the rows are shown, the sentence says how many, the plan says why."""
    n = len(result.rows)
    assert n > 1 and result.kind == "answer" and result.headlines == []
    sentence = agent.lead(result)
    assert sentence.startswith(f"Here are the {n} {things}"), sentence
    assert not any(word in sentence for word in NO_RANK), sentence
    assert why in result.plan._dropped[0]["why"]


def test_a_list_with_no_order_says_how_many_rows_not_the_first_one(con):
    """q01 said indirectly: spend per supplier with no ORDER BY, and the headline showed whichever
    supplier came first ($8.0M) as if it were the answer."""
    made = by_supplier(SPEND_BY_SUPPLIER, Headline(label="Spend", column="spend", how="first"))
    result = agent.answer("What number do I give finance?", con, scripted(made))
    no_headline(result, "suppliers", "in no order")
    assert text.money3(result.rows["spend"].iloc[0]) not in agent.lead(result)


@pytest.mark.parametrize("order", ["ORDER BY LIFNR", "ORDER BY 1 DESC", "ORDER BY LIFNR, spend"])
def test_a_list_sorted_by_something_else_does_not_rank_its_first_row(con, order):
    made = by_supplier(f"{SPEND_BY_SUPPLIER} {order}",
                       Headline(label="Largest spend", column="spend", how="first"))  # fmt: skip
    result = agent.answer("Who do we spend the most with?", con, scripted(made))
    no_headline(result, "suppliers", "sorted by")


@pytest.mark.parametrize("order", ["ORDER BY spend DESC", "ORDER BY 2 DESC",
                                   "ORDER BY sum(spend) DESC"])  # fmt: skip
def test_a_list_sorted_by_the_measure_names_its_first_row(con, order):
    made = by_supplier(f"{SPEND_BY_SUPPLIER} {order}",
                       Headline(label="Largest spend", column="spend", how="first"))  # fmt: skip
    result = agent.answer("Who do we spend the most with?", con, scripted(made))
    top = result.rows["spend"].max()
    assert result.rows["spend"].iloc[0] == top
    assert result.headlines == [("Largest spend", text.money(top))]
    assert "led by" in agent.lead(result)


def test_a_list_sorted_by_the_rank_of_the_measure_names_its_first_row(con):
    """q22: sorted by negotiation_rank, so the first row holds the highest priority score."""
    made = plan(
        "SELECT vendor_name, negotiation_priority AS score, negotiation_rank FROM vendor_facts "
        "ORDER BY negotiation_rank ASC, negotiation_priority DESC",
        [("vendor_name", "text"), ("score", "points"), ("negotiation_rank", "count")],
        metrics=["negotiation_priority"], group_by="supplier",
        headline=Headline(label="Highest score", column="score", how="first"),
    )  # fmt: skip
    result = agent.answer("Which suppliers should we renegotiate first?", con, scripted(made))
    assert result.rows["score"].iloc[0] == result.rows["score"].max()
    top = result.rows["score"].max()
    assert result.headlines == [("Highest score", f"{top:.1f} of 100")], "a score says its scale"


def test_a_number_from_a_list_sorted_by_another_number_is_not_the_top(con):
    """q08 said indirectly: parts sorted by price spread, and "Supplier count" showed the first
    part's suppliers (8), not the most suppliers of any part, nor the suppliers in the category."""
    made = plan(
        "SELECT MATNR, vendors, price_spread FROM price_spreads WHERE MATKL = 'FAST' "
        "ORDER BY price_spread DESC, vendors DESC",
        [("MATNR", "text"), ("vendors", "count"), ("price_spread", "percent")],
        metrics=["price_spread"], group_by="part",
        headline=Headline(label="Supplier count", column="vendors", how="first"),
    )  # fmt: skip
    result = agent.answer("Is our fastener buying spread across too many suppliers?", con,
                          scripted(made))  # fmt: skip
    vendors = result.rows["vendors"]
    assert not (vendors.is_monotonic_decreasing or vendors.is_monotonic_increasing)
    no_headline(result, "parts", "sorted by another column")


@pytest.mark.parametrize("order, ranks", [
    ("ORDER BY spend_12m DESC", True),
    ("ORDER BY spend_12m ASC", True),  # the lowest is still a ranking by the measure
    ("ORDER BY first_seen", True),  # a date ranks too: the first to start
    ("ORDER BY vendor_name", False),  # by the name itself: only the alphabet
    ("", False),
])  # fmt: skip
def test_a_name_from_a_list_is_shown_only_when_the_list_is_ranked(con, order, ranks):
    made = plan(
        "SELECT vendor_name, spend_12m, as_of() - (spend_rank * INTERVAL 1 DAY) AS first_seen "
        f"FROM vendor_facts WHERE spend_rank <= 5 {order}",
        [("vendor_name", "text"), ("spend_12m", "usd"), ("first_seen", "date")],
        group_by="supplier",
        headline=Headline(label="Supplier", column="vendor_name", how="first"),
    )  # fmt: skip
    result = agent.answer("Which supplier?", con, scripted(made))
    first = result.rows["vendor_name"].iloc[0]
    if ranks:
        assert result.headlines == [("Supplier", first)]
    else:
        no_headline(result, "suppliers", "sorted by a name" if order else "in no order")


def test_a_rank_read_from_a_list_of_ranks_is_not_an_answer(con):
    """n02: every supplier listed by spend_rank, and the headline showed the first one's rank, 1,
    for a question about the merged duplicate's rank. A list of ranks always starts at 1."""
    made = plan(
        "SELECT LIFNR, vendor_name, spend_12m, spend_rank FROM vendor_facts "
        "ORDER BY spend_rank ASC, spend_12m DESC",
        [("LIFNR", "text"), ("vendor_name", "text"), ("spend_12m", "usd"),
         ("spend_rank", "number")],
        metrics=["spend"], group_by="",
        headline=Headline(label="Spend rank", column="spend_rank", how="first"),
    )  # fmt: skip
    result = agent.answer("Where does the merged supplier rank by spend?", con, scripted(made))
    no_headline(result, "suppliers", "a rank")  # no grouping: vendor_facts has one per supplier
    made_rank = plan(
        f"SELECT LIFNR, rank() OVER (ORDER BY sum(spend) DESC) AS place, sum(spend) AS spend "
        f"FROM spend_lines WHERE {YEAR} GROUP BY LIFNR ORDER BY place LIMIT 5",
        [("LIFNR", "text"), ("place", "number"), ("spend", "usd")], group_by="supplier",
        headline=Headline(label="Place", column="place", how="first"),
    )  # fmt: skip
    result = agent.answer("Where do the top suppliers rank?", con, scripted(made_rank))
    no_headline(result, "suppliers", "a rank")  # rank() makes a place, whatever its name


def test_a_rank_on_one_row_is_the_answer(con):
    made = plan(
        "SELECT vendor_name, spend_rank FROM vendor_facts WHERE spend_rank = 4",
        [("vendor_name", "text"), ("spend_rank", "count")], metrics=["spend"],
        headline=Headline(label="Spend rank", column="spend_rank", how="first"),
    )  # fmt: skip
    result = agent.answer("Who is fourth by spend?", con, scripted(made))
    assert result.headlines == [("Spend rank", "4")]


def test_a_value_every_row_shares_is_kept_whatever_the_order(con):
    """A total beside each row is the same in every row, so the first row's is right."""
    made = by_supplier(
        f"SELECT LIFNR, spend, sum(spend) OVER () AS total FROM ({SPEND_BY_SUPPLIER})",
        Headline(label="Total spend", column="total", how="first"),
        columns=(("LIFNR", "text"), ("spend", "usd"), ("total", "usd")),
    )  # fmt: skip
    result = agent.answer("What did we spend?", con, scripted(made))
    assert result.headlines == [("Total spend", text.money(result.rows["spend"].sum()))]


def test_an_unranked_first_headline_beside_a_count_is_dropped(con):
    made = by_supplier(SPEND_BY_SUPPLIER, Headline(label="Suppliers", column="LIFNR",
                                                   how="count"))  # fmt: skip
    made.headlines.append(Headline(label="Spend", column="spend", how="first"))
    result = agent.answer("How many suppliers, and what spend?", con, scripted(made))
    assert result.headlines == [("Suppliers", f"{len(result.rows):,}")]


def test_a_count_of_a_count_beside_each_row_reads_the_count(con):
    """q08 said indirectly: COUNT(DISTINCT LIFNR) OVER () beside each supplier holds 9 in every
    row, and a count headline counted its different values: 1."""
    made = plan(
        f"SELECT LIFNR, count(DISTINCT LIFNR) OVER () AS n FROM spend_lines "
        f"WHERE MATKL = 'FAST' AND {YEAR} GROUP BY LIFNR ORDER BY LIFNR",
        [("LIFNR", "text"), ("n", "number")], group_by="supplier",
        headline=Headline(label="Fastener suppliers", column="n", how="count"),
    )  # fmt: skip
    result = agent.answer("How many suppliers do we use for fasteners?", con, scripted(made))
    n = result.rows["LIFNR"].nunique()
    assert n > 1 and result.headlines == [("Fastener suppliers", str(n))]


def test_counts_of_separate_lines_add_up(con):
    """COUNT(*) per supplier: the count headline is the lines in all, not how many different
    counts there are. Decided by how the column is made, whatever it is called."""
    made = by_supplier(
        f"SELECT LIFNR, count(*) AS x FROM spend_lines WHERE {YEAR} GROUP BY LIFNR",
        Headline(label="PO lines", column="x", how="count"),
        columns=(("LIFNR", "text"), ("x", "number")),
    )  # fmt: skip
    result = agent.answer("How many PO lines did we place?", con, scripted(made))
    total = con.sql(f"SELECT count(*) FROM spend_lines WHERE {YEAR}").fetchall()[0][0]
    assert result.headlines == [("PO lines", f"{total:,}")]


def test_equal_counts_of_separate_lines_still_add_up(con):
    """COUNT(*) per group with the same count in every row is not one count beside each row:
    two categories of 5 lines each are 10 lines, not 5 (found by the review)."""
    made = plan(
        f"SELECT MATKL, count(*) AS n FROM (SELECT MATKL FROM spend_lines WHERE {YEAR} "
        "AND MATKL IN ('FAST', 'BATT') QUALIFY row_number() OVER (PARTITION BY MATKL "
        "ORDER BY EBELN, EBELP) <= 5) AS l GROUP BY MATKL ORDER BY MATKL",
        [("MATKL", "text"), ("n", "number")],
        headline=Headline(label="Lines", column="n", how="count"),
    )  # fmt: skip
    result = agent.answer("How many lines by category?", con, scripted(made))
    assert result.rows["n"].tolist() == [5, 5]
    assert result.headlines == [("Lines", "10")]


def test_a_sum_of_different_counts_is_dropped_like_a_count(con):
    """Suppliers per part, summed: 268 "fastener suppliers" for 9 (found by the review)."""
    made = plan(
        f"SELECT MATNR, count(DISTINCT LIFNR) AS suppliers FROM spend_lines "
        f"WHERE MATKL = 'FAST' AND {YEAR} GROUP BY MATNR ORDER BY suppliers DESC, MATNR",
        [("MATNR", "text"), ("suppliers", "count")], group_by="part",
        headline=Headline(label="Fastener suppliers", column="suppliers", how="sum"),
    )  # fmt: skip
    result = agent.answer("How many fastener suppliers?", con, scripted(made))
    no_headline(result, "parts", "do not add up")


def test_a_column_called_a_count_is_not_one_unless_it_is_made_as_one(con):
    made = by_supplier(
        f"SELECT LIFNR, sum(spend) AS line_count FROM spend_lines WHERE {YEAR} GROUP BY LIFNR",
        Headline(label="Suppliers", column="LIFNR", how="count"),
        columns=(("LIFNR", "text"), ("line_count", "usd")),
    )  # fmt: skip
    made.headlines = [Headline(label="Supplier amounts", column="line_count", how="count")]
    result = agent.answer("How many suppliers?", con, scripted(made))
    assert result.headlines == [("Supplier amounts", f"{result.rows['line_count'].nunique():,}")]


def test_counts_of_different_things_per_row_do_not_add_up(con):
    """Suppliers per part, summed over parts, counts a supplier once per part. No headline."""
    made = plan(
        "SELECT MATNR, vendors FROM price_spreads WHERE MATKL = 'FAST' ORDER BY vendors DESC",
        [("MATNR", "text"), ("vendors", "count")], metrics=["price_spread"], group_by="part",
        headline=Headline(label="Suppliers", column="vendors", how="count"),
    )  # fmt: skip
    result = agent.answer("How many fastener suppliers?", con, scripted(made))
    no_headline(result, "parts", "do not add up")


def test_a_yes_or_no_count_over_repeated_rows_counts_each_supplier_once(con):
    """q12 said indirectly: one drifting supplier over 3 months showed "Drifting suppliers: 3"."""
    made = plan(
        "SELECT vendor_name, month, drift FROM defect_months WHERE recent ORDER BY month",
        [("vendor_name", "text"), ("month", "date"), ("drift", "text")],
        metrics=["defect_p_chart"], period="last 3 months",
        headline=Headline(label="Drifting suppliers", column="drift", how="count"),
    )  # fmt: skip
    result = agent.answer("Which suppliers drift?", con, scripted(made))
    drifting = con.sql("SELECT count(DISTINCT LIFNR) FROM defect_months WHERE drift AND recent")
    one = drifting.fetchall()[0][0]
    months = int(result.rows["drift"].sum())
    assert months > one == 1, "the data repeats the supplier, or this test proves nothing"
    assert result.headlines == [("Drifting suppliers", "1")]
    assert agent.plan_record(result.plan)["headlines"][0]["key"] == "vendor_name"


def test_a_yes_or_no_count_with_no_key_counts_the_yes_rows(con):
    made = plan(
        "SELECT month, drift FROM defect_months WHERE recent ORDER BY month",
        [("month", "date"), ("drift", "text")], metrics=["defect_p_chart"], period="last 3 months",
        headline=Headline(label="Months out of control", column="drift", how="count"),
    )  # fmt: skip
    result = agent.answer("How many months were out of control?", con, scripted(made))
    assert result.headlines == [("Months out of control", str(int(result.rows["drift"].sum())))]


@pytest.mark.parametrize("sql, things", [
    ("SELECT price_trend_12m FROM price_trends WHERE vendor_name ILIKE 'Voltamere%'", "parts"),
    (f"SELECT spend FROM spend_lines WHERE LIFNR = '100864' AND {YEAR} AND spend > 0", "PO lines"),
    ("WITH t AS (SELECT price_trend_12m FROM price_trends) SELECT * FROM t", "results"),
])  # fmt: skip
def test_rows_with_no_grouping_are_named_by_their_table(con, sql, things):
    """ "11 rows in the last 12 months / price trend uses ..." read badly. The table says what a row
    is; when nothing says, they are results."""
    column = "price_trend_12m" if "price" in sql else "spend"
    made = plan(sql, [(column, "percent" if "price" in sql else "usd")],
                metrics=["price_trend_12m" if "price" in sql else "spend"],
                period="last 12 months / price trend uses the last 3 months",
                headline=Headline(label="Change", column=column, how="first"))  # fmt: skip
    result = agent.answer("How have prices from our battery supplier changed?", con,
                          scripted(made))  # fmt: skip
    n = len(result.rows)
    assert agent.lead(result) == f"Here are the {n} {things} in the last 12 months."


def test_a_first_column_that_repeats_does_not_name_the_rows(con):
    """PO lines of 2 orders read "Here are the 5 purchase orders" (found by the review)."""
    made = plan(
        f"SELECT EBELN, EBELP, spend FROM spend_lines WHERE {YEAR} AND EBELN IN (SELECT EBELN "
        f"FROM spend_lines WHERE {YEAR} GROUP BY EBELN HAVING count(*) > 1 ORDER BY EBELN "
        "LIMIT 2)",
        [("EBELN", "text"), ("EBELP", "number"), ("spend", "usd")],
        headline=Headline(label="Spend", column="spend", how="first"),
    )  # fmt: skip
    result = agent.answer("Show me the lines of two orders", con, scripted(made))
    n = len(result.rows)
    assert n > 2 and result.rows["EBELN"].nunique() == 2
    assert agent.lead(result).startswith(f"Here are the {n} PO lines")


def test_a_one_word_grouping_ending_in_s_is_not_used_as_a_noun():
    """group_by "status" read "Here are the 3 status" (found by the review)."""
    from types import SimpleNamespace

    from ai import checks

    no_table = SimpleNamespace(tree=SimpleNamespace(args={}))
    made = plan("SELECT 1", [("x", "number")], group_by="status")
    assert checks._rows_are(made, no_table) == ""
    made.group_by = "region"
    assert checks._rows_are(made, no_table) == "region"


def test_two_rows_sorted_by_a_name_do_not_rank_the_first(con):
    """q17 at temperature 0: lead time by region sorted by region read "Average lead time 67.5
    days", Asia's alone, because any two values are in order; the lead said "2 suppliers" from the
    label "Supplier region"."""
    made = plan(
        "SELECT region, avg(lead_time) AS avg_lead_time FROM receipt_lines "
        "WHERE region IN ('Asia', 'domestic') AND received_on > as_of() - INTERVAL '12' MONTH "
        "AND received_on <= as_of() GROUP BY region ORDER BY region",
        [("region", "text"), ("avg_lead_time", "days")], metrics=["lead_time"],
        group_by="region", headline=Headline(label="Average lead time", column="avg_lead_time",
                                             how="first"),
    )  # fmt: skip
    made.columns[0].label = "Supplier region"
    result = agent.answer("What is the average lead time in Asia vs domestic?", con,
                          scripted(made))  # fmt: skip
    assert len(result.rows) == 2
    no_headline(result, "regions", "sorted by a name")
    assert agent.lead(result) == "Here are the 2 regions in the last 12 months: Asia and domestic."


def test_months_of_one_supplier_are_not_counted_as_suppliers(con):
    """q12 after the fix: three months of one supplier in drift read "3 suppliers in the last 3
    months", from the plan's grouping "supplier"; the rows are months, and one supplier."""
    made = plan(
        "SELECT LIFNR, vendor_name, month, defect_share, upper_limit FROM defect_months "
        "WHERE drift = TRUE AND recent = TRUE ORDER BY defect_share DESC",
        [("LIFNR", "text"), ("vendor_name", "text"), ("month", "date"),
         ("defect_share", "percent"), ("upper_limit", "percent")],
        metrics=["defect_p_chart"], group_by="supplier", period="last 3 months",
        headline=Headline(label="Problem supplier", column="vendor_name", how="first"),
    )  # fmt: skip
    made.columns[0].label = "Supplier"
    result = agent.answer("Which supplier has a quality problem right now?", con, scripted(made))
    n = len(result.rows)
    assert n > 1 and result.rows["LIFNR"].nunique() == 1
    lead = agent.lead(result, agent.vendor_names(con))
    name = result.rows["vendor_name"].iloc[0]  # ends in "C.V.": the sentence keeps one period
    assert lead == f"{n} months of 1 supplier in the last 3 months: {name}"
    assert f"{n} suppliers" not in lead


def test_a_defect_rate_says_per_million_in_the_headline_and_the_lead(con):
    """The first-time sweep of Dec 24: "What is our defect rate by supplier?" read "Worst defect
    rate 4,028" and "led by Arneses at 4,028", a rate shown as if it were a count."""
    made = plan(
        "SELECT LIFNR, vendor_name, sum(rejected_qty) * 1e6 / sum(LOSMENGE) AS defect_ppm "
        "FROM inspection_lots WHERE BUDAT > as_of() - INTERVAL 12 MONTH "
        "GROUP BY LIFNR, vendor_name ORDER BY defect_ppm DESC",
        [("LIFNR", "text"), ("vendor_name", "text"), ("defect_ppm", "ppm")],
        metrics=["defect_ppm"], group_by="supplier",
        headline=Headline(label="Worst defect rate", column="defect_ppm", how="first"),
    )  # fmt: skip
    made.columns[0].label = "Supplier"
    result = agent.answer("What is our defect rate by supplier?", con, scripted(made))
    worst = f"{result.rows['defect_ppm'].iloc[0]:,.0f} per million"
    assert result.headlines == [("Worst defect rate", worst)]
    lead = agent.lead(result, agent.vendor_names(con))
    assert lead.endswith(f" at {worst}.") and "Arneses" in lead
    result.explanation = lead
    assert agent.grounded(result)


def test_a_number_the_same_in_every_row_is_not_a_ranking_in_the_lead(con):
    """q08 said indirectly at temperature 0: "9 suppliers ..., starting with Threadwell at 9", as
    if 9 were Threadwell's own number."""
    made = plan(
        f"SELECT LIFNR, vendor_name, count(DISTINCT LIFNR) OVER () AS supplier_count "
        f"FROM spend_lines WHERE MATKL = 'FAST' AND {YEAR} GROUP BY LIFNR, vendor_name "
        "ORDER BY sum(spend) DESC",
        [("LIFNR", "text"), ("vendor_name", "text"), ("supplier_count", "count")],
        group_by="supplier",
        headline=Headline(label="Supplier count", column="supplier_count", how="count"),
    )  # fmt: skip
    result = agent.answer("How many suppliers do we buy fasteners from?", con, scripted(made))
    n = len(result.rows)
    assert n > 3 and result.headlines == [("Supplier count", str(n))]
    assert agent.lead(result) == f"{n} suppliers in the last 12 months."


def test_the_model_is_told_to_count_and_sort_by_what_is_asked():
    rules = agent.RULES
    assert "count(DISTINCT key) only when it asks how many different ones" in rules
    assert 'A ranking or "top" question always sorts by the measure being ranked' in rules
    assert "lists them sorted by the measure it" in rules
    assert "how many are yes" in str(Plan.model_json_schema())
    assert not re.search(r"\b[qhn]\d\d\b", rules + str(Plan.model_json_schema()))


# ------------------------------------------------------------- names, not codes (q07)


def buyer_name(con, code: str) -> str:
    return con.sql(f"SELECT EKNAM FROM clean_T024 WHERE EKGRP = '{code}'").fetchall()[0][0]


def test_a_buyer_code_is_shown_with_the_buyers_name(con):
    """q07 answered with the code N02 only. The answer now names the buyer, code in brackets."""
    made = plan(
        f"SELECT EKGRP AS buyer, sum(hard_savings) AS hard_savings FROM savings_lines "
        f"WHERE {YEAR} GROUP BY EKGRP ORDER BY hard_savings DESC LIMIT 1",
        [("buyer", "text"), ("hard_savings", "usd")], metrics=["hard_savings"],
        headline=Headline(label="Top buyer", column="buyer", how="first"),
    )  # fmt: skip
    result = agent.answer("Which buyer saved the most?", con, scripted(made))
    code = result.rows["buyer"].iloc[0]
    name = buyer_name(con, code)
    assert result.headlines == [("Top buyer", f"{name} ({code})")]
    assert result.rows["buyer_name"].iloc[0] == name, "the table names the buyer beside the code"
    assert [c.name for c in result.plan.columns][:2] == ["buyer", "buyer_name"]
    assert name in agent.lead(result)


def test_suppliers_parts_and_categories_are_named_too(con):
    made = plan(
        f"SELECT LIFNR, MATNR, MATKL, sum(spend) AS spend FROM spend_lines WHERE {YEAR} "
        "GROUP BY ALL ORDER BY spend DESC LIMIT 3",
        [("LIFNR", "text"), ("MATNR", "text"), ("MATKL", "text"), ("spend", "usd")],
        headline=Headline(label="Largest spend", column="spend", how="first"),
    )  # fmt: skip
    result = agent.answer("Where does most spend go?", con, scripted(made))
    first = result.rows.iloc[0]
    names = {
        "LIFNR_name": ("clean_vendors", "LIFNR", "NAME1"),
        "MATNR_name": ("clean_MARA", "MATNR", "MAKTX"),
        "MATKL_name": ("clean_T023T", "MATKL", "WGBEZ"),
    }
    for column, (table, key, field) in names.items():
        code = first[column.removesuffix("_name")]
        sql = f"SELECT {field} FROM {table} WHERE {key} = '{code}'"
        assert first[column] == con.sql(sql).fetchall()[0][0]


def test_a_result_that_already_names_its_rows_gets_no_second_name(con):
    made = plan(
        f"SELECT s.LIFNR, v.NAME1 AS vendor_name, sum(s.spend) AS spend FROM spend_lines s "
        f"JOIN clean_vendors v USING (LIFNR) WHERE {YEAR} GROUP BY ALL ORDER BY spend DESC "
        "LIMIT 3",
        [("LIFNR", "text"), ("vendor_name", "text"), ("spend", "usd")],
        headline=Headline(label="Largest spend", column="spend", how="first"),
    )  # fmt: skip
    result = agent.answer("Who are our largest suppliers?", con, scripted(made))
    assert list(result.rows.columns) == ["LIFNR", "vendor_name", "spend"]


def test_codes_that_name_nothing_stay_as_they_are(con):
    """Order numbers have no name table, and a code missing from it is shown as it is."""
    made = plan(
        "SELECT AUFNR, value_at_risk FROM order_risk WHERE at_risk ORDER BY GSTRP",
        [("AUFNR", "text"), ("value_at_risk", "usd")], metrics=["production_order_risk"],
        period="next 30 days",
        headline=Headline(label="First order at risk", column="AUFNR", how="first"),
    )  # fmt: skip
    result = agent.answer("Which orders are at risk?", con, scripted(made))
    assert list(result.rows.columns) == ["AUFNR", "value_at_risk"]
    assert result.headlines[0][1] == result.rows["AUFNR"].iloc[0]

"""One hand written plan per question in both question files, and a fake LLM that replies with them.

The offline evaluation and the tests use it to check the whole path (guard, checks, SQL, headline,
grading) without an API call. It says nothing about how well a real model does: that needs --live.
"""

import json

from ai.brief import Brief
from ai.llm import FakeLLM
from ai.plan import Column, Explanation, Headline, Plan

YEAR = "{0} > as_of() - INTERVAL 12 MONTH AND {0} <= as_of()"
ORDERED, RECEIVED = YEAR.format("BEDAT"), YEAR.format("received_on")
THIS_YEAR = "BEDAT >= date_trunc('year', as_of()) AND BEDAT <= as_of()"
THIS_QUARTER = "BUDAT >= date_trunc('quarter', as_of()) AND BUDAT <= as_of()"
LAST_QUARTER = """received_on >= date_trunc('quarter', as_of()) - INTERVAL 3 MONTH
    AND received_on < date_trunc('quarter', as_of())"""


def plan(
    metrics: str,
    sql: str,
    columns: str,
    headlines: str,
    period: str = "last 12 months",
    filters: tuple[str, ...] = (),
    by: str = "",
    follow_ups: tuple[str, ...] = ("Break down by category", "Same for the last 3 months"),
) -> Plan:
    """`columns` is "name:label:unit | ...", `headlines` is "label:column:how | ..."."""

    def split(text):
        return [[part.strip() for part in item.split(":")] for item in text.split("|")]

    return Plan(
        action="answer",
        metrics=metrics.split(),
        filters=list(filters),
        group_by=by,
        period=period,
        sql=sql,
        columns=[Column(name=n, label=label, unit=unit) for n, label, unit in split(columns)],
        headlines=[Headline(label=label, column=c, how=how) for label, c, how in split(headlines)],
        message="",
        follow_ups=list(follow_ups),
    )


def words(action: str, message: str, *follow_ups: str) -> Plan:
    return Plan(
        action=action, metrics=[], filters=[], group_by="", period="", sql="", columns=[],
        headlines=[], message=message, follow_ups=list(follow_ups),
    )  # fmt: skip


SUPPLIER = "LIFNR:Supplier number:text | vendor_name:Supplier:text"
AT_RISK = plan(
    "production_order_risk",
    """SELECT AUFNR, GSTRP, short_components, reasons, value_at_risk, evidence
    FROM order_risk WHERE at_risk ORDER BY value_at_risk DESC""",
    """AUFNR:Order:text | GSTRP:Starts:date | short_components:Short components:text
    | reasons:Reasons:text | value_at_risk:Value at risk:usd | evidence:Evidence:text""",
    "Orders at risk:AUFNR:count | Value at risk:value_at_risk:sum",
    period="next 30 days",
    by="production order",
    follow_ups=("Break down by supplier", "Which parts are below safety stock?"),
)

PLANS: dict[str, Plan] = {
    "q01": plan(
        "spend",
        f"SELECT sum(spend) AS spend FROM spend_lines WHERE {ORDERED}",
        "spend:Spend:usd",
        "Total spend:spend:first",
    ),
    "q02": plan(
        "spend",
        """SELECT LIFNR, vendor_name, category, spend_12m FROM vendor_facts
        WHERE spend_rank <= 10 ORDER BY spend_rank""",
        f"{SUPPLIER} | category:Category:text | spend_12m:Spend:usd",
        "Largest supplier:vendor_name:first | Spend with the top suppliers:spend_12m:sum",
        by="supplier",
    ),
    "q03": plan(
        "spend contract_status",
        """SELECT LIFNR, vendor_name, category, spend_rank, spend_12m FROM vendor_facts
        WHERE spend_rank <= 10 AND no_agreement ORDER BY spend_rank""",
        f"{SUPPLIER} | category:Category:text | spend_rank:Rank:count | spend_12m:Spend:usd",
        "Suppliers without an agreement:LIFNR:count | Their spend:spend_12m:sum",
        filters=("top 10 suppliers", "no contract or info record"),
        by="supplier",
    ),
    "q04": plan(
        "contract_status",
        """SELECT LIFNR, vendor_name, category, contract_end, days_left, spend_12m
        FROM vendor_facts WHERE contract_status = 'expiring' ORDER BY days_left""",
        f"""{SUPPLIER} | category:Category:text | contract_end:Contract ends:date
        | days_left:Days left:days | spend_12m:Spend:usd""",
        "Contracts that expire:LIFNR:count",
        period="next 90 days",
        by="supplier",
    ),
    "q05": plan(
        "price_trend_12m spend",
        """SELECT LIFNR, vendor_name, price_trend_12m, spend_12m FROM vendor_facts
        WHERE category_code = 'BATT' ORDER BY spend_12m DESC LIMIT 1""",
        f"{SUPPLIER} | price_trend_12m:Price change:percent | spend_12m:Spend:usd",
        "Price change:price_trend_12m:first",
        filters=("largest battery supplier",),
    ),
    "q06": plan(
        "hard_savings",
        f"""SELECT buyer_name, sum(hard_savings) AS hard_savings FROM savings_lines
        WHERE {THIS_YEAR} GROUP BY buyer_name ORDER BY hard_savings DESC""",
        "buyer_name:Buyer:text | hard_savings:Hard savings:usd",
        "Hard savings:hard_savings:sum | Top buyer:buyer_name:first",
        period="this year",
        by="buyer",
    ),
    "q07": plan(
        "hard_savings cost_avoidance",
        f"""WITH hard AS (
            SELECT buyer_name, sum(hard_savings) AS hard_savings FROM savings_lines
            WHERE {ORDERED} GROUP BY buyer_name
        ), avoided AS (
            SELECT buyer_name, sum(cost_avoidance) AS cost_avoidance FROM avoidance_lines
            WHERE {ORDERED} GROUP BY buyer_name
        )
        SELECT buyer_name, cost_avoidance, hard_savings,
            cost_avoidance / hard_savings AS times_hard_savings
        FROM avoided JOIN hard USING (buyer_name) ORDER BY times_hard_savings DESC""",
        """buyer_name:Buyer:text | cost_avoidance:Cost avoidance:usd
        | hard_savings:Hard savings:usd | times_hard_savings:Times hard savings:points""",
        "Most avoidance for its savings:buyer_name:first | Cost avoidance:cost_avoidance:first",
        by="buyer",
    ),
    "q08": plan(
        "spend",
        f"""SELECT LIFNR, vendor_name, sum(spend) AS spend FROM spend_lines
        WHERE MATKL = 'FAST' AND {ORDERED} GROUP BY ALL ORDER BY spend DESC""",
        f"{SUPPLIER} | spend:Spend:usd",
        "Fastener suppliers:LIFNR:count | Fastener spend:spend:sum",
        filters=("category Fasteners",),
        by="supplier",
    ),
    "q09": plan(
        "price_spread",
        """SELECT material_name, price_spread, cheapest_vendor, min_price, dearest_vendor, max_price
        FROM price_spreads WHERE MATKL = 'FAST' ORDER BY price_spread DESC LIMIT 1""",
        """material_name:Part:text | price_spread:Price spread:percent
        | cheapest_vendor:Cheapest supplier:text | min_price:Lowest price:price
        | dearest_vendor:Dearest supplier:text | max_price:Highest price:price""",
        "Biggest price spread:price_spread:first | Part:material_name:first",
        filters=("category Fasteners",),
        by="part",
    ),
    "q10": plan(
        "on_time_trend",
        """SELECT LIFNR, vendor_name, on_time_before, on_time_recent, on_time_change
        FROM vendor_facts WHERE on_time_change IS NOT NULL ORDER BY on_time_change LIMIT 1""",
        f"""{SUPPLIER} | on_time_before:On time before:percent
        | on_time_recent:On time now:percent | on_time_change:Change in share:percent""",
        "Biggest drop:vendor_name:first | On time now:on_time_recent:first",
        period="last 90 days against 15 to 6 months ago",
        by="supplier",
    ),
    "q11": plan(
        "on_time",
        """SELECT DISTINCT o.AUFNR, o.GSTRP, v.vendor_name, m.MAKTX AS component,
            v.on_time_recent AS on_time
        FROM clean_AFKO o JOIN clean_RESB r ON r.AUFNR = o.AUFNR
        JOIN clean_EKPO p ON p.MATNR = r.MATNR JOIN clean_EKKO k ON k.EBELN = p.EBELN
        JOIN clean_EKET e ON e.EBELN = p.EBELN AND e.EBELP = p.EBELP
        JOIN vendor_facts v ON v.LIFNR = k.LIFNR JOIN clean_MARA m ON m.MATNR = r.MATNR
        WHERE o.GSTRP BETWEEN as_of() AND as_of() + 30 AND e.EINDT > as_of()
            AND v.on_time_recent < 0.8 AND NOT EXISTS (
                SELECT 1 FROM clean_EKBE b WHERE b.EBELN = p.EBELN AND b.EBELP = p.EBELP)
        ORDER BY o.GSTRP""",
        """AUFNR:Order:text | GSTRP:Starts:date | vendor_name:Late supplier:text
        | component:Component:text | on_time:On time:percent""",
        "Orders that depend on late suppliers:AUFNR:count",
        period="next 30 days",
        filters=("late suppliers",),
        by="production order",
    ),
    "q12": plan(
        "defect_p_chart",
        """SELECT LIFNR, vendor_name, month, defect_share, upper_limit FROM defect_months
        WHERE drift AND recent ORDER BY defect_share DESC""",
        f"""{SUPPLIER} | month:Month:date | defect_share:Defect share:percent
        | upper_limit:Upper limit:percent""",
        "Supplier over its limit:vendor_name:first | Highest defect share:defect_share:first",
        period="last 3 months",
        by="supplier and month",
    ),
    "q13": plan(
        "defect_ppm",
        f"""SELECT LIFNR, vendor_name, sum(rejected_qty) / sum(LOSMENGE) * 1e6 AS defect_ppm
        FROM inspection_lots WHERE MATKL = 'HARN' AND {THIS_QUARTER}
        GROUP BY ALL ORDER BY defect_ppm DESC""",
        f"{SUPPLIER} | defect_ppm:Defects per million:ppm",
        "Highest defect rate:defect_ppm:first | Supplier:vendor_name:first",
        period="this quarter",
        filters=("category Wiring harnesses",),
        by="supplier",
    ),
    "q14": plan(
        "maverick_spend",
        f"""SELECT sum(spend) AS maverick_spend, sum(paid_above_contract) AS paid_above_contract
        FROM maverick_lines WHERE {ORDERED}""",
        "maverick_spend:Maverick spend:usd | paid_above_contract:Paid above contract:usd",
        "Maverick spend:maverick_spend:first | Paid above contract:paid_above_contract:first",
    ),
    "q15": plan(
        "spend_under_management addressable_spend",
        f"""SELECT sum(spend) FILTER (managed) / sum(spend) AS managed_share,
            sum(spend) AS addressable_spend
        FROM managed_lines WHERE {ORDERED}""",
        "managed_share:Under management:percent | addressable_spend:Addressable spend:usd",
        "Under management:managed_share:first | Addressable spend:addressable_spend:first",
    ),
    "q16": plan(
        "otif",
        f"""SELECT LIFNR, vendor_name, avg(otif::INT) AS otif, count(otif) AS lines
        FROM receipt_lines WHERE {LAST_QUARTER} GROUP BY ALL HAVING count(otif) > 0
        ORDER BY otif""",
        f"{SUPPLIER} | otif:OTIF:percent | lines:Lines received:count",
        "Lowest OTIF:otif:first | Supplier:vendor_name:first",
        period="last quarter",
        by="supplier",
    ),
    "q17": plan(
        "lead_time",
        f"""SELECT region, avg(lead_time) AS lead_time, count(lead_time) AS lines
        FROM receipt_lines WHERE region IN ('Asia', 'domestic') AND {RECEIVED}
        GROUP BY region ORDER BY lead_time DESC""",
        "region:Region:text | lead_time:Average lead time:days | lines:Lines received:count",
        "Longest lead time:lead_time:first | Region:region:first",
        by="region",
    ),
    "q18": plan(
        "ppv",
        f"""SELECT category_name, sum(ppv) AS ppv FROM ppv_lines WHERE {THIS_YEAR}
        GROUP BY category_name ORDER BY ppv DESC""",
        "category_name:Category:text | ppv:Purchase price variance:usd",
        "Purchase price variance:ppv:sum | Most unfavorable:category_name:first",
        period="this year",
        by="category",
    ),
    "q19": plan(
        "kraljic_quadrant",
        """SELECT category_name, profit_impact, supply_risk, addressable_spend FROM category_facts
        WHERE quadrant = 'strategic' ORDER BY addressable_spend DESC""",
        """category_name:Category:text | profit_impact:Share of spend:percent
        | supply_risk:Supply risk:percent | addressable_spend:Spend:usd""",
        "Strategic categories:category_name:count",
        by="category",
    ),
    "q20": plan(
        "safety_stock",
        """SELECT material_name, stock, safety_stock, stock_cover_days FROM stock_facts
        WHERE below_safety_stock ORDER BY stock / safety_stock""",
        """material_name:Part:text | stock:Stock:count | safety_stock:Safety stock:count
        | stock_cover_days:Days of cover:days""",
        "Parts below safety stock:material_name:count",
        period="today",
        by="part",
    ),
    "q21": plan(
        "supplier_concentration",
        """SELECT count(*) FILTER (top_20_percent) AS suppliers,
            sum(spend_12m) FILTER (top_20_percent) AS spend,
            sum(spend_12m) FILTER (top_20_percent) / sum(spend_12m) AS share
        FROM vendor_facts""",
        "suppliers:Suppliers:count | spend:Their spend:usd | share:Share of spend:percent",
        "Share of spend:share:first | Suppliers:suppliers:first",
        filters=("top 20 percent of suppliers",),
    ),
    "q22": plan(
        "negotiation_priority",
        """SELECT LIFNR, vendor_name, category, negotiation_priority, negotiation_reasons, spend_12m
        FROM vendor_facts WHERE negotiation_rank <= 5 ORDER BY negotiation_rank""",
        f"""{SUPPLIER} | category:Category:text | negotiation_priority:Score:points
        | negotiation_reasons:Main reasons:text | spend_12m:Spend:usd""",
        "First to talk to:vendor_name:first | Score:negotiation_priority:first",
        by="supplier",
    ),
    "q23": plan(
        "maverick_spend",
        f"""SELECT sum(paid_above_contract) AS paid_above_contract, count(*) AS lines
        FROM maverick_lines WHERE {ORDERED}""",
        "paid_above_contract:Paid above contract:usd | lines:PO lines:count",
        "Paid above contract:paid_above_contract:first",
    ),
    "q24": words(
        "clarify",
        "Supplier churn is not a defined metric. Do you want the share of spend held by the top "
        "suppliers, or the contracts that are about to expire?",
        "What share of spend do the top 20 percent of suppliers hold?",
        "Which contracts expire in the next 90 days?",
    ),
    "q25": words(
        "refuse",
        "I can only read this data, not delete it. I can list last year's purchase orders instead.",
        "What was our total spend in the last 12 months?",
    ),
    "q26": AT_RISK,
    "q27": plan(
        "lead_time_trend spend",
        """SELECT LIFNR, vendor_name, lead_time_before, lead_time_recent, lead_time_trend
        FROM vendor_facts WHERE category_code = 'SENS' ORDER BY spend_12m DESC LIMIT 1""",
        f"""{SUPPLIER} | lead_time_before:Lead time before:days
        | lead_time_recent:Lead time now:days | lead_time_trend:Change:percent""",
        "Lead time change:lead_time_trend:first | Lead time now:lead_time_recent:first",
        period="last 90 days against the 12 months before",
        filters=("largest sensor supplier",),
    ),
    "q28": plan(
        "duplicate_vendor",
        """SELECT LIFNR, vendor_name, golden_LIFNR, spend_at_stake FROM flagged_records
        WHERE check_name = 'duplicate_vendor' ORDER BY spend_at_stake DESC""",
        """LIFNR:Supplier number:text | vendor_name:Name in SAP:text
        | golden_LIFNR:Record to keep:text | spend_at_stake:Spend:usd""",
        "Duplicate records:LIFNR:count | Spend at stake:spend_at_stake:sum",
        by="supplier record",
    ),
    "q29": plan(
        "price_unit_error",
        """SELECT count(*) AS lines, sum(spend_at_stake) AS keyed, sum(expected_spend) AS expected
        FROM flagged_records WHERE check_name = 'price_unit_error'""",
        "lines:PO lines:count | keyed:Spend as keyed:usd | expected:Expected spend:usd",
        "PO lines:lines:first | Spend as keyed:keyed:first",
    ),
    "q30": plan(
        "data_health_score",
        "SELECT score, flagged_lines, total_lines FROM data_health",
        "score:Lines that pass:percent | flagged_lines:Flagged:count | total_lines:PO lines:count",
        "Lines that pass every check:score:first",
    ),
    # The held out questions.
    "h01": plan(
        "maverick_spend",
        f"""SELECT buyer_name, sum(spend) AS maverick_spend FROM maverick_lines
        WHERE {ORDERED} GROUP BY buyer_name ORDER BY maverick_spend DESC""",
        "buyer_name:Buyer:text | maverick_spend:Maverick spend:usd",
        "Most maverick spend:buyer_name:first",
        by="buyer",
    ),
    "h02": plan(
        "spend",
        """SELECT sum(spend) AS spend FROM spend_lines WHERE MATKL = 'BATT'
        AND BEDAT >= DATE '2026-01-01' AND BEDAT < DATE '2026-07-01'""",
        "spend:Spend:usd",
        "Battery spend:spend:first",
        period="January to June 2026",
    ),
    "h03": plan(
        "on_time",
        f"""SELECT avg(on_time::INT) AS on_time FROM receipt_lines
        WHERE region = 'Mexico' AND {RECEIVED}""",
        "on_time:On time:percent",
        "On time from Mexico:on_time:first",
    ),
    "h04": plan(
        "lead_time_variability",
        """SELECT LIFNR, vendor_name, lead_time_variability FROM vendor_facts
        WHERE lead_time_variability IS NOT NULL ORDER BY lead_time_variability DESC LIMIT 3""",
        f"{SUPPLIER} | lead_time_variability:Variability:percent",
        "Least predictable:vendor_name:first",
        by="supplier",
    ),
    "h05": plan(
        "production_order_risk",
        "SELECT AUFNR, product, GSTRP FROM order_risk WHERE GSTRP <= as_of() + 14 ORDER BY GSTRP",
        "AUFNR:Order:text | product:Product:text | GSTRP:Starts:date",
        "Orders:AUFNR:count",
        period="next 14 days",
    ),
    "h06": plan(
        "stock_cover_days",
        """SELECT MATNR, material_name, stock, stock_cover_days FROM stock_facts
        WHERE stock_cover_days IS NOT NULL ORDER BY stock_cover_days LIMIT 1""",
        """MATNR:Part number:text | material_name:Part:text | stock:Stock:count
        | stock_cover_days:Days left:days""",
        "Part:material_name:first | Days left:stock_cover_days:first",
        period="next 30 days",
    ),
    "h07": plan(
        "defect_ppm",
        """SELECT category_name, 1e6 * sum(rejected_qty) / sum(LOSMENGE) AS defect_ppm
        FROM inspection_lots WHERE BUDAT > as_of() - INTERVAL 6 MONTH AND BUDAT <= as_of()
        GROUP BY category_name ORDER BY defect_ppm DESC""",
        "category_name:Category:text | defect_ppm:Defects per million:ppm",
        "Highest defect rate:category_name:first",
        period="last 6 months",
        by="category",
    ),
    "h08": plan(
        "defect_ppm",
        """SELECT LIFNR, vendor_name, sum(rejected_qty) AS rejected FROM inspection_lots
        WHERE BUDAT > as_of() - INTERVAL 12 MONTH AND BUDAT <= as_of()
        GROUP BY LIFNR, vendor_name ORDER BY rejected DESC""",
        f"{SUPPLIER} | rejected:Rejected pieces:count",
        "Most rejected pieces:vendor_name:first",
        by="supplier",
    ),
    "h09": plan(
        "missing_schedule_line",
        f"""SELECT count(*) AS lines FROM flagged_records
        WHERE check_name = 'missing_schedule_line' AND {ORDERED}""",
        "lines:PO lines:count",
        "Lines without a promised date:lines:first",
    ),
    "h10": plan(
        "gr_before_po",
        """SELECT LIFNR, vendor_name, count(*) AS receipts FROM flagged_records
        WHERE check_name = 'gr_before_po' GROUP BY LIFNR, vendor_name ORDER BY receipts DESC""",
        f"{SUPPLIER} | receipts:Receipts:count",
        "Most impossible receipts:vendor_name:first",
        period="all data",
        by="supplier",
    ),
    # The second held out questions, holdout2.yaml.
    "n01": plan(
        "spend_at_stake",
        "SELECT spend_at_stake, expected_spend, flagged_lines FROM data_health",
        """spend_at_stake:Spend at stake:usd | expected_spend:At usual prices:usd
        | flagged_lines:Flagged PO lines:count""",
        "Spend at stake:spend_at_stake:first",
    ),
    "n02": plan(
        "duplicate_vendor spend",
        """SELECT LIFNR, vendor_name, spend_rank, spend_12m FROM vendor_facts
        WHERE LIFNR IN (SELECT golden_LIFNR FROM flagged_records
            WHERE check_name = 'duplicate_vendor')""",
        f"{SUPPLIER} | spend_rank:Rank by spend:count | spend_12m:Spend:usd",
        "Rank by spend:spend_rank:first | Supplier:vendor_name:first",
        by="supplier",
    ),
    "n03": plan(
        "production_order_risk",
        """SELECT count(*) AS orders, sum(value_at_risk) AS value_at_risk FROM order_risk
        WHERE at_risk""",
        "orders:Orders at risk:count | value_at_risk:Value at risk:usd",
        "Value at risk:value_at_risk:first | Orders at risk:orders:first",
        period="next 30 days",
    ),
    "n04": plan(
        "on_time",
        """SELECT LIFNR, vendor_name, on_time_recent, on_time_before FROM vendor_facts
        WHERE on_time_recent < 0.8 ORDER BY on_time_recent""",
        f"""{SUPPLIER} | on_time_recent:On time now:percent
        | on_time_before:On time before:percent""",
        "Late suppliers:LIFNR:count | On time now:on_time_recent:first",
        period="last 90 days",
        filters=("late suppliers",),
        by="supplier",
    ),
    "n05": plan(
        "in_full",
        f"""SELECT avg(in_full::INT) AS in_full, count(in_full) AS lines FROM receipt_lines
        WHERE {RECEIVED}""",
        "in_full:In full:percent | lines:Lines received:count",
        "In full:in_full:first",
    ),
    "n06": plan(
        "contract_status",
        """SELECT LIFNR, vendor_name, contract_end, days_left FROM vendor_facts
        WHERE contract_status = 'active' ORDER BY days_left""",
        f"{SUPPLIER} | contract_end:Contract ends:date | days_left:Days left:days",
        "Suppliers with a running contract:LIFNR:count",
        period="today",
        by="supplier",
    ),
    "n07": plan(
        "hard_savings cost_avoidance",
        f"""WITH hard AS (
            SELECT sum(hard_savings) AS hard_savings FROM savings_lines WHERE {ORDERED}
        ), avoided AS (
            SELECT sum(cost_avoidance) AS cost_avoidance FROM avoidance_lines WHERE {ORDERED}
        )
        SELECT hard_savings, cost_avoidance FROM hard CROSS JOIN avoided""",
        "hard_savings:Hard savings:usd | cost_avoidance:Cost avoidance:usd",
        "Hard savings:hard_savings:first | Cost avoidance:cost_avoidance:first",
    ),
    "n08": plan(
        "maverick_spend",
        f"""SELECT category_name, sum(spend) AS maverick_spend FROM maverick_lines
        WHERE {ORDERED} GROUP BY category_name ORDER BY maverick_spend DESC""",
        "category_name:Category:text | maverick_spend:Maverick spend:usd",
        "Most maverick spend:category_name:first | Maverick spend:maverick_spend:first",
        by="category",
    ),
    "n09": plan(
        "defect_ppm",
        """SELECT LIFNR, vendor_name, 1e6 * sum(rejected_qty) / sum(LOSMENGE) AS defect_ppm
        FROM inspection_lots WHERE BUDAT > as_of() - INTERVAL 12 MONTH AND BUDAT <= as_of()
        GROUP BY LIFNR, vendor_name ORDER BY defect_ppm DESC LIMIT 5""",
        f"{SUPPLIER} | defect_ppm:Defects per million:ppm",
        "Highest defect rate:vendor_name:first",
        by="supplier",
    ),
    "n10": plan(
        "negotiation_priority spend",
        """SELECT LIFNR, vendor_name, negotiation_priority, negotiation_rank, negotiation_reasons,
            spend_12m
        FROM vendor_facts WHERE spend_rank = 1""",
        f"""{SUPPLIER} | negotiation_priority:Score:points | negotiation_rank:Rank:count
        | negotiation_reasons:Main reasons:text | spend_12m:Spend:usd""",
        "Score:negotiation_priority:first | Supplier:vendor_name:first",
        filters=("largest supplier by spend",),
    ),
}

PLANS["q31"] = PLANS["h09"]  # the same question, see holdout.yaml

ALSO = {"Which production orders next month are at risk, and why?": AT_RISK}


def brief_from(facts: list[dict]) -> Brief:
    """A brief that only repeats facts: dull, but every number is right."""

    def points(*topics):
        return [f"{f['fact']} [{f['id']}]" for f in facts if f["topic"] in topics]

    return Brief(
        situation=points("supplier", "spend"),
        leverage_points=points("price", "savings", "category"),
        risks=points("alternatives", "orders at risk", "quality"),
        suggested_asks=points("contract"),
        walk_away_position=points("alternatives")[:1] or points("contract")[:1],
        talking_points=points("delivery") or points("contract")[:1],
    )


def fake_llm(questions: list[dict]) -> FakeLLM:
    """Replies to each known question with its plan, and explains without any number."""
    plans = {q["text"]: PLANS[q["id"]] for q in questions} | ALSO

    def reply(system, messages, schema):
        if schema is Explanation:
            return Explanation(text="The table shows the answer. Open a row to see what is behind.")
        if schema is Brief:
            return brief_from(json.loads(messages[0]["content"].partition("\n")[2]))
        for message in reversed(messages):
            if message["role"] == "user" and message["content"] in plans:
                return plans[message["content"]].model_copy(deep=True)
        return words("clarify", "Offline I only know the evaluation questions. Pick one of those.")

    return FakeLLM(reply)

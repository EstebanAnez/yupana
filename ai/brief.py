"""The negotiation brief for one supplier: facts from the engine, words from the LLM.

Python writes the facts, each with an id (F1, F2...), its numbers already formatted, and the rows
behind it. The LLM writes the brief from these facts and cites them. A point that cites nothing, or
holds a number that its cited facts do not have, sends the brief back. If that does not help, there
is no brief: the facts are shown instead.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd
from pydantic import BaseModel, Field

from ai import grounding
from ai.llm import LLM, LLMError
from engine import metrics, risk, scores
from engine.config import param
from engine.sql import query
from ui import text

RETRIES = 2
ROWS = 16  # source rows shown under a fact: 15 months touch 16 calendar months
CITATIONS = 4  # more than this per point, and nobody can say what supports what
CITATION = re.compile(r"\[(F\d+(?:\s*[,;]?\s*F\d+)*)\]")  # [F3], and [F3, F7] as well


# -------------------------------------------------------------------- facts


@dataclass
class Fact:
    id: str
    topic: str
    text: str
    metric: str  # its definition in metrics.yaml, or "" for plain master data
    rows: pd.DataFrame  # where the numbers come from, with plain English headers
    units: dict[str, str]  # header -> unit, for the number format
    total_rows: int  # `rows` holds the first ones only
    names: tuple[str, ...] = ()  # part names in the text: "14 speaker" is no quantity
    moved: tuple[str, str] | None = None  # (before, now) as written in the text


class _Facts(list):
    def add(
        self, topic, words, metric, frame, columns: dict[str, tuple[str, str]], names=(), moved=None
    ) -> None:
        words = words.replace("..", ".")  # names like "Clearhaven Auto Glass Inc."
        rows = frame[list(columns)].head(ROWS).reset_index(drop=True)
        rows.columns = [label for label, _ in columns.values()]
        units = dict(columns.values())
        self.append(
            Fact(
                f"F{len(self) + 1}",
                topic,
                words,
                metric,
                rows,
                units,
                len(frame),
                tuple(names),
                moved,
            )
        )


def facts(con, lifnr: str) -> list[Fact]:
    """What the engine knows about a supplier that matters in a negotiation."""
    found = _Facts()
    only = {"vendor": [lifnr]}
    vendor = query(con, f"SELECT * FROM clean_vendors WHERE LIFNR = '{lifnr}'")
    name = vendor["NAME1"][0]
    preferred = "a preferred" if vendor["preferred_flag"][0] else "not a preferred"
    found.add(
        "supplier",
        f"{name} in {vendor['ORT01'][0]}, {vendor['LAND1'][0]} is {preferred} supplier.",
        "", vendor,
        {"LIFNR": ("Supplier number", "text"), "NAME1": ("Name", "text"),
         "ORT01": ("City", "text"), "LAND1": ("Country", "text")},
    )  # fmt: skip
    _spend_facts(con, found, lifnr, only)
    _agreement_facts(con, found, lifnr)
    _price_facts(con, found, lifnr, only)
    _delivery_facts(con, found, only)
    _quality_facts(con, found, lifnr, only)
    _order_facts(con, found, lifnr)
    return list(found)


def _spend_facts(con, found: _Facts, lifnr: str, only: dict) -> None:
    ranked = metrics.pareto_curve(con)
    mine = ranked[ranked["LIFNR"] == lifnr]
    if mine.empty:
        found.add(
            "spend", "Kestrova bought nothing from this supplier in the last 12 months.", "spend",
            mine, {"vendor_name": ("Supplier", "text"), "spend": ("Spend", "usd")},
        )  # fmt: skip
        return
    parts = metrics.spend(con, by="material", only=only).sort_values("spend", ascending=False)
    found.add(
        "spend",
        f"Kestrova spent {text.money(mine['spend'].iloc[0])} with this supplier in the last 12 "
        f"months, #{mine['rank'].iloc[0]} of {len(ranked)} suppliers.",
        "spend", parts, {"material_name": ("Part", "text"), "spend": ("Spend", "usd")},
    )  # fmt: skip
    by_category = metrics.spend(con, by=["category", "vendor"])
    main = by_category[by_category["LIFNR"] == lifnr].sort_values("spend").iloc[-1]
    rivals = by_category[by_category["MATKL"] == main["MATKL"]].sort_values(
        "spend", ascending=False
    )
    others = rivals[rivals["LIFNR"] != lifnr]
    share = text.percent(main["spend"] / rivals["spend"].sum(), 0)
    words = f"This is {share} of all spend on {main['category_name']} in the last 12 months. "
    if others.empty:
        words += "No other supplier sells this category to Kestrova."
    else:
        words += (
            f"{text.count(len(others), 'other supplier')} in the category. The largest of the "
            f"others is {others['vendor_name'].iloc[0]} with "
            f"{text.money(others['spend'].iloc[0])}."
        )
    found.add(
        "alternatives", words, "spend", rivals,
        {"vendor_name": ("Supplier", "text"), "spend": ("Spend", "usd")},
    )  # fmt: skip
    quadrants = scores.kraljic_quadrant(con)
    quadrant = quadrants[quadrants["MATKL"] == main["MATKL"]]
    if len(quadrant):
        kind = quadrant["quadrant"].iloc[0].replace("_", " ")
        found.add(
            "category",
            f"{main['category_name']} is a {kind} category in the Kraljic matrix. "
            f"The usual approach is to {quadrant['approach'].iloc[0]}. "
            f"{text.percent(quadrant['single_source_share'].iloc[0], 0)} of its spend is on parts "
            "with a single supplier.",
            "kraljic_quadrant", quadrant,
            {"category_name": ("Category", "text"), "profit_impact": ("Share of spend", "percent"),
             "vendors": ("Suppliers", "count"), "single_source_share": ("One source", "percent"),
             "lead_time": ("Lead time", "days")},
        )  # fmt: skip


def _agreement_facts(con, found: _Facts, lifnr: str) -> None:
    contracts = metrics.contract_status(con)
    contract = contracts[contracts["LIFNR"] == lifnr]
    status, ends = contract["contract_status"].iloc[0], contract["KDATE"].iloc[0]
    words = {
        "none": "There is no active contract with this supplier.",
        "active": f"The contract runs until {text.day(ends)}.",
        "expiring": f"The contract ends on {text.day(ends)}, "
        f"in {contract['days_left'].fillna(0).iloc[0]:.0f} days.",
    }[status]
    found.add(
        "contract", words, "contract_status",
        contract.assign(status=text.CONTRACTS[status]),
        {"vendor_name": ("Supplier", "text"), "status": ("Contract", "text"),
         "contract": ("Contract number", "text"), "KDATE": ("Ends", "date")},
    )  # fmt: skip
    records = query(
        con,
        f"""
        SELECT m.MAKTX, arg_max(i.NETPR, (i.valid_from, i.INFNR)) AS NETPR,
            max(i.valid_to) AS valid_to
        FROM clean_EINA_EINE i JOIN clean_MARA m USING (MATNR)
        WHERE i.LIFNR = '{lifnr}' AND as_of() BETWEEN i.valid_from AND i.valid_to
        GROUP BY i.MATNR, m.MAKTX ORDER BY m.MAKTX
        """,
    )
    found.add(
        "contract",
        f"Agreed prices are on file for {text.count(len(records), 'part')} (valid info records)."
        if len(records)
        else "No agreed prices are on file: there is no valid info record.",
        "", records,
        {"MAKTX": ("Part", "text"), "NETPR": ("Agreed price", "price"),
         "valid_to": ("Valid until", "date")},
    )  # fmt: skip
    around = metrics.maverick_lines(con, only={"vendor": [lifnr]})
    if len(around):
        total = metrics.maverick_spend(con, only={"vendor": [lifnr]}).iloc[0]
        found.add(
            "contract",
            f"{text.money(total['maverick_spend'])} was bought here in the last 12 months although "
            "a contract for the part existed. That cost "
            f"{text.money(total['paid_above_contract'])} more than the contract prices.",
            "maverick_spend", around,
            {"EBELN": ("PO number", "text"), "BEDAT": ("Ordered", "date"),
             "MENGE": ("Quantity", "count"), "price": ("Price paid", "price"),
             "contract_price": ("Contract price", "price"), "spend": ("Spend", "usd")},
        )  # fmt: skip


def _price_facts(con, found: _Facts, lifnr: str, only: dict) -> None:
    trend = metrics.price_trend_12m(con, by="vendor")
    trend = trend[trend["LIFNR"] == lifnr]
    if len(trend):
        parts = metrics.price_trend_12m(con)
        parts = parts[parts["LIFNR"] == lifnr].sort_values("price_trend_12m", ascending=False)
        change = trend["price_trend_12m"].iloc[0]
        moved = f"{'rose' if change > 0 else 'fell'} by {text.percent(abs(change))}"
        if abs(change) < 0.0005:
            moved = "did not change"
        words = (
            f"Prices {moved} over the last 12 months, weighted by "
            f"spend. The largest rise is {text.percent(parts['price_trend_12m'].iloc[0])} for "
            f"{parts['material_name'].iloc[0]}, now {text.price(parts['price_recent'].iloc[0])}."
        )
        if parts["price_trend_12m"].iloc[0] < 0.0005:
            words = words.partition(" The largest")[0]
        found.add(
            "price", words, "price_trend_12m", parts,
            {"material_name": ("Part", "text"), "price_year_ago": ("A year ago", "price"),
             "price_recent": ("Now", "price"), "price_trend_12m": ("Change", "percent")},
            names=parts["material_name"][:1],
        )  # fmt: skip
    bought = set(metrics.spend(con, by="material", only=only)["MATNR"])
    spread = metrics.price_spread(con)
    spread = spread[spread["MATNR"].isin(bought)].sort_values("price_spread", ascending=False)
    if len(spread):
        found.add(
            "price", *_own_prices(con, spread, lifnr),
            {"material_name": ("Part", "text"), "own": ("This supplier", "price"),
             "min_price": ("Lowest price", "price"), "cheapest": ("Cheapest supplier", "text"),
             "max_price": ("Highest price", "price"), "price_spread": ("Spread", "percent")},
            names=spread["material_name"],
        )  # fmt: skip
    elif bought:
        found.add(
            "alternatives",
            "No part from this supplier was also bought from another supplier in the last 12 "
            "months.",
            "price_spread",
            metrics.spend(con, by="material", only=only).sort_values("spend", ascending=False),
            {"material_name": ("Part", "text"), "spend": ("Spend", "usd")},
        )  # fmt: skip
    for measure, words, metric in (
        (metrics.hard_savings, "hard savings (lower prices than before)", "hard_savings"),
        (metrics.cost_avoidance, "cost avoidance (announced increases negotiated down)",
         "cost_avoidance"),
    ):  # fmt: skip
        saved = measure(con, by=["buyer", "vendor"], only=only)
        if len(saved) and saved[metric].sum() > 0:
            found.add(
                "savings",
                f"Buyers reached {text.money(saved[metric].sum())} of {words} with this supplier "
                "in the last 12 months.",
                metric, saved,
                {"buyer_name": ("Buyer", "text"), metric: ("Amount", "usd")},
            )  # fmt: skip


def _own_prices(con, spread: pd.DataFrame, lifnr: str) -> tuple[str, str, pd.DataFrame]:
    """How this supplier's prices compare for the parts that others sell too."""
    names = dict(con.execute("SELECT LIFNR, NAME1 FROM clean_vendors").fetchall())
    own = metrics.average_price(con)
    own = own[own["LIFNR"] == lifnr].set_index("MATNR")["price"]
    spread = spread.assign(
        own=spread["MATNR"].map(own), cheapest=spread["cheapest_vendor"].map(names)
    )
    spread["gap"] = spread["own"] / spread["min_price"] - 1
    spread = spread.sort_values("gap", ascending=False)
    top = spread.iloc[0]
    words = (
        f"{text.count(len(spread), 'part')} from this supplier could also be bought elsewhere in "
        "the last 12 months. "
    )
    if top["gap"] < 0.0005:
        words += "No other supplier was cheaper on average."
    else:
        words += (
            f"The widest gap is {top['material_name']}: {text.price(top['own'])} on average from "
            f"this supplier, {text.price(top['min_price'])} from {top['cheapest']}. That is "
            f"{text.percent(top['gap'], 0)} more."
        )
    return words, "price_spread", spread


def _delivery_facts(con, found: _Facts, only: dict) -> None:
    days = int(param("production_order_risk", "recent_days"))
    first, last = (
        int(param("on_time_trend", key)) // 30 for key in ("before_from_days", "before_to_days")
    )
    months = {"by": ["vendor", "month"], "only": only, "months": first}
    on_time = metrics.on_time_trend(con, only).dropna(subset=["on_time_recent"])
    if len(on_time):
        now, before = (
            text.percent(on_time[f"on_time_{key}"].iloc[0], 0) for key in ("recent", "before")
        )
        limit = text.percent(param("production_order_risk", "late_supplier_below"), 0)
        words = f"{now} of deliveries were on time in the last {days} days."
        if pd.notna(on_time["on_time_before"].iloc[0]):
            change = on_time["on_time_recent"].iloc[0] - on_time["on_time_before"].iloc[0]
            moved = _moved(before, now)
            if not moved.startswith("stayed"):  # a change between two rates is in points
                moved += f", {text.points(change)}"
            words = (
                f"On time deliveries {moved} (from {first} to {last} months ago, "
                f"compared with the last {days} days)."
            )
        found.add(
            "delivery", f"{words} Kestrova calls a supplier late below {limit}.",
            "on_time_trend", metrics.on_time(con, **months).iloc[::-1],
            {"month": ("Month", "date"), "on_time": ("On time", "percent"),
             "received_lines": ("Deliveries", "count")},
            moved=(before, now),
        )  # fmt: skip
    otif = metrics.otif(con, only=only)
    if len(otif) and pd.notna(otif["otif"].iloc[0]):
        found.add(
            "delivery",
            f"Over the last 12 months {text.percent(otif['otif'].iloc[0], 0)} of deliveries were "
            "on time and in full.",
            "otif", metrics.otif(con, by=["vendor", "month"], only=only).iloc[::-1],
            {"month": ("Month", "date"), "otif": ("OTIF", "percent"),
             "received_lines": ("Deliveries", "count")},
        )  # fmt: skip
    lead = metrics.lead_time_trend(con, only).dropna(subset=["lead_time_trend"])
    if len(lead):
        row = lead.iloc[0]
        before, now = (f"{row[f'lead_time_{key}']:.0f}" for key in ("before", "recent"))
        found.add(
            "delivery",
            f"Lead time {_moved(before, now, ' days')} (the 12 months before, compared with the "
            f"last {days} days).",
            "lead_time_trend", metrics.lead_time(con, **months).iloc[::-1],
            {"month": ("Month", "date"), "lead_time": ("Lead time", "days"),
             "received_lines": ("Deliveries", "count")},
            moved=(before, now),
        )  # fmt: skip


def _moved(before: str, now: str, unit: str = "") -> str:
    old, new = (float(value.rstrip("%")) for value in (before, now))
    if old == new:
        return f"stayed at {now}{unit}"
    return f"{'rose' if new > old else 'fell'} from {before}{unit} to {now}{unit}"


def _quality_facts(con, found: _Facts, lifnr: str, only: dict) -> None:
    chart = metrics.defect_p_chart(con)
    chart = chart[chart["LIFNR"] == lifnr].iloc[::-1]
    columns = {
        "month": ("Month", "date"), "inspected_qty": ("Inspected", "count"),
        "rejected_qty": ("Rejected", "count"), "defect_share": ("Defects", "percent"),
        "upper_limit": ("Upper limit", "percent"),
    }  # fmt: skip
    ppm = metrics.defect_ppm(con, only=only)
    if chart.empty or ppm.empty or pd.isna(ppm["defect_ppm"].iloc[0]):
        found.add(
            "quality", "No part from this supplier was inspected in the last 12 months, so there "
            "is no defect rate.", "defect_ppm", chart, columns,
        )  # fmt: skip
        return
    everyone = metrics.defect_ppm(con)["defect_ppm"].iloc[0]
    found.add(
        "quality",
        f"{ppm['defect_ppm'].iloc[0]:,.0f} of a million inspected parts were defective in the last "
        f"12 months. The average over all suppliers is {everyone:,.0f}.",
        "defect_ppm", chart, columns,
    )  # fmt: skip
    drifting = metrics.drifting_vendors(con)
    drifting = drifting[drifting["LIFNR"] == lifnr].iloc[::-1]
    if len(drifting):
        worst = drifting.iloc[0]
        found.add(
            "quality",
            f"Defects went above the normal limit in {text.count(len(drifting), 'recent month')}. "
            f"In {worst['month']:%B %Y} {worst['defect_share']:.2%} were defective, the limit was "
            f"{worst['upper_limit']:.2%}.",
            "defect_p_chart", chart, columns,
        )  # fmt: skip


def _order_facts(con, found: _Facts, lifnr: str) -> None:
    details = risk.production_order_risk(con)
    mine = details[details["LIFNR"] == lifnr]
    if mine.empty:
        return
    orders = risk.risk_summary(con, details)
    orders = orders[orders["AUFNR"].isin(mine["AUFNR"])]
    horizon = int(param("production_order_risk", "horizon_days"))
    parts = list(mine["component"].drop_duplicates())
    others = details[details["AUFNR"].isin(orders["AUFNR"]) & (details["LIFNR"] != lifnr)]
    words = (
        f"{text.count(len(orders), 'production order')} starting in the next {horizon} days may "
        f"lack this supplier's {', '.join(parts)}. Value at risk: "
        f"{text.money(orders['value_at_risk'].sum())}."
    )
    if len(others):
        words += (
            f" {others['AUFNR'].nunique()} of them may also lack a part from "
            f"{', '.join(others['vendor_name'].drop_duplicates())}."
        )
    found.add(
        "orders at risk", words, "production_order_risk", orders,
        {"AUFNR": ("Order", "text"), "product": ("Product", "text"), "GSTRP": ("Starts", "date"),
         "value_at_risk": ("Value at risk", "usd")},
        names=parts,
    )  # fmt: skip
    for (matnr, part), lines in mine.groupby(["MATNR", "component"], sort=False):
        first = lines.sort_values("need_date").iloc[0]
        ordered = risk.unreceived_lines(con, [matnr])
        ordered = ordered[ordered["LIFNR"] == lifnr]
        coming = ordered[ordered["state"] == "open"]
        if coming.empty:
            words = f"No delivery of {part} is scheduled."
        else:
            following = coming[coming["EINDT"] == coming["EINDT"].min()]
            words = (
                f"{coming['MENGE'].sum():,.0f} pieces of {part} are on order in total. The next "
                f"delivery is {following['MENGE'].sum():,.0f} pieces, promised for "
                f"{text.day(first['next_promised'])} and expected on "
                f"{text.day(first['next_expected'])} at this supplier's usual delay."
            )
        overdue = ordered[ordered["state"] == "overdue"]["MENGE"].sum()
        if overdue:
            words += f" {overdue:,.0f} pieces are overdue."
        found.add(
            "orders at risk",
            f"{words} The first order needs the part on {text.day(first['need_date'])}.",
            "production_order_risk", ordered,
            {"EBELN": ("PO number", "text"), "BEDAT": ("Ordered", "date"),
             "MENGE": ("Quantity", "count"), "EINDT": ("Promised", "date"),
             "state": ("Status", "text")},
            names=[part],
        )  # fmt: skip


def as_json(found: list[Fact]) -> str:
    """What the LLM gets to see."""
    return json.dumps(
        [{"id": f.id, "topic": f.topic, "fact": f.text} for f in found],
        ensure_ascii=False,
        indent=1,
    )


# -------------------------------------------------------------------- the brief

Points = list[str]


class Brief(BaseModel):
    situation: Points = Field(description="1 or 2 points: who they are to us and what is going on")
    leverage_points: Points = Field(description="2 to 4 points: what strengthens our position")
    risks: Points = Field(description="1 to 3 points: what weakens our position or can go wrong")
    suggested_asks: Points = Field(description="2 to 4 points: what to ask for, most wanted first")
    walk_away_position: Points = Field(
        description="1 or 2 points: the least we accept and what we do without a deal"
    )
    talking_points: Points = Field(description="2 to 4 points: sentences the buyer can say aloud")


@dataclass
class Result:
    facts: list[Fact]
    brief: Brief | None = None
    message: str = ""  # why there is no brief
    attempts: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def cited(self) -> list[Fact]:
        used = {
            number for points in _sections(self.brief) for p in points for number in cited_ids(p)
        }
        return [fact for fact in self.facts if fact.id in used]


RULES = """You write a one page negotiation brief for a buyer at Kestrova Motors, a fictional
electric vehicle maker, who meets one supplier. You get facts with ids.

- Use only these facts. Add no other number, date, name, event or market knowledge.
- End every point with the ids of the facts it rests on, like [F3] or [F3][F7]. Every number in a
  point must stand in a fact that the same point cites, with the same unit. Cite at most four.
- Copy numbers exactly as written. Do not calculate, add, compare or estimate new ones, and do not
  write half, double or twice. An ask without a number from a fact stays in words, such as "a firm
  delivery date for the open order".
- Do not propose terms of your own, such as payment days, notice periods or price cuts in percent.
- Never add hard savings and cost avoidance together, and never call one the other.
- Weigh the facts honestly. If there is no second source, say that walking away is not realistic yet
  and what has to happen first. A fact that weakens our position belongs under risks.
- If production orders are at risk, cover delivery and quality.
- Talking points are said to the supplier. They never give away our weak spots: no missing second
  source, no value of orders at risk, no internal score or category.
- One or two short sentences per point, in plain words, without headings or markdown."""


def write(found: list[Fact], llm: LLM, on_step: Callable[[str], None] = lambda s: None) -> Result:
    """The brief, or a message when the LLM cannot write one that matches the facts."""
    result = Result(found)
    messages = [{"role": "user", "content": f"Facts:\n{as_json(found)}"}]
    for attempt in range(1, RETRIES + 2):
        result.attempts = attempt
        on_step("Writing the brief" if attempt == 1 else "Writing it again")
        try:
            brief = llm.ask(RULES, messages, Brief, smart=True)
        except LLMError as error:
            result.message = str(error)
            return result
        on_step("Checking every number")
        problems = check(brief, found)
        if not problems:
            result.brief = brief
            return result
        result.problems += problems
        messages += [
            {"role": "assistant", "content": brief.model_dump_json()},
            {"role": "user", "content": "The brief failed the check:\n- " + "\n- ".join(problems)
             + "\nSend the whole brief again with these points fixed."},
        ]  # fmt: skip
    result.message = (
        "I could not write a brief in which every number matches its source, so I am not showing "
        "one. These are the facts to prepare from."
    )
    return result


def check(brief: Brief, found: list[Fact]) -> list[str]:
    """What is wrong with a brief, in words the LLM can act on."""
    known = {fact.id: fact for fact in found}
    problems, used = [], set()
    for name, points in zip(Brief.model_fields, _sections(brief), strict=True):
        section = name.replace("_", " ")
        if not any(point.strip() for point in points):
            problems.append(f"The section {section} is empty.")
        for point in points:
            ids = cited_ids(point)
            used |= set(ids)
            if unknown := sorted(set(ids) - set(known)):
                problems.append(f"{section}: {', '.join(unknown)} does not exist.")
            for problem in _point_problems(point, [known[i] for i in ids if i in known]):
                problems.append(f'{section}: {problem} in "{point}"')
    topics = {fact.topic for fact in found}
    if "orders at risk" in topics:
        for topic in ("delivery", "quality"):
            if topic in topics and not any(known[i].topic == topic for i in used & set(known)):
                problems.append(f"Orders are at risk, so use a fact about {topic}.")
    return problems


UP = "rose|rise|risen|increased|grew|climbed|went up|improved"
DOWN = "fell|fall|fallen|decreased|dropped|declined|slipped|went down|worsened"
SAVINGS = {"hard_savings": "hard saving", "cost_avoidance": "avoid(?:ance|ed)"}


def _point_problems(point: str, cited: list[Fact]) -> list[str]:
    if not CITATION.search(point):
        return ["no citation like [F3]"]
    problems = []
    if len(cited) > CITATIONS:
        problems.append(f"more than {CITATIONS} facts cited: split the point")
    words, texts = CITATION.sub(" ", point), [fact.text for fact in cited]
    for part in sorted({n for fact in cited for n in fact.names}, key=len, reverse=True):
        words = words.replace(part, "the part")
        texts = [fact_text.replace(part, "the part") for fact_text in texts]
    if wrong := grounding.without_source(words, texts):
        problems.append(f"{', '.join(wrong)} is not in the cited facts")
    for metric, label in SAVINGS.items():
        amounts = [f.text for f in cited if f.topic == "savings"]
        if amounts and re.search(rf"\b{label}", words, re.IGNORECASE):
            if not any(fact.metric == metric for fact in cited):
                problems.append(f"the cited amount is not {metric.replace('_', ' ')}")
    for before, now in re.findall(r"\bfrom (\d+%?)(?: \w+)? to (\d+%?)", words):
        if any(fact.moved == (now, before) and now != before for fact in cited):
            problems.append(f"the change goes from {now} to {before}")
    for own, other in ((UP, "fell"), (DOWN, "rose")):
        for amount in re.findall(rf"\b(?:{own}) by (\d[\d.]*%)", words, re.IGNORECASE):
            facts = [t for t in texts if amount in t]
            if facts and all(re.search(rf"\b{other} by {re.escape(amount)}", t) for t in facts):
                problems.append(f"the fact says it {other} by {amount}")
    return problems


def _sections(brief: Brief | None) -> list[Points]:
    return [getattr(brief, name) for name in Brief.model_fields] if brief else []


def cited_ids(point: str) -> list[str]:
    """F3 and F7 for a point that ends with [F3][F7] or [F3, F7]."""
    groups = CITATION.findall(point)
    return list(dict.fromkeys(one for group in groups for one in re.findall(r"F\d+", group)))

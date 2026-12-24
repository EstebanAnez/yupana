"""The analyst sentence of each page (docs/UI_DESIGN.md rule 1), built only from engine results.

Each function takes what the page already loaded from ui.queries and returns (sentence, sources).
Key numbers are wrapped in ** so brand.say() shows them in Indigo. BRAND.md voice: the number or
finding first, then the reason; under 20 words a sentence; no adjectives where a number will do.
"""

from collections import Counter

from ui import text

WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}


def _number(count: int) -> str:
    return WORDS.get(count, f"{count:,}")


def data_health(health: dict) -> tuple[str, list[str]]:
    score, checks = health["score"], health["checks"]
    review = sum(c["count"] > 0 for c in checks.values())
    words = f"The data is **{score['score']:.1%} healthy**. "
    if not review:
        words += f"All {_number(len(checks))} checks pass."
    else:
        issues = text.count(review, "issue")
        duplicates = checks.get("duplicate_vendor", {}).get("count", 0)
        if duplicates:
            twice = (
                "one supplier is entered twice"
                if duplicates == 2
                else f"{duplicates} supplier records are duplicates"
            )
            words += f"Fix **{issues}** before trusting spend rankings: {twice}."
        else:
            words += f"Fix **{issues}** before trusting the numbers."
    return words, [f"checked {score['total_lines']:,} PO lines", "EKKO EKPO EKET EKBE LFA1"]


def supply_risk(risk: dict, days: int, health: float) -> tuple[str, list[str]]:
    orders, total = risk["orders"], risk["orders_in_horizon"]
    sources = ["clean views", "AFKO RESB MARD EKET EKBE", f"health {health:.1%}"]
    if orders.empty:
        return (
            f"No orders starting in the next {days} days are at risk. "
            f"**{text.count(total, 'order')}** checked.",
            sources,
        )
    words = (
        f"**{len(orders)} of {total} orders** starting in the next {days} days are at risk: "
        f"**{text.money3(risk['value_at_risk'])}**."
    )
    counts = Counter(name for names in orders["suppliers"] for name in names)
    if not counts:
        return words, sources
    main, waiting = counts.most_common(1)[0]
    who = "All" if waiting == len(orders) else f"{_number(waiting).capitalize()} of them"
    words += f" {who} wait on {text.short_name(main)}"
    delivery = risk["delivery"]
    row = delivery[delivery["vendor_name"] == main]
    if len(row) and row["why"].iloc[0] == text.REASONS["late_supplier"]:
        before, now = row["on_time_before"].iloc[0], row["on_time_recent"].iloc[0]
        words += f", whose on time rate fell from {before:.0%} to {now:.0%}"
    if waiting == len(orders):  # "Suppliers involved: 2" stands beside it: name the other too
        words += text.also_from([(name, k) for name, k in counts.most_common() if name != main])
    return words + ".", sources


def spend(spend: dict, months: int) -> tuple[str, list[str]]:
    words = (
        f"Spend was **{text.money3(spend['spend'])}** in the last {months} months. "
        f"Hard savings **{text.money3(spend['hard_savings'])}**, cost avoidance "
        f"{text.money3(spend['cost_avoidance'])}, kept apart."
    )
    return words, ["clean views", "EKKO EKPO PRICE_EVENTS", "spend · hard_savings · cost_avoidance"]


def suppliers(ranked) -> tuple[str, list[str]]:
    sources = ["clean views", "EKKO EKPO EKET EKBE QALS", "negotiation_priority"]
    if ranked.empty:
        return "No supplier matches these filters.", sources
    first = ranked.iloc[0]
    words = (
        f"Talk to **{text.short_name(first['vendor_name'])}** first: "
        f"**{first['score']:.1f} of 100** points."
    )
    if first.get("reasons"):
        words += f" Main reasons: {str(first['reasons']).lower()}."
    return words, sources


def what_if(result, names: dict[str, str], parts: dict[str, str]) -> tuple[str, list[str]]:
    """The what-if sentence, number first: what happens, then the net at risk. The levers, named,
    go to the mono line under it.

    `names` maps LIFNR to supplier names and `parts` MATNR to component names, for the levers.
    """
    plan = result.scenario
    happens = []
    if result.added:
        happens.append(f"**{result.added} more {_orders(result.added)}** miss their start")
    if result.saved:
        verb = "is" if result.saved == 1 else "are"
        happens.append(f"**{result.saved} {_orders(result.saved)}** {verb} saved")
    words = (" and ".join(happens) if happens else "No order changes") + "."
    if plan.quality and result.reasons_cleared:
        words += (f" The quality drift reason leaves {result.reasons_cleared} "
                  f"{_orders(result.reasons_cleared)}.")  # fmt: skip
    count, value = result.after
    words += f" Net: **{text.count(count, 'order')}, {text.money3(value)}** at risk."
    sources = ["scenario", *levers(plan, names, parts), "same engine as the page"]
    return words[:1].upper() + words[1:], sources


def _orders(n: int) -> str:
    return "order" if n == 1 else "orders"


def levers(plan, names: dict[str, str] | None = None, parts: dict[str, str] | None = None):
    """The levers in mono, short: Orisento +10 d · expedite 4500002911 to Dec 29, 2026 · stock +50.
    With `names` and `parts` the supplier and the component are named."""
    names, parts = names or {}, parts or {}

    def who(lifnr: str) -> str:
        return text.short_name(names[lifnr]) if lifnr in names else "delay"

    return (
        [f"{who(v)} +{d} d" for v, d in plan.delay]
        + [f"expedite {e} to {text.day(d)}" for e, _, d in plan.expedite]
        + [f"{who(v) if v in names else 'quality'} quality normal" for v in plan.quality]
        + [f"{parts.get(m, 'stock')} +{u}" for m, u in plan.stock]
    )

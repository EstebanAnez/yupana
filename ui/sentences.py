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

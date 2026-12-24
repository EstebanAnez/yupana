"""Plain words, icons and number formats used on every page (docs/UI.md sections 4, 5 and 8)."""

import math

import pandas as pd

from engine.config import param

RED, AMBER, GREEN, NEUTRAL, ACCENT = "#BB0000", "#E9730C", "#107E3E", "#6A6D70", "#2A2470"

# The fixed severity words of docs/BRAND.md (Voice 7). Red "At risk" is only for production orders.
AT_RISK, NEEDS_REVIEW, OK, NO_DATA = "At risk", "Needs review", "OK", "No data"

REASONS = {
    "late_supplier": "Late supplier",
    "lead_time_rising": "Lead time rising",
    "quality_drift": "Quality drift",
    "no_contract": "No contract",
}
OTHER_REASON = "Not enough on order"  # short, but nothing is wrong with the supplier
COVERED = "Covered"
CONTRACTS = {"none": "No contract", "expiring": "Expiring", "active": "Active"}
# The color of a chip comes from its first words: the app draws a colored chip, never an emoji.
CHIP_COLORS = {
    "red": (AT_RISK, "Late supplier", "Quality drift", "Overdue"),
    "orange": (NEEDS_REVIEW, "Lead time rising", "No contract", "Expiring", "Contract ends",
               "Bought around", OTHER_REASON, "No promised date"),
    "green": (OK, COVERED, "Active"),
}  # fmt: skip


def chip_color(label: str) -> str:
    """red, orange, green or gray for a chip's words."""
    for color, starts in CHIP_COLORS.items():
        if any(label.startswith(start) for start in starts):
            return color
    return "gray"


FACTORS = {
    "annual_spend": "Spend",
    "contract_gap_or_expiring": "Contract gap or expiring",
    "price_trend_12m": "Price increase",
    "price_spread": "Price spread",
    "poor_otif": "Poor delivery",
    "high_defect_ppm": "Defects",
}
QUADRANTS = {
    "strategic": "Strategic: partner",
    "leverage": "Leverage: compete",
    "bottleneck": "Bottleneck: secure supply",
    "non_critical": "Non critical: automate",
}
CHECKS = {
    "duplicate_vendor": "Duplicate supplier",
    "price_unit_error": "Price unit error",
    "gr_before_po": "Receipt before PO",
    "missing_schedule_line": "No promised date",
}


def money(value: float) -> str:
    """Money, the one rule for every card, headline, sentence and brief: 3 significant figures.
    $4.47M, $44.8K, $62.0M, $762M, $930. A card and the sentence about it show the same figure.
    Tables show whole dollars."""
    return money3(value)


def money3(value: float) -> str:
    """Money to 3 significant figures: $4.47M, $44.8K, $762M, $930. Same as money()."""
    if value is None or pd.isna(value):
        return "–"
    size, sign = abs(value), "-" if value < 0 else ""
    for scale, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        scaled = size / scale
        if round(scaled, 2) >= 1:
            decimals = 2 if scaled < 9.995 else 1 if scaled < 99.95 else 0
            if round(scaled, decimals) >= 1000 and unit != "B":
                continue  # 999.96K is $1.00M
            return f"{sign}${scaled:,.{decimals}f}{unit}"
    return f"{sign}${size:,.0f}"


def price(value: float) -> str:
    """A unit price. Cheap parts keep four decimals."""
    return f"${value:,.4f}" if abs(value) < 1 else f"${value:,.2f}"


def percent(value: float, digits: int = 1) -> str:
    return "–" if value is None or pd.isna(value) else f"{value:.{digits}%}"


def change(value: float) -> str:
    """A percent change of one amount, such as a price or a lead time: +6%."""
    return "–" if value is None or pd.isna(value) else f"{value:+.0%}"


def points(change: float) -> str:
    """A change between two rates, in percentage points, not percent: 95.0% to 70.0% is −25 pts
    (a 26% drop of the rate would be a different number)."""
    if change is None or pd.isna(change):
        return "–"
    value = round(float(change) * 100, 1)
    if value == 0:
        return "0 pts"
    number = f"{abs(value):.1f}".removesuffix(".0")
    return f"{'+' if value > 0 else '−'}{number} pts"


def day(value) -> str:
    """Jan 5, 2027"""
    if value is None or pd.isna(value):
        return "–"
    value = pd.Timestamp(value)
    return f"{value:%b} {value.day}, {value.year}"


def md(value: str) -> str:
    """Markdown reads two dollar signs as a formula, so escape them."""
    return value.replace("$", "\\$")


def short_name(vendor: str) -> str:
    """First word of a supplier name, enough to tell suppliers apart in tight places."""
    return vendor.split(" ")[0]


def also_from(others: list[tuple[str, int]]) -> str:
    """After "all wait on Orisento": "; 2 also need parts from Arneses", the orders' other
    suppliers and how many orders need each, so the sentence agrees with "Suppliers involved: 2"."""
    if not others:
        return ""
    (name, k), rest = others[0], others[1:]
    words = f"; {k} also {'needs' if k == 1 else 'need'} parts from {short_name(name)}"
    return words + "".join(f", {k} from {short_name(name)}" for name, k in rest)


def short_product(name: str) -> str:
    """Kestrova Pallas SUV long range AWD -> Pallas SUV"""
    return " ".join(name.removeprefix("Kestrova ").split(" ")[:2])


def short_parts(names: list[str]) -> str:
    """The first part without its technical suffix, and how many more there are."""
    if not names:
        return ""
    words = [w for w in names[0].split(" ") if not any(c.isdigit() for c in w)]
    more = f" +{len(names) - 1}" if len(names) > 1 else ""
    return " ".join(words or [names[0]]) + more


def count(number: int, word: str) -> str:
    return f"{number:,} {word}" if number == 1 else f"{number:,} {word}s"


def otif(share: float) -> str:
    """Needs review 83.8%: below the target of 90 percent in metrics.yaml. An orange chip."""
    if share is None or pd.isna(share):
        return NO_DATA
    low = share < param("negotiation_priority", "otif_target")
    return f"{NEEDS_REVIEW if low else OK} {share:.1%}"


# Where a column of an analyst answer lives in SAP, for the column tooltips.
SAP_FIELDS = {
    "EBELN": "EKKO.EBELN", "EBELP": "EKPO.EBELP", "BEDAT": "EKKO.BEDAT", "EKGRP": "T024.EKGRP",
    "buyer": "T024.EKNAM", "LIFNR": "LFA1.LIFNR", "vendor_name": "LFA1.NAME1",
    "NAME1": "LFA1.NAME1", "LAND1": "LFA1.LAND1", "MATNR": "MARA.MATNR",
    "material_name": "MARA.MAKTX", "MAKTX": "MARA.MAKTX", "MATKL": "MARA.MATKL",
    "category": "T023T.WGBEZ", "category_name": "T023T.WGBEZ", "MENGE": "EKPO.MENGE",
    "NETPR": "EKPO.NETPR", "EINDT": "EKET.EINDT",
    "BUDAT": "EKBE.BUDAT", "contract_end": "EKKO.KDATE", "KDATE": "EKKO.KDATE",
    "AUFNR": "AFKO.AUFNR", "GSTRP": "AFKO.GSTRP", "BDTER": "RESB.BDTER",
}  # fmt: skip


SAVED_NO_CALL = "Saved answer, no live call"
# Under every refusal, below the model's own words: the same fact, whatever the model said.
READ_ONLY = "Yupana only reads your data. Nothing was changed."


def cents(usd: float) -> str:
    """A small cost, to 2 significant figures and at least 2 decimals: $0.0011, $0.012, $0.25."""
    if usd <= 0:
        return "$0"
    if usd < 0.0001:
        return "under $0.0001"
    rounded = float(f"{usd:.2g}")  # 0.000999 is $0.0010, not $0.00100
    return f"${rounded:.{max(2, 1 - math.floor(math.log10(rounded)))}f}"


def spent(used) -> str:
    """2.4 s · gpt-5.4-mini · 3,120 tokens · $0.0011. No cost when the price is not confirmed.
    Cached input tokens are billed for less, so they are named: two questions of the same size
    can cost very different amounts."""
    words = [f"{used.seconds:.1f} s", used.model, f"{used.tokens:,} tokens"]
    if used.cached:
        words[-1] += f" ({used.cached:,} cached)"
    if used.usd is not None:
        words.append(cents(used.usd))
    return " · ".join(words)

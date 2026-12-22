"""What-if scenarios on production order risk (docs/POLISH.md 2, metrics.yaml what_if).

A scenario changes the inputs of production_order_risk: a vendor ships later, an open PO line is
expedited, a vendor's quality is back to normal, a component gets safety stock. engine/risk.py runs
the same SQL with these changes written in; an empty scenario writes nothing, so it is the baseline
run itself, not a copy of it. The data is never edited.
"""

import re
from dataclasses import dataclass, field
from datetime import date

import pandas as pd
from duckdb import DuckDBPyConnection

from engine.config import definitions

ID = re.compile(r"^[0-9]{1,10}$")  # LIFNR, EBELN
MATERIAL = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,17}$")  # MATNR such as SENS-0001


def params() -> dict:
    return definitions()["what_if"]["params"]


@dataclass(frozen=True)
class Scenario:
    """Every lever at its value. Zero changes are dropped, so a zero scenario is the baseline."""

    delay: tuple[tuple[str, int], ...] = ()  # (LIFNR, extra days)
    expedite: tuple[tuple[str, int, date], ...] = ()  # (EBELN, EBELP, new expected date)
    expedite_cost: float = 0.0  # the planner's quote
    quality: tuple[str, ...] = ()  # LIFNR back to its normal defect rate
    stock: tuple[tuple[str, int], ...] = ()  # (MATNR, extra units)
    name: str = field(default="", compare=False)

    def __post_init__(self):
        most_delay, most_stock = int(params()["max_delay_days"]), int(params()["max_safety_stock"])
        delay = {v: min(max(int(d), 0), most_delay) for v, d in self.delay if ID.match(str(v))}
        stock = {m: min(max(int(u), 0), most_stock) for m, u in self.stock if MATERIAL.match(m)}
        expedite = {(e, int(p)): d for e, p, d in self.expedite if ID.match(str(e))}
        object.__setattr__(self, "delay", tuple(sorted((v, d) for v, d in delay.items() if d)))
        object.__setattr__(self, "stock", tuple(sorted((m, u) for m, u in stock.items() if u)))
        object.__setattr__(
            self, "expedite", tuple(sorted((e, p, d) for (e, p), d in expedite.items()))
        )
        quality = sorted({v for v in self.quality if ID.match(str(v))})
        object.__setattr__(self, "quality", tuple(quality))
        cost = max(float(self.expedite_cost), 0.0) if self.expedite else 0.0
        object.__setattr__(self, "expedite_cost", cost)

    @property
    def empty(self) -> bool:
        return not (self.delay or self.expedite or self.quality or self.stock)

    def text(self) -> str:
        """The scenario for the URL, such as d100633.10~e4500002911.10.20270102.12796~q100932."""
        parts = [f"d{v}.{d}" for v, d in self.delay]
        # The planner's cost is one quote for all expedited lines: written once, on the first.
        parts += [f"e{e}.{p}.{d:%Y%m%d}.{round(self.expedite_cost) if i == 0 else 0}"
                  for i, (e, p, d) in enumerate(self.expedite)]  # fmt: skip
        parts += [f"q{v}" for v in self.quality] + [f"s{m}.{u}" for m, u in self.stock]
        return "~".join(parts)

    @classmethod
    def from_text(cls, words: str) -> "Scenario":
        """Read a scenario from the URL. Anything it cannot read is left out, never guessed."""
        delay, expedite, quality, stock, cost = [], [], [], [], 0.0
        words = words or ""
        if len(words) > 400:  # cut at a whole part, never in the middle of a number
            words = words[:400].rsplit("~", 1)[0]
        for part in words.split("~"):
            try:
                if found := re.fullmatch(r"d(\d+)\.(\d+)", part):
                    delay.append((found[1], int(found[2])))
                elif found := re.fullmatch(r"e(\d+)\.(\d+)\.(\d{8})\.(\d+)", part):
                    day = date(int(found[3][:4]), int(found[3][4:6]), int(found[3][6:]))
                    expedite.append((found[1], int(found[2]), day))
                    cost += int(found[4])
                elif found := re.fullmatch(r"q(\d+)", part):
                    quality.append(found[1])
                elif found := re.fullmatch(r"s([A-Z0-9-]+)\.(\d+)", part):
                    stock.append((found[1], int(found[2])))
            except ValueError:
                continue
        return cls(tuple(delay), tuple(expedite), cost, tuple(quality), tuple(stock))

    # ------------------------------------------------------------ what engine/risk.py writes in

    def expected_sql(self, baseline: str) -> str:
        """The expected date of an unreceived PO line `u`, after the scenario. Expediting never
        makes a line later than it already was: the earlier of the new date and the old one."""
        sql = baseline
        if self.delay:
            cases = " ".join(f"WHEN '{v}' THEN {d}" for v, d in self.delay)
            sql = f"{sql} + CASE u.LIFNR {cases} ELSE 0 END"
        if self.expedite:
            cases = " ".join(
                f"WHEN u.EBELN = '{e}' AND u.EBELP = {p} THEN least(DATE '{d.isoformat()}', {sql})"
                for e, p, d in self.expedite
            )
            sql = f"CASE {cases} ELSE {sql} END"
        return sql

    def stock_sql(self, baseline: str) -> str:
        """Unrestricted stock of component `q`, after the scenario."""
        if not self.stock:
            return baseline
        cases = " ".join(f"WHEN '{m}' THEN {u}" for m, u in self.stock)
        return f"{baseline} + any_value(CASE q.MATNR {cases} ELSE 0 END)"


BASELINE = Scenario()


# -------------------------------------------------------------------- before and after


@dataclass
class Result:
    scenario: Scenario
    orders: pd.DataFrame  # AUFNR, product, GSTRP, before, after, at_risk_before, at_risk_after,
    # change ("now at risk" or "saved")
    before: tuple[int, float]  # orders at risk, value at risk
    after: tuple[int, float]
    added: int
    saved: int
    reasons_cleared: int  # orders whose quality_drift reason went away


def compare(baseline: pd.DataFrame, changed: pd.DataFrame, scenario: Scenario) -> Result:
    """Two risk_summary results, order by order. Orders that are at risk in neither are left out."""
    columns = ["AUFNR", "product", "GSTRP", "at_risk", "value_at_risk", "reasons"]
    both = baseline[columns].merge(changed[columns], on=["AUFNR", "product", "GSTRP"],
                                   suffixes=("_before", "_after"))  # fmt: skip
    both = both[both["at_risk_before"] | both["at_risk_after"]].copy()
    both["change"] = ""
    both.loc[both["at_risk_after"] & ~both["at_risk_before"], "change"] = "now at risk"
    both.loc[both["at_risk_before"] & ~both["at_risk_after"], "change"] = "saved"
    cleared = sum(
        "quality_drift" in b and "quality_drift" not in a
        for b, a in zip(both["reasons_before"], both["reasons_after"], strict=True)
    )
    orders = both.rename(
        columns={"value_at_risk_before": "before", "value_at_risk_after": "after"}
    ).sort_values(["GSTRP", "AUFNR"], ignore_index=True)
    return Result(
        scenario=scenario,
        orders=orders[
            [
                "AUFNR",
                "product",
                "GSTRP",
                "before",
                "after",
                "at_risk_before",
                "at_risk_after",
                "change",
            ]
        ],  # fmt: skip
        before=(int(baseline["at_risk"].sum()), float(baseline["value_at_risk"].sum())),
        after=(int(changed["at_risk"].sum()), float(changed["value_at_risk"].sum())),
        added=int((orders["change"] == "now at risk").sum()),
        saved=int((orders["change"] == "saved").sum()),
        reasons_cleared=int(cleared),
    )


def run(
    con: DuckDBPyConnection, scenario: Scenario, baseline: pd.DataFrame | None = None
) -> Result:
    """The scenario against the baseline, both from engine/risk.py."""
    from engine import risk

    baseline = risk.risk_summary(con) if baseline is None else baseline
    changed = baseline if scenario.empty else risk.risk_summary(con, scenario=scenario)
    return compare(baseline, changed, scenario)


def default_expedite_cost(con: DuckDBPyConnection, ebeln: str, ebelp: int) -> float:
    """The prefilled quote for expediting one PO line: a share of its value (metrics.yaml)."""
    found = con.execute(
        "SELECT MENGE * price FROM po_lines WHERE EBELN = ? AND EBELP = ?", [ebeln, ebelp]
    ).fetchone()
    return float(found[0]) * params()["default_expedite_share"] if found and found[0] else 0.0

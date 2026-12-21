"""negotiation_priority, kraljic_quadrant and the two stock metrics."""

from math import sqrt
from statistics import stdev

import pytest

from engine import metrics, scores
from engine.config import definitions
from tests.conftest import day
from tests.test_metrics import PARTS, purchases

FACTORS = list(scores.default_weights())


def test_weights_in_the_yaml_add_up_to_one():
    assert sum(scores.default_weights().values()) == pytest.approx(1)


def test_score_is_the_sum_of_its_points(world):
    ranked = scores.negotiation_priority(world.con)
    points = sum(ranked[f"points_{name}"] for name in FACTORS)
    assert ranked["score"].to_list() == pytest.approx(points.to_list())
    assert ranked["score"].between(0, 100).all()
    assert ranked["score"].is_monotonic_decreasing
    assert list(ranked["rank"]) == list(range(1, len(ranked) + 1))


def test_big_vendors_without_an_agreement_come_first(world):
    """Stories 1 and 2: the contract gaps and the expiring battery contract lead the list."""
    ranked = scores.negotiation_priority(world.con)
    spend = metrics.spend(world.con, by="vendor").head(10)["LIFNR"]
    gaps = ranked[ranked["LIFNR"].isin(spend) & (ranked["contract_gap_or_expiring"] == 1)]
    assert len(gaps) == 4
    assert gaps["rank"].max() <= 8


def test_points_follow_percentile_rank_and_weight(world):
    ranked = scores.negotiation_priority(world.con)
    weight = scores.default_weights()["annual_spend"]
    by_spend = ranked.sort_values("annual_spend", ascending=False)["points_annual_spend"]
    assert by_spend.iloc[0] == pytest.approx(100 * weight)
    assert by_spend.iloc[-1] == 0


def test_one_weight_alone_ranks_by_that_factor(world):
    only_spend = {name: 0 for name in FACTORS} | {"annual_spend": 3}
    ranked = scores.negotiation_priority(world.con, only_spend)
    assert ranked["annual_spend"].is_monotonic_decreasing
    assert ranked["score"].iloc[0] == pytest.approx(100)
    assert scores.top_reasons(ranked.iloc[0]) == ["annual_spend"]


@pytest.mark.parametrize("weights", [{"nonsense": 1}, {"annual_spend": -1}])
def test_bad_weights_are_refused(one_world, weights):
    with pytest.raises(ValueError):
        scores.negotiation_priority(one_world.con, weights)


def test_kraljic_splits_each_axis_at_its_median(world):
    grid = scores.kraljic_quadrant(world.con).set_index("MATKL")
    assert len(grid) == 12 and not {"MRO", "ITSW"} & set(grid.index)
    assert grid["profit_impact"].sum() == pytest.approx(1)
    high_impact = grid["profit_impact"] > grid["profit_impact"].median()
    high_risk = grid["supply_risk"] > grid["supply_risk"].median()
    names = {
        (True, True): "strategic",
        (True, False): "leverage",
        (False, True): "bottleneck",
        (False, False): "non_critical",
    }
    expected = [names[pair] for pair in zip(high_impact, high_risk, strict=True)]
    assert list(grid["quadrant"]) == expected
    entry = definitions()["metrics"]["kraljic_quadrant"]
    assert list(grid["approach"]) == [entry["approach"][q] for q in grid["quadrant"]]


def test_kraljic_reads_batteries_and_fasteners_right(world):
    """Few suppliers and much money against nine suppliers and little money."""
    grid = scores.kraljic_quadrant(world.con).set_index("MATKL")
    assert grid.loc["BATT", "quadrant"] == "strategic"
    assert grid.loc["FAST", "quadrant"] == "non_critical"
    assert grid.loc["FAST", "vendors"] == 9 and grid.loc["FAST", "single_source_share"] == 0


def needs(*rows):
    """Production orders that each need some quantity of M1 on one day."""
    orders = [{"AUFNR": str(i), "MATNR": "CAR", "GSTRP": day(d)} for i, (d, _) in enumerate(rows)]
    parts = [
        {"AUFNR": str(i), "MATNR": "M1", "BDMNG": quantity, "BDTER": day(d)}
        for i, (d, quantity) in enumerate(rows)
    ]
    return {"AFKO": orders, "RESB": parts, "MARA": PARTS}


def test_stock_cover_counts_the_next_30_days(tiny):
    stock = {"MARD": [{"MATNR": "M1", "WERKS": "NL01", "LABST": 50}]}
    con = tiny(**needs((-1, 999), (0, 100), (29, 200), (30, 999)), **stock)
    row = metrics.stock_cover_days(con).iloc[0]
    assert row["daily_need"] == 10  # 300 in 30 days
    assert row["stock_cover_days"] == 5


def test_safety_stock_by_hand(tiny):
    lines = [
        {"number": 1, "bedat": -40, "budat": -30},  # 10 days
        {"number": 2, "bedat": -34, "budat": -20},  # 14 days
    ]
    stock = {"MARD": [{"MATNR": "M1", "WERKS": "NL01", "LABST": 50}]}
    con = tiny(**(purchases(*lines) | needs((-5, 365), (-3, 365)) | stock))
    demand = [365, 365] + [0] * 363
    mean, spread = 2, stdev(demand)
    expected = 1.65 * sqrt(12 * spread**2 + mean**2 * stdev([10, 14]) ** 2)
    row = metrics.safety_stock(con).iloc[0]
    assert row["safety_stock"] == pytest.approx(expected)
    assert row["below_safety_stock"]

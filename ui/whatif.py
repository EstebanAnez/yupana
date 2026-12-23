"""Supply risk's what-if panel (docs/POLISH.md 2, design 08): try a scenario, see before and after.

The controls live in session state and in the URL (?scenario=). Every number shown comes from
engine/scenario.py, which runs the page's own risk engine on the changed inputs.
"""

from datetime import timedelta
from string import ascii_uppercase

import pandas as pd
import streamlit as st

from engine.scenario import Scenario, params
from ui import brand, data, echarts, queries, sentences, sheets, text
from ui.queries import Filters

SAVED = "wi_saved"  # [{"name", "text", "words", "totals"}], in the order they were saved
LINE = "wi_line"


def _options() -> dict:
    return data.load(queries.what_if_options)


def _line_label(line) -> str:
    return (f"{line.EBELN} / {line.EBELP} · {line.material_name} · {line.MENGE:,} · "
            f"{text.day(line.EINDT)}")  # fmt: skip


def _vendors(options: dict, filters: Filters, scenario: Scenario) -> list[str]:
    """The suppliers that get a delay slider: those picked in the filter, else the one with the
    most value at risk; plus any the URL's scenario delays."""
    picked = [v for v in filters.vendor if v in options["names"]][:3]
    first = list(options["vendors"]["LIFNR"][:1])
    return list(dict.fromkeys([*(picked or first), *(v for v, _ in scenario.delay)]))


def _components(options: dict, scenario: Scenario) -> list[str]:
    first = list(options["components"]["MATNR"][:1])
    return list(dict.fromkeys([*first, *(m for m, _ in scenario.stock)]))


def _read_url(options: dict) -> None:
    """Once per visit: the scenario in the link sets the controls."""
    if st.session_state.get("wi_url_read"):
        return
    st.session_state["wi_url_read"] = True
    words = st.query_params.get("scenario", "")
    if not words:
        return
    scenario = Scenario.from_text(words)
    for vendor, days in scenario.delay:
        st.session_state[f"wi_delay_{vendor}"] = days
    for part, units in scenario.stock:
        st.session_state[f"wi_stock_{part}"] = units
    for vendor in scenario.quality:
        st.session_state[f"wi_quality_{vendor}"] = True
    lines = options["lines"]
    for ebeln, ebelp, day in scenario.expedite[:1]:
        found = lines[(lines["EBELN"] == ebeln) & (lines["EBELP"] == ebelp)] if len(lines) else []
        if len(found):
            st.session_state[LINE] = _line_label(found.iloc[0])
            st.session_state["wi_line_date"] = day
            st.session_state["wi_line_cost"] = float(scenario.expedite_cost)


def _chosen_line(options: dict):
    label = st.session_state.get(LINE)
    lines = options["lines"]
    for line in lines.itertuples() if len(lines) else ():
        if _line_label(line) == label:
            return line
    return None


def current(options: dict, filters: Filters) -> Scenario:
    """The scenario the controls hold right now, from session state."""
    _read_url(options)
    state = st.session_state
    seed = Scenario.from_text(st.query_params.get("scenario", ""))
    delay = tuple((v, state.get(f"wi_delay_{v}", 0)) for v in _vendors(options, filters, seed))
    stock = tuple((m, state.get(f"wi_stock_{m}", 0)) for m in _components(options, seed))
    quality = tuple(v for v in options["drifting"]["LIFNR"] if state.get(f"wi_quality_{v}"))
    line = _chosen_line(options)
    expedite, cost = (), 0.0
    if line is not None and state.get("wi_line_date"):
        expedite = ((line.EBELN, int(line.EBELP), state["wi_line_date"]),)
        cost = float(state.get("wi_line_cost") or 0.0)
    return Scenario(delay, expedite, cost, quality, stock)


def _new_line(options: dict) -> None:
    """A newly picked PO line starts on its earliest useful date and the prefilled quote."""
    line = _chosen_line(options)
    if line is None:
        return
    as_of = pd.Timestamp(options["as_of"]).date()
    latest = pd.Timestamp(line.EINDT).date() - timedelta(days=1)
    needed = pd.Timestamp(line.needed_by).date() - timedelta(days=1)
    st.session_state["wi_line_date"] = max(min(needed, latest), as_of + timedelta(days=1))
    from engine.scenario import default_expedite_cost

    cost = default_expedite_cost(data.connection(), line.EBELN, int(line.EBELP))
    st.session_state["wi_line_cost"] = float(round(cost, -2))


def reset() -> None:
    for key in [k for k in st.session_state if str(k).startswith("wi_") and k != SAVED]:
        del st.session_state[key]
    st.session_state["wi_url_read"] = True  # Reset means the baseline, not the link again
    st.query_params.pop("scenario", None)


# -------------------------------------------------------------------- the panel


def controls(options: dict, filters: Filters, scenario: Scenario) -> None:
    """The left side: the levers, the saved scenarios, Reset."""
    most_delay, most_stock = int(params()["max_delay_days"]), int(params()["max_safety_stock"])
    st.html('<div class="yp-steps"><span>What if…</span></div>')
    st.markdown("#### Try a scenario")
    st.caption("Changes stay here. The data is never edited.")
    for vendor in _vendors(options, filters, scenario):
        name = text.short_name(options["names"].get(vendor, vendor))
        st.session_state.setdefault(f"wi_delay_{vendor}", 0)
        st.slider(f"{name} ships later by", 0, most_delay, key=f"wi_delay_{vendor}",
                  format="+%d days")  # fmt: skip
    lines = options["lines"]
    if len(lines):
        labels = [_line_label(line) for line in lines.itertuples()]
        st.selectbox("Expedite PO", labels, index=None, key=LINE, placeholder="No PO expedited",
                     on_change=_new_line, args=(options,))  # fmt: skip
        line = _chosen_line(options)
        if line is not None:
            as_of = pd.Timestamp(options["as_of"]).date()
            latest = pd.Timestamp(line.EINDT).date() - timedelta(days=1)
            left, right = st.columns(2)
            first = as_of + timedelta(days=1)
            left.date_input("New date", min_value=first, max_value=max(latest, first),
                            key="wi_line_date")  # fmt: skip
            right.number_input("Expedite cost, $", min_value=0.0, step=500.0, format="%.0f",
                               key="wi_line_cost")  # fmt: skip
    for row in options["drifting"].itertuples():
        rate = f"Defect rate {row.defect_share:.1%} now, {row.pbar:.1%} normally."
        st.toggle(f"{text.short_name(row.vendor_name)} quality back to normal",
                  key=f"wi_quality_{row.LIFNR}", help=rate)  # fmt: skip
    names = dict(zip(options["components"]["MATNR"], options["components"]["component"],
                     strict=True))  # fmt: skip
    for part in _components(options, scenario):
        st.session_state.setdefault(f"wi_stock_{part}", 0)
        st.slider(f"Safety stock on {names.get(part, part)}", 0, most_stock,
                  key=f"wi_stock_{part}", format="+%d units")  # fmt: skip
    saved = st.session_state.get(SAVED, [])
    if saved:
        st.html('<div class="yp-steps" style="margin-top:6px"><span>Saved scenarios</span></div>')
        baseline = options["baseline"]
        rows = [("Baseline", "", _totals(int(baseline["at_risk"].sum()),
                                         float(baseline["value_at_risk"].sum())))]  # fmt: skip
        rows += [(s["name"], s["words"], s["totals"]) for s in saved]
        st.html(brand.scenario_list(rows))
    if not scenario.empty:
        st.button("Reset", key="wi_reset", on_click=reset)


def _totals(count: int, value: float) -> str:
    return f"{count} · {text.money(value)}"


def save(result) -> None:
    """Keep this scenario as A, B, C… Saving changes nothing else, the baseline least of all."""
    saved = st.session_state.setdefault(SAVED, [])
    if any(s["text"] == result.scenario.text() for s in saved):
        return
    name = ascii_uppercase[len(saved) % 26]
    words = ", ".join(sentences.levers(result.scenario))
    saved.append({"name": name, "text": result.scenario.text(), "words": words,
                  "totals": _totals(*result.after)})  # fmt: skip
    st.toast(f"Saved as scenario {name}", icon=":material/bookmark_added:")


def send(result) -> None:
    sheets.send_scenario(result.orders, ", ".join(sentences.levers(result.scenario)),
                         result.scenario.expedite_cost)  # fmt: skip


def results(result, options: dict) -> None:
    """The right side: the sentence, before and after, and the bars."""
    if result.scenario.empty:
        st.html(brand.state("Move a control to try a scenario.",
                            "The page above and below stays the baseline. The data is never "
                            "edited."))  # fmt: skip
        return
    parts = dict(zip(options["components"]["MATNR"], options["components"]["component"],
                     strict=True))  # fmt: skip
    words, sources = sentences.what_if(result, options["names"], parts)
    st.html(brand.say(words, sources))
    (count_before, value_before), (count_after, value_after) = result.before, result.after
    change = value_after - value_before
    saved = result.orders.loc[result.orders["change"] == "saved", "before"].sum()
    cost = result.scenario.expedite_cost
    st.html(
        brand.before_after(
            [
                ("Orders at risk", str(count_before), str(count_after),
                 f"{result.added} new · {result.saved} saved", ""),
                ("Value at risk", text.money(value_before), text.money(value_after),
                 f"{'+' if change > 0 else '–'}{text.money(abs(change))}" if change else "",
                 "needs_review" if change > 0 else "ok"),
                ("Expedite cost", text.money(0), text.money(cost),
                 f"{text.money(saved)} off the risk list" if cost and saved else "", "ok"),
            ]
        )
    )  # fmt: skip
    title = "Value at risk by order, baseline vs scenario"
    echarts.draw(echarts.scenario_bars(result.orders), title, key="what_if_bars",
                 height=90 + 44 * len(result.orders))  # fmt: skip


def section(filters: Filters) -> None:
    """The what-if panel and its results, between the KPIs and the orders table."""
    options = _options()
    scenario = current(options, filters)
    if scenario.empty:
        st.query_params.pop("scenario", None)
    else:
        st.query_params["scenario"] = scenario.text()
    result = data.load(queries.what_if, scenario.text())
    left, right = st.columns([1, 2], gap="medium")
    with left, st.container(border=True, key="what_if_panel"):
        controls(options, filters, scenario)
    with right:
        results(result, options)


def active(filters: Filters):
    """The scenario result if the controls hold one, else None: the title row's buttons."""
    options = _options()
    scenario = current(options, filters)
    return None if scenario.empty else data.load(queries.what_if, scenario.text())

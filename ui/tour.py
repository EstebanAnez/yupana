"""The 60 second tour (docs/POLISH.md section 4, design 09): four steps across the demo pages.

The step lives in st.session_state["tour"] (1 to 4). Each step has a card at the top of its page:
step dots, a headline, one sentence with numbers from the engine, and Back, Next and Skip tour.
Nothing here asks the model: step 3 replays the saved answer, so the tour works with no API key.
"""

from collections import Counter
from dataclasses import dataclass

import streamlit as st

import settings
from engine.config import param
from sheets import client as sheets_client
from sheets import export
from ui import brand, data, queries, sheets, text

ASK = "Which production orders next month are at risk, and why?"  # has a saved answer
SECONDS = 60
DRAWER = "tour_drawer"  # (step, drawer target): the drawer this step of the tour opened


@dataclass(frozen=True)
class Step:
    name: str  # brand.STEPS: Check, Find, Explain, Hand off
    page: str  # the page title in app.py
    path: str
    headline: str
    body: str
    next_label: str
    intro: str = ""  # a line above the headline: step 1 says what Yupana is


def facts() -> dict:
    """The engine results the cards quote, from the same cached queries as the pages."""
    health = data.load(queries.data_health, queries.Filters())
    risk = data.load(queries.supply_risk, queries.Filters())
    return facts_from(health, risk, lambda lifnr: len(data.load(queries.brief_facts, lifnr)))


def facts_from(health: dict, risk: dict, brief_facts) -> dict:
    """What the four cards say, from ui.queries results. `brief_facts(lifnr)` counts a brief's
    facts; it runs only when Sheets is not set up, the one case the tour opens a brief."""
    orders = risk["orders"]
    names = Counter(name for found in orders["suppliers"] for name in found)
    main, waiting = names.most_common(1)[0] if names else ("", 0)
    delivery = risk["delivery"]
    lifnr = delivery.loc[delivery["vendor_name"] == main, "LIFNR"]
    lifnr = str(lifnr.iloc[0]) if len(lifnr) else ""
    missing = sheets_client.missing()
    return {
        "checks": len(health["checks"]),
        "review": sum(c["count"] > 0 for c in health["checks"].values()),
        "lines": int(health["score"]["total_lines"]),
        "rank": health["rank"],
        "orders": len(orders),
        "in_horizon": int(risk["orders_in_horizon"]),
        "value": float(risk["value_at_risk"]),
        "first_order": str(orders["AUFNR"].iloc[0]) if len(orders) else "",
        "main": main,
        "waiting": waiting,
        "lifnr": lifnr,
        "brief_facts": brief_facts(lifnr) if missing and lifnr else 0,
        "days": int(param("production_order_risk", "horizon_days")),
        "tabs": len(export.ORDER),
        "sheets_missing": missing,
    }


def _check(f: dict) -> str:
    rank = f["rank"]
    if f["review"] and len(rank) == 2 and rank["golden_LIFNR"].nunique() == 1:
        merged = rank.iloc[0]  # one supplier, two records: what a buyer sees first
        return (
            "One supplier is entered twice, so its spend looks split in two. Merged, it's your "
            f"#{int(merged['rank_after'])} supplier, with {text.money3(merged['spend_after'])}."
        )
    if f["review"] and not rank.empty:
        before = " and ".join(f"#{r}" for r in rank["rank_before"])
        return (
            f"{f['review']} of {f['checks']} checks need review; merged, the supplier entered "
            f"twice moves from {before} to #{rank['rank_after'].iloc[0]}."
        )
    if f["review"]:
        return f"{f['review']} of {f['checks']} checks need review in {f['lines']:,} PO lines."
    return f"All {f['checks']} checks pass on {f['lines']:,} PO lines."


def _find(f: dict) -> str:
    if not f["orders"]:
        return f"0 of {f['in_horizon']} orders starting in the next {f['days']} days are at risk."
    who = ""
    if f["main"]:
        share = "all" if f["waiting"] == f["orders"] else f"{f['waiting']} of them"
        who = f", {share} waiting on {text.short_name(f['main'])}"
    return (
        f"{f['orders']} of {f['in_horizon']} orders starting in the next {f['days']} days are at "
        f"risk: {text.money3(f['value'])}{who}."
    )


def _drawer_note(f: dict) -> str:
    """Step 2 opens the first order at risk in the drawer: say what it shows."""
    return " In the panel: one order, and exactly why it's short." if f["first_order"] else ""


def _explain(f: dict) -> str:
    """No numbers here on purpose: the card shows before the answer is checked, so it says how
    the check works, not that it passed. Words for a supply chain person: no SQL, no Python."""
    return (
        "The AI only plans the query. The numbers come from the data, and the gold Verified "
        "badge appears only when they match the risk page."
    )


def _hand_off(f: dict) -> str:
    if not f["sheets_missing"]:
        return (
            f"{f['tabs']} tabs on live formulas, and a Check tab that compares each total with "
            "the app."
        )
    if f["lifnr"]:
        return (
            f"The brief: {f['brief_facts']} facts on {text.short_name(f['main'])}, each with its "
            "source, and the real workbook, view only."
        )
    return f"{f['tabs']} tabs on live formulas, as an .xlsx with the same formulas."


def _hand_off_head(f: dict) -> str:
    """The title says what step 4 hands off: the workbook, or, with no Google account, a brief."""
    if f["sheets_missing"] and f["lifnr"]:
        return (
            "Hand the work off: a brief where every number has its source, or the real Google "
            "Sheets workbook."
        )
    return "Hand the work off in a workbook that checks itself."


def steps(f: dict) -> list[Step]:
    hand_off_page = ("Analyst", "views/analyst.py")
    if f["sheets_missing"] and f["lifnr"]:
        hand_off_page = ("Suppliers", "views/suppliers.py")
    return [
        Step("Check", "Data health", "views/data_health.py",
             "Before any answer, Yupana checks the raw SAP data.", _check(f), "Next: what breaks",
             f"{WHAT} Four steps, about {SECONDS} seconds."),
        Step("Find", "Supply risk", "views/supply_risk.py",
             "Then it finds what breaks next month.", _find(f) + _drawer_note(f), "Next: ask why"),
        Step("Explain", "Analyst", "views/analyst.py",
             "Ask why in plain English, and every number is checked.", _explain(f),
             "Next: hand off"),
        Step("Hand off", *hand_off_page, _hand_off_head(f), _hand_off(f), "Finish tour"),
    ]  # fmt: skip


def current() -> int:
    return int(st.session_state.get("tour", 0))


def _asked(question: str) -> bool:
    return any(getattr(a, "question", "") == question for a in st.session_state.get("chat", []))


def answer_index(chat: list) -> int | None:
    """Where the tour's answer is in the chat, on a tour step on the Analyst page."""
    number = current()
    if not number or steps(facts())[number - 1].page != "Analyst":
        return None
    found = [i for i, answer in enumerate(chat) if getattr(answer, "question", "") == ASK]
    return found[-1] if found else None


def drawing_order(chat: list) -> list[int]:
    """The chat in the order it is drawn. On a tour step on the Analyst, the tour's answer comes
    first, under the card: a visitor who asked something before the tour saw step 3 land on that
    older answer, with the Verified answer below the screen."""
    first = answer_index(chat)
    rest = [i for i in range(len(chat)) if i != first]
    return rest if first is None else [first, *rest]


def go(number: int, f: dict | None = None) -> None:
    """Open step `number`: set what its page shows first, then switch to that page."""
    f = f or facts()
    step = steps(f)[number - 1]
    st.session_state["tour"] = number
    st.session_state[WELCOME_DONE] = True
    st.session_state.pop(YOUR_TURN, None)
    st.session_state.pop("drawer", None)
    st.session_state.pop(DRAWER, None)
    if step.name == "Find" and f["first_order"]:
        st.session_state["drawer"] = ("order", f["first_order"])
    if step.name == "Explain":
        arrivals = st.session_state.get(ARRIVALS, 0) + 1  # each arrival shows the top once
        st.session_state[ARRIVALS] = st.session_state[TOP] = arrivals
        if not _asked(ASK):
            st.session_state["ask"] = ASK
    if step.name == "Hand off" and step.page == "Suppliers":
        st.session_state["drawer"] = ("brief", f["lifnr"])  # facts only: it asks no model
    if "drawer" in st.session_state:
        st.session_state[DRAWER] = (number, st.session_state["drawer"])
    st.switch_page(step.path)


def end() -> None:
    st.session_state.pop("tour", None)
    st.session_state.pop("drawer", None)
    st.session_state.pop(DRAWER, None)


YOUR_TURN = "yp_your_turn"  # the Analyst shows TURN above its chips until a question is asked
TURN = "Your turn: ask anything about this company's suppliers, orders or spend."
DONE = "yp_tour_done"  # the toast, said once on the page the tour ends on


def finish() -> None:
    """The last step's Next, from the card or from the drawer: the tour ends on the Analyst chat,
    with or without Google Sheets (step 4 is the Analyst, or the Suppliers brief)."""
    end()
    st.session_state[YOUR_TURN] = True
    st.session_state[DONE] = True
    arrivals = st.session_state.get(ARRIVALS, 0) + 1  # the chat's end, shown once per finish
    st.session_state[ARRIVALS] = st.session_state[END] = arrivals
    st.switch_page("views/analyst.py")


def done_toast() -> None:
    if st.session_state.pop(DONE, False):
        st.toast("Tour done. Start it again anytime from the sidebar.",
                 icon=":material/check_circle:")  # fmt: skip


def in_drawer(target: tuple) -> None:
    """The step's Next at the top of the drawer the tour opened. The drawer is a dialog: at 1440 px
    it covers the card's buttons, and on a phone the whole page. Other drawers get nothing."""
    number = current()
    if not number or st.session_state.get(DRAWER) != (number, target):
        return
    _next_bar(number, "drawer")


def under_answer() -> None:
    """The step's buttons again under the tour's answer, at every step on the Analyst page
    (Explain, and Hand off when Sheets is set up). The page scrolls to the answer, below the
    card, so at 1440 px and on a phone the card's buttons are out of view there. Called right
    after the tour's answer, which is drawn first."""
    number = current()
    if not number or steps(facts())[number - 1].page != "Analyst" or not _asked(ASK):
        return
    _next_bar(number, "answer")


def _real_workbook(step: Step, f: dict, key: str) -> None:
    """With no Google key, step 4 links the workbook from the real Google run, in a new tab."""
    if step.name == "Hand off" and f["sheets_missing"]:
        st.link_button("Open the real workbook", settings.view_url(), key=key,
                       icon=":material/open_in_new:")  # fmt: skip


def _next_bar(number: int, where: str) -> None:
    """The line "Tour · step 2 of 4" and the step's Next, where the visitor is looking."""
    f = facts()
    all_steps = steps(f)
    step = all_steps[number - 1]
    with st.container(key=f"yp_tour_{where}", horizontal=True, vertical_alignment="center"):
        st.caption(f"Tour · step {number} of {len(all_steps)}", width="stretch")
        if step.name == "Hand off" and not f["sheets_missing"]:
            if st.button("Send to Sheets", key=f"tour_{where}_send", icon=":material/table_view:"):
                sheets.send_workbook(data.connection())
        _real_workbook(step, f, f"tour_{where}_workbook")
        if st.button(step.next_label, key=f"tour_{where}_next", type="primary",
                     icon=":material/arrow_forward:", icon_position="right"):  # fmt: skip
            if number == len(all_steps):
                finish()
            go(number + 1, f)


# A drawer is a modal dialog: while it is open the browser makes the rest of the page inert, the
# tour card included, so its buttons could not be clicked (steps 2 and 4 open a drawer). This
# script takes `inert` off the card's ancestors while a drawer and the card are both there. A
# press on the card would also count as a press outside the dialog, which closes it before the
# click lands, so presses that start on the card stop before the dialog hears them; the click
# itself goes on to the button. The drawer's backdrop still covers the rest of the page, and
# brand.TOUR_OVER_DRAWER lifts the card above it. One fixed script with no user input in it,
# installed once per browser tab.
LIFT_SCRIPT = """<script>
(() => {
  if (window.ypTourLift) return;
  window.ypTourLift = true;
  const open = () => document.querySelector('[data-testid="stDialog"] .st-key-yp_drawer');
  const lift = () => {
    const card = document.querySelector(".st-key-yp_tour");
    if (!card || !open()) return;
    for (let el = card; el && el !== document.body; el = el.parentElement) {
      if (el.hasAttribute("inert")) el.removeAttribute("inert");
    }
  };
  new MutationObserver(lift).observe(document.body,
    {subtree: true, childList: true, attributes: true, attributeFilter: ["inert"]});
  lift();
  const onCard = (e) => {
    const card = document.querySelector(".st-key-yp_tour");
    if (card && open() && card.contains(e.target)) e.stopPropagation();
  };
  const presses = ["pointerdown", "pointerup", "mousedown", "mouseup", "touchstart", "touchend"];
  for (const type of presses) window.addEventListener(type, onCard, true);
})();
</script>"""


def install() -> None:
    st.sidebar.html(LIFT_SCRIPT, unsafe_allow_javascript=True)


# Step 3's answer is the newest message of a chat, so the page lands scrolled to its end, the bottom
# of the table, with the card, the question and the Verified badge above the screen. On arrival at
# step 3 this shows the top instead: from 1000 px up the card, and with it the question and the
# answer's header; on a narrower screen the question, so the header and its badge are in view. It
# waits for the badge, sets the scroll a few times over 1.6 s as late parts of the answer draw,
# and stops as soon as the visitor scrolls, presses a key or touches the screen. A fixed script
# with a counter in it, so a new arrival runs it again; nothing typed by a visitor goes in.
TOP = "yp_tour_top"  # an arrival at step 3 waiting for its page
ARRIVALS = "yp_tour_arrivals"  # only grows, so the browser tells one arrival from the next
TOP_SCRIPT = """<script>
(() => {
  const arrival = ARRIVAL;
  if (window.ypTourTop === arrival) return;
  window.ypTourTop = arrival;
  let moved = false;
  const stop = () => { moved = true; };
  for (const type of ["wheel", "touchstart", "keydown"]) {
    window.addEventListener(type, stop, {once: true});
  }
  const scroller = (el) => {
    for (let p = el.parentElement; p; p = p.parentElement) {
      const y = getComputedStyle(p).overflowY;
      if ((y === "auto" || y === "scroll") && p.scrollHeight > p.clientHeight) return p;
    }
    return document.scrollingElement;
  };
  const place = () => {
    const badge = document.querySelector(".yp-verified");
    const card = document.querySelector(".st-key-yp_tour");
    const bubbles = document.querySelectorAll(".yp-bubble");
    if (!badge || !card || !bubbles.length) return false;
    if (moved) return true;
    const wide = window.innerWidth >= 1000;
    const target = wide ? card : bubbles[0];  // the tour's answer is drawn first
    const box = scroller(target);
    const top = box === document.scrollingElement ? 0 : box.getBoundingClientRect().top;
    box.scrollTop += target.getBoundingClientRect().top - top - (wide ? 8 : 60);  // phone header
    return true;
  };
  const start = Date.now();
  const wait = () => {
    if (place()) { for (const ms of [150, 400, 900, 1600]) setTimeout(place, ms); return; }
    if (Date.now() - start < 20000) setTimeout(wait, 100);
  };
  wait();
})();
</script>"""


def show_top() -> None:
    """On the Analyst page, once per arrival at step 3: the script above."""
    arrival = st.session_state.pop(TOP, None)
    if arrival and current() and steps(facts())[current() - 1].name == "Explain":
        st.sidebar.html(TOP_SCRIPT.replace("ARRIVAL", str(int(arrival))),
                        unsafe_allow_javascript=True)  # fmt: skip


# With Google Sheets, step 4 is the Analyst too, so Finish keeps the page where step 3 put it:
# at the top, with "Your turn" and its chips below the screen. Once per finish, this moves the
# chat to its end, where they are, as it was before step 3 showed the top. It stops as soon as
# the visitor scrolls, presses a key or touches the screen.
END = "yp_tour_end"  # a finish waiting for the Analyst page
END_SCRIPT = """<script>
(() => {
  const arrival = ARRIVAL;
  if (window.ypTourEnd === arrival) return;
  window.ypTourEnd = arrival;
  let moved = false;
  const stop = () => { moved = true; };
  for (const type of ["wheel", "touchstart", "keydown"]) {
    window.addEventListener(type, stop, {once: true});
  }
  const place = () => {
    const turn = document.querySelector(".yp-your-turn");
    if (!turn) return false;
    if (moved) return true;
    for (let p = turn.parentElement; p; p = p.parentElement) {
      const y = getComputedStyle(p).overflowY;
      if ((y === "auto" || y === "scroll") && p.scrollHeight > p.clientHeight) {
        p.scrollTop = p.scrollHeight;
        return true;
      }
    }
    turn.scrollIntoView({block: "center"});
    return true;
  };
  const start = Date.now();
  const wait = () => {
    if (place()) { for (const ms of [150, 400, 900, 1600]) setTimeout(place, ms); return; }
    if (Date.now() - start < 20000) setTimeout(wait, 100);
  };
  wait();
})();
</script>"""


def show_end() -> None:
    """On the Analyst page, once per finish: the script above."""
    finished = st.session_state.pop(END, None)
    if finished and st.session_state.get(YOUR_TURN):
        st.sidebar.html(END_SCRIPT.replace("ARRIVAL", str(int(finished))),
                        unsafe_allow_javascript=True)  # fmt: skip


WHAT = "Yupana is an AI analyst for purchasing and supplier data."
WELCOME_LINE = (
    "Ask a question in plain English. It checks the data first, finds which builds are at risk, "
    "and shows where every number comes from."
)
WELCOME_DONE = "yp_banner_done"  # hidden, acted on, or left behind: not again in this session
WELCOME_SHOWN = "yp_welcome_shown"


def note_first_link() -> None:
    """Remember whether the session's first link carried ?tour=, before anything changes it."""
    st.session_state.setdefault("yp_first_link_tour", "tour" in st.query_params)


def welcome() -> bool:
    """Data health on a plain first link: what Yupana is, and the two ways in. It sits in the page
    above the title, shows once per session, and never with ?tour= or while a tour runs. Says
    whether it showed."""
    state = st.session_state
    if state.get("yp_first_link_tour") or state.get(WELCOME_DONE) or current():
        return False
    state[WELCOME_SHOWN] = True
    day = text.day(data.load(queries.health_card)["as_of"])
    with st.container(key="yp_welcome", gap="small"):
        with st.container(key="yp_welcome_top", horizontal=True, vertical_alignment="top",
                          gap="small"):  # fmt: skip
            small = f"Demo company · synthetic SAP data · as of {day}"
            st.html(brand.welcome(WHAT, WELCOME_LINE, small), width="stretch")
            if st.button("Hide", key="welcome_hide", type="tertiary", icon=":material/close:",
                         help="Hide this card for this visit"):  # fmt: skip
                state[WELCOME_DONE] = True
                st.rerun()
        with st.container(horizontal=True, gap="small"):
            if st.button(f"Take the {SECONDS} second tour", key="welcome_tour", type="primary",
                         icon=":material/arrow_forward:", icon_position="right"):  # fmt: skip
                go(1)
            if st.button("Ask a question", key="welcome_ask", icon=":material/chat:"):
                state[WELCOME_DONE] = True
                st.switch_page("views/analyst.py")  # an empty chat opens on its question chips
    return True


def welcome_left(page_title: str) -> None:
    """Once the visitor has seen the card and moved to another page, it does not come back."""
    if st.session_state.get(WELCOME_SHOWN) and page_title != "Data health":
        st.session_state[WELCOME_DONE] = True


def from_url() -> None:
    """?tour=1 starts the tour once per session."""
    if st.query_params.get("tour") == "1" and not st.session_state.get("tour_url_read"):
        st.session_state["tour_url_read"] = True
        go(1)


def sidebar_button(page_title: str) -> None:
    """Starts the tour, or resumes it when the visitor left the page of the current step."""
    number = current()
    away = number and steps(facts())[number - 1].page != page_title
    label = "Resume the tour" if away else f"Take the {SECONDS} second tour"
    if st.sidebar.button(label, key="tour_start", icon=":material/play_arrow:", width="stretch"):
        go(number if away else 1)


def card(page_title: str) -> None:
    """The step's card at the top of its page, and the ring on the page's analyst sentence."""
    number = current()
    if not number:
        return
    f = facts()
    all_steps = steps(f)
    step = all_steps[number - 1]
    if step.page != page_title:
        # The visitor left the tour's page: the sidebar button resumes it, and reopens the drawer.
        # Until then the same drawer opened from here is the visitor's own, with no tour step.
        st.session_state.pop(DRAWER, None)
        return
    st.html(brand.tour_ring(answer_index(st.session_state.get("chat", []))))
    with st.container(key="yp_tour", gap="small"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html(brand.steps(number, tour=True), width="stretch")
            if st.button("Skip tour", key="tour_skip", type="tertiary"):
                end()
                st.rerun()
        st.html(brand.tour_text(step.headline, step.body, step.intro))
        with st.container(horizontal=True, vertical_alignment="center"):
            day = text.day(data.load(queries.health_card)["as_of"])
            st.html(brand.as_of(day, f"about {SECONDS} seconds in total"), width="stretch")
            if st.button("Back", key="tour_back", disabled=number == 1):
                go(number - 1, f)
            if step.name == "Hand off" and not f["sheets_missing"]:
                if st.button("Send to Sheets", key="tour_send", icon=":material/table_view:"):
                    sheets.send_workbook(data.connection())
            _real_workbook(step, f, "tour_workbook")
            if st.button(step.next_label, key="tour_next", type="primary",
                         icon=":material/arrow_forward:", icon_position="right"):  # fmt: skip
                if number == len(all_steps):
                    finish()
                go(number + 1, f)

"""Yupana: uv run streamlit run app.py"""

import streamlit as st

from ui import fresh


@st.cache_resource(show_spinner=False)
def _loaded() -> dict:
    """One per server process: the code its modules were loaded from (ui/fresh.py)."""
    return {}


fresh.drop_stale(_loaded(), fresh.stamp(), fresh.started())  # before any other import of ours

from ui import brand, data, jump, keys, queries, reset, text, tour  # noqa: E402
from ui.data import ensure_data  # noqa: E402

st.set_page_config(
    page_title="Yupana", page_icon=str(brand.ICON), layout="wide", initial_sidebar_state=248
)
st.html(brand.style())
st.logo(str(brand.LOGO), icon_image=str(brand.MARK), size="large")
ensure_data()

# The demo flow in order. The counter icons number its steps in the sidebar: Check, Find and
# Explain are pages 1 to 3, and step 4, Hand off, is a button on them (the step strip says "of 4").
# The other two pages sit under "More", so the sidebar does not count five steps.
PAGES = [
    ("views/data_health.py", "Data health", "", "Can we trust the data?"),
    ("views/supply_risk.py", "Supply risk", "supply-risk", "What breaks next month?"),
    ("views/analyst.py", "Analyst", "analyst", "Ask in plain English"),
    ("views/spend.py", "Spend and savings", "spend", "Where does the money go?"),
    ("views/suppliers.py", "Suppliers", "suppliers", "Who to call first?"),
]
STEP_PAGES = 3
MORE_ICONS = {"Spend and savings": ":material/payments:", "Suppliers": ":material/handshake:"}


def _page(number: int, path: str, title: str, url: str, purpose: str) -> st.Page:
    """A sidebar link, with its purpose as a hover tip. While the tour runs the links have none:
    a tip draws above everything, and after Next on step 2 the mouse rests on "Spend and savings",
    whose tip covered step 3's Next."""
    icon = f":material/counter_{number}:" if number <= STEP_PAGES else MORE_ICONS[title]
    tip = None if "tour" in st.session_state else purpose
    return st.Page(path, title=title, icon=icon, url_path=url or None, help=tip,
                   default=number == 1)  # fmt: skip


pages = [_page(number, *entry) for number, entry in enumerate(PAGES, start=1)]
page = st.navigation({"Demo flow": pages[:STEP_PAGES], "More": pages[STEP_PAGES:]})
tour.note_first_link()
tour.welcome_left(page.title)
tour.from_url()
jump.sidebar()
tour.sidebar_button(page.title)
card = data.load(queries.health_card)
st.sidebar.html(brand.health_card(card["score"], text.day(card["as_of"])))
reset.sidebar_button()
keys.install()
tour.install()
st.session_state["yp_page_path"] = (page.url_path, {url for _, _, url, _ in PAGES if url})
tour.card(page.title)
tour.done_toast()
page.run()

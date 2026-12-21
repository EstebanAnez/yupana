"""Yupana: uv run streamlit run app.py"""

import streamlit as st

from ui.data import ensure_data

st.set_page_config(page_title="Yupana", page_icon="🧮", layout="wide", initial_sidebar_state=200)
# Dense tables need the room: less empty space around the page than Streamlit's default.
st.html("<style>.stMainBlockContainer {padding: 2.5rem 1rem 3rem}</style>")
ensure_data()

st.navigation(
    [
        st.Page(
            "views/data_health.py",
            title="Data health",
            icon=":material/fact_check:",
            help="Can we trust the data?",
            default=True,
        ),
        st.Page(
            "views/supply_risk.py",
            title="Supply risk",
            icon=":material/warning:",
            url_path="supply-risk",
            help="What will break next month, and why?",
        ),
        st.Page(
            "views/analyst.py",
            title="Analyst",
            icon=":material/chat:",
            url_path="analyst",
            help="Ask a question in plain English",
        ),
        st.Page(
            "views/spend.py",
            title="Spend and savings",
            icon=":material/payments:",
            url_path="spend",
            help="Where does the money go?",
        ),
        st.Page(
            "views/suppliers.py",
            title="Suppliers",
            icon=":material/handshake:",
            url_path="suppliers",
            help="Who should we talk to first?",
        ),
    ]
).run()

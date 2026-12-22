"""Share the view (docs/POLISH.md 5.5): the address of this page with its filters and scenario."""

from urllib.parse import urlencode, urlsplit

import streamlit as st

LEFT_OUT = {"tour"}  # a shared link opens the view, not the tour


def link(address: str, page_path: str, params: dict[str, list[str]], pages: set[str]) -> str:
    """`address` is the browser's address without its query, `page_path` this page's url_path
    ("" for the first page), `params` every query parameter with all its values, and `pages` the
    url_paths of all pages, so the page the browser opened first is replaced by this one."""
    parts = urlsplit(address)
    segments = [s for s in parts.path.split("/") if s]
    if segments and segments[-1] in pages:
        segments = segments[:-1]
    path = "/".join([*segments, page_path])
    kept = [(key, value) for key, values in params.items() if key not in LEFT_OUT
            for value in values]  # fmt: skip
    query = f"?{urlencode(kept)}" if kept else ""
    origin = f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""  # no browser: relative
    return f"{origin}/{path}{query}"


def current() -> str:
    params = {key: st.query_params.get_all(key) for key in st.query_params}
    page, pages = st.session_state.get("yp_page_path", ("", set()))
    return link(st.context.url or "", page, params, pages)


def popover() -> None:
    with st.popover("Share", type="tertiary", icon=":material/link:"):
        st.markdown("**Share this exact view**")
        st.code(current(), language=None, wrap_lines=True)
        st.caption("Copy it with the icon at the top right. The link opens with these filters"
                   + (" and this scenario." if "scenario" in st.query_params else "."))  # fmt: skip

"""Keyboard (docs/POLISH.md 6): "/" focuses Jump to anything; "g h", "g r" and "g a" open Data
health, Supply risk and Analyst. Esc already closes Streamlit's drawer.

One fixed script with no user input in it. It ignores keys typed into any field, and installs its
listener once per browser tab, however often the app reruns.
"""

import json

import streamlit as st

PAGES = {"h": "Data health", "r": "Supply risk", "a": "Analyst"}

SCRIPT = """<script>
(() => {
  if (window.ypKeys) return;
  window.ypKeys = true;
  const pages = %s;
  let g = 0;
  const typing = (t) => t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || typing(e.target)) return;
    if (e.key === "/") {
      const box = document.querySelector(".st-key-jump input");
      if (box) { e.preventDefault(); box.focus(); }
      return;
    }
    if (e.key === "g") { g = Date.now(); return; }
    const label = pages[e.key];
    if (label && Date.now() - g < 1200) {
      g = 0;
      const nav = document.querySelectorAll('[data-testid="stSidebarNav"] a');
      const link = [...nav].find((a) => a.textContent.includes(label));
      if (link) { e.preventDefault(); link.click(); }
    }
  });
})();
</script>"""


def install() -> None:
    st.sidebar.html(SCRIPT % json.dumps(PAGES), unsafe_allow_javascript=True)

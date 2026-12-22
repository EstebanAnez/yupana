"""Keyboard shortcuts (docs/POLISH.md 6): one fixed script, installed once, quiet while typing."""

import ast
from pathlib import Path

from ui import keys

ROOT = Path(__file__).resolve().parent.parent


def test_the_shortcut_pages_are_pages_of_the_app():
    tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
    pages = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "PAGES")
    titles = {entry.elts[1].value for entry in pages.value.elts}
    assert set(keys.PAGES.values()) <= titles


def test_the_script_is_fixed_installs_once_and_ignores_typing():
    script = keys.SCRIPT % "{}"
    assert "window.ypKeys" in script and "if (window.ypKeys) return;" in script
    assert "INPUT|TEXTAREA|SELECT" in script and "isContentEditable" in script
    assert "e.ctrlKey || e.metaKey || e.altKey" in script
    assert ".st-key-jump input" in script  # "/" focuses Jump to anything
    assert script.count("%") == 0  # the only placeholder is the page names, from code

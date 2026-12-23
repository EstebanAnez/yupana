"""Fresh code after a deploy, before anything else in app.py.

Community Cloud pulls a push into the running server. The page scripts are read again from disk,
but modules the app imported stay loaded as they were, unless a visitor's session saw the files
change (Streamlit then drops them). After an idle pull the new pages ran on old modules, and Data
health stopped on a KeyError. So each run compares a stamp of the code with the one the server's
modules were loaded at, and when they differ it drops the project's modules, as Streamlit does,
so the page imports them again.
"""

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("ai", "data", "engine", "sheets", "ui", "views")


def files(root: Path = ROOT) -> list[Path]:
    found = [path for name in PACKAGES for path in (root / name).rglob("*.py")]
    return sorted([*found, root / "data" / "metrics.yaml"])


def stamp(root: Path = ROOT) -> tuple:
    """The code as it is on disk: each file with its modified time."""
    return tuple((str(p), p.stat().st_mtime_ns) for p in files(root) if p.exists())


def newest(code: tuple) -> float:
    return max((mtime for _, mtime in code), default=0) / 1e9


def started() -> float | None:
    """When this server process started, on Linux (Community Cloud); None elsewhere."""
    try:
        ticks = int(Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19])
        boot = next(
            int(line.split()[1])
            for line in Path("/proc/stat").read_text().splitlines()
            if line.startswith("btime")
        )
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration, AttributeError):
        return None


def drop_stale(
    seen: dict, code: tuple, began: float | None, modules: dict = sys.modules
) -> list[str]:
    """Drop the project's modules when the code changed since they were loaded. `seen` lives as
    long as the server process. On its first run the process drops them only if the code is
    newer than the process itself; a test run, whose code is older, keeps its modules."""
    first = "code" not in seen
    changed = newest(code) > began if first and began else not first and seen["code"] != code
    seen["code"] = code
    if not changed:
        return []
    names = [name for name in modules if name.split(".")[0] in PACKAGES]
    for name in names:
        modules.pop(name, None)
    seen["dropped_at"] = time.time()
    return names

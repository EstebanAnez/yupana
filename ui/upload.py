"""Data health on an uploaded file: the same cards and fix list as for the demo data.

Nothing here is cached or kept in session state: each check runs on the file in memory and is
gone when the page reruns. The file never reaches a language model.
"""

import pandas as pd

from engine import quality, upload
from ui import queries


def check(lines: pd.DataFrame) -> dict:
    """Score, spend at stake, the four checks and the fix list for the uploaded PO lines."""
    con = upload.connect(lines)
    try:
        checks = quality.run_all_checks(con)
        score, stake = quality.data_health_score(con), quality.spend_at_stake(con)
        golden = dict(con.execute("SELECT LIFNR, golden_LIFNR FROM dq_vendor_map").fetchall())
        as_of = con.execute("SELECT as_of()").fetchall()[0][0]
    finally:
        con.close()
    rows = []
    for name, result in checks.items():
        for row in result.rows.itertuples():
            issue, fix = queries._issue(name, row)
            is_vendor = name == "duplicate_vendor"
            rows.append(
                {
                    "check": name,
                    "record": f"Supplier {row.LIFNR}"
                    if is_vendor
                    else f"{row.EBELN} / {row.EBELP}",
                    "vendor_name": row.NAME1,
                    "LIFNR": golden[row.LIFNR],
                    "issue": issue,
                    "fix": fix,
                    "spend": float(row.spend),
                }
            )
    fixes = pd.DataFrame(rows, columns=["check", "record", "vendor_name", "LIFNR", "issue",
                                        "fix", "spend"])  # fmt: skip
    return {
        "as_of": as_of,
        "lines": len(lines),
        "score": score,
        "stake": stake,
        "checks": {
            name: {
                "count": c.count,
                "spend_at_stake": c.spend_at_stake,
                "expected_spend": c.expected_spend,
            }
            for name, c in checks.items()
        },
        "fixes": fixes.sort_values(["spend", "record"], ascending=[False, True], ignore_index=True),
    }

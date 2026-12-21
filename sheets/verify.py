"""Read the Check tab back and fail if any comparison is not TRUE: uv run python -m sheets.verify"""

import sys

from sheets.client import connect, settings
from sheets.export import open_workbook

FIRST_ROW = 4  # rows above are the summary and the header


def problems(rows: list[list[str]]) -> list[str]:
    """Every check whose Match cell is not TRUE, with both numbers. Empty when all match."""
    found = []
    for row in rows[FIRST_ROW - 1 :]:
        row = row + [""] * (4 - len(row))
        if row[0] and row[3].strip().upper() != "TRUE":
            found.append(f"{row[0]}: sheet {row[1] or '(empty)'}, engine {row[2] or '(empty)'}")
    if len(rows) < FIRST_ROW:
        found.append("The Check tab has no comparisons. Run: uv run python -m sheets.export")
    return found


def compared(rows: list[list[str]]) -> int:
    """How many totals the Check tab compares."""
    return sum(1 for row in rows[FIRST_ROW - 1 :] if row and row[0])


def tally(book) -> tuple[int, int]:
    """(totals that match the app, totals compared), read back from the Check tab."""
    tabs = {ws.title: ws for ws in book.worksheets()}
    if "Check" not in tabs:
        return 0, 0
    rows = tabs["Check"].get_all_values()
    total = compared(rows)
    return max(0, total - len(problems(rows))), total


def verify(book) -> list[str]:
    tabs = {ws.title: ws for ws in book.worksheets()}
    if "Check" not in tabs:
        return ["The workbook has no Check tab. Run: uv run python -m sheets.export"]
    return problems(tabs["Check"].get_all_values())


def main() -> None:
    found = settings()
    if not found.spreadsheet_id:
        sys.exit("Set SHEETS_SPREADSHEET_ID to the workbook to check. See docs/SHEETS_SETUP.md.")
    book = open_workbook(connect(), found.spreadsheet_id)
    wrong = verify(book)
    for line in wrong:
        print(f"FALSE  {line}")
    if wrong:
        sys.exit(f"{len(wrong)} checks do not match the engine.")
    print("All checks match the engine.")


if __name__ == "__main__":
    main()

"""Check your own export: an uploaded CSV of PO lines gets the four Data health checks."""

import re
from pathlib import Path

import pandas as pd
import pytest

from engine import quality, upload
from ui import upload as page_upload

ROOT = Path(__file__).resolve().parent.parent


def _csv(frame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8")


def test_the_template_has_the_columns_and_20_lines_with_one_problem_of_each_kind():
    frame = upload.template()
    assert list(frame.columns) == list(upload.COLUMNS) and len(frame) == 20
    assert {table for table, _ in upload.COLUMNS.values()} == {"EKKO", "EKPO", "LFA1", "EKET",
                                                                "EKBE"}  # fmt: skip
    checked = page_upload.check(upload.read(upload.template_csv()))
    counts = {name: c["count"] for name, c in checked["checks"].items()}
    assert counts == {"duplicate_vendor": 2, "price_unit_error": 1, "gr_before_po": 1,
                      "missing_schedule_line": 1}  # fmt: skip
    assert checked["score"]["flagged_lines"] == 5 and checked["score"]["total_lines"] == 20
    assert checked["score"]["score"] == pytest.approx(0.75)


def test_a_good_file_gets_the_same_fix_list_as_the_demo_data():
    checked = page_upload.check(upload.read(upload.template_csv()))
    fixes = checked["fixes"]
    assert len(fixes) == 5 and fixes["spend"].is_monotonic_decreasing
    price = fixes[fixes["check"] == "price_unit_error"].iloc[0]
    assert price["record"] == "4500100010 / 10" and price["fix"] == "Price unit to 100"
    early = fixes[fixes["check"] == "gr_before_po"].iloc[0]
    assert early["issue"] == "Received 3 days early"
    copy = fixes[fixes["record"] == "Supplier 300105"].iloc[0]
    assert copy["issue"] == "Same supplier as 300101" and copy["fix"] == "Merge into 300101"
    assert checked["stake"]["expected_spend"] < checked["stake"]["spend_at_stake"]


def test_a_clean_file_has_nothing_to_fix():
    frame = upload.template()
    frame = frame[~frame["EBELN"].isin(["4500100007", "4500100010", "4500100011", "4500100009"])]
    checked = page_upload.check(upload.read(_csv(frame)))
    assert checked["score"]["score"] == 1 and checked["fixes"].empty
    assert all(c["count"] == 0 for c in checked["checks"].values())


def test_column_names_are_read_in_any_case_and_extra_columns_are_ignored():
    frame = upload.template().rename(columns=str.lower).assign(note="extra")
    assert len(upload.read(_csv(frame))) == 20


@pytest.mark.parametrize(
    ("data", "said"),
    [
        (b"", "The file is empty. Start from the template."),
        (b"   \n", "The file is empty. Start from the template."),
        (",".join(upload.COLUMNS).encode() + b"\n", "The file has the columns but no PO lines."),
        (b"EBELN,EBELP\n4500,10\n", "Missing columns: BEDAT, BSTYP, LIFNR, NAME1, LAND1, ORT01, "
         "MATNR, MENGE, NETPR, PEINH, EINDT, BUDAT. The template has all of them."),
        (b"\x89PNG\r\n\x1a\n\x00\x00\xff\xfe", "This is not a CSV file Yupana can read."),
        (b"x" * (upload.MAX_BYTES + 1), "The file is 5.0 MB; the limit is 5 MB."),
    ],
)  # fmt: skip
def test_a_bad_or_empty_file_gets_one_plain_line(data, said):
    with pytest.raises(upload.UploadError) as raised:
        upload.read(data)
    assert str(raised.value).startswith(said)
    assert "\n" not in str(raised.value)


@pytest.mark.parametrize(
    ("column", "value", "said"),
    [
        ("NETPR", "12,50 EUR", "NETPR holds something that is not a number."),
        ("BEDAT", "20/12/2026", "BEDAT holds a date that is not like 2026-12-20."),
        ("LIFNR", "", "LIFNR is empty in 1 rows."),
        ("PEINH", "0", "PEINH must be above 0"),
    ],
)
def test_a_wrong_value_is_named(column, value, said):
    frame = upload.template().astype(str)  # as text, like a file
    frame.loc[3, column] = value
    with pytest.raises(upload.UploadError, match=re.escape(said)):
        upload.read(_csv(frame))


def test_a_repeated_po_line_is_refused():
    frame = upload.template()
    frame = pd.concat([frame, frame.iloc[[0]]])
    with pytest.raises(upload.UploadError, match="EBELN and EBELP repeat in 1 rows"):
        upload.read(_csv(frame))


def test_empty_promised_and_receipt_dates_are_allowed():
    lines = upload.read(upload.template_csv())
    assert lines["EINDT"].isna().sum() == 1 and lines["BUDAT"].isna().sum() == 3


def test_the_checks_are_the_same_sql_as_on_the_demo_data():
    con = upload.connect(upload.read(upload.template_csv()))
    names = {row[0] for row in con.execute("SELECT view_name FROM duckdb_views()").fetchall()}
    assert set(quality.view_sql()) <= names
    # the latest order date, so a receipt dated far ahead cannot empty the 12 months
    assert con.execute("SELECT as_of()").fetchall()[0][0].isoformat() == "2026-12-08"


def test_the_file_is_never_stored_logged_cached_or_sent_to_a_model():
    """It lives in memory for one check: no cache, no session state, no disk, no model, no log."""
    for path in ("engine/upload.py", "ui/upload.py"):
        source = (ROOT / path).read_text(encoding="utf-8")
        code = re.sub(r'""".*?"""', "", source, flags=re.S)
        for word in ("cache", "session_state", "open(", "to_csv(", "logging", "print(", "llm",
                     "from ai", "import ai", "write"):  # fmt: skip
            if word == "to_csv(" and path == "engine/upload.py":
                assert code.count("to_csv(") == 1, "only the template is written, to memory"
                continue
            assert word not in code, (path, word)
    assert 'duckdb.connect(":memory:")' in (ROOT / "engine/upload.py").read_text(encoding="utf-8")


# Cases found by the review: each crashed, gave a wrong result or settled a conflict silently.


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"NETPR": "1e400"}, "NETPR holds something that is not a number."),
        ({"MENGE": "-5"}, "MENGE must be above 0"),
        ({"EBELP": "99999999999"}, "EBELP is the item number"),
        ({"EBELP": "10.5"}, "EBELP is the item number"),
        ({"NAME1": "Another Name Ltd."}, "LIFNR 300102 has two different names or places"),
        ({"BEDAT": "2026-02-04"}, "EBELN 4500100002 has two different dates or suppliers"),
    ],
)
def test_a_value_that_would_crash_or_be_settled_silently_is_refused(change, said):
    frame = upload.template().astype(str)
    for column, value in change.items():
        frame.loc[3, column] = value  # row 3 is item 20 of order 4500100002, supplier 300102
    with pytest.raises(upload.UploadError, match=re.escape(said)):
        upload.read(_csv(frame))


def test_no_purchase_order_line_is_refused_and_a_lower_case_type_counts():
    frame = upload.template().astype(str)
    frame["BSTYP"] = "K"
    with pytest.raises(upload.UploadError, match="BSTYP is F on none of them"):
        upload.read(_csv(frame))
    frame["BSTYP"] = "f"
    assert page_upload.check(upload.read(_csv(frame)))["score"]["total_lines"] == 20


def test_a_receipt_dated_far_ahead_does_not_empty_the_12_months():
    frame = upload.template().astype(str)
    frame.loc[0, "BUDAT"] = "2099-01-01"
    checked = page_upload.check(upload.read(_csv(frame)))
    assert checked["score"]["total_lines"] == 20


def test_item_10_and_10_0_are_the_same_line():
    frame = upload.template().astype(str)
    frame.loc[1, "EBELP"] = "10.0"  # order 4500100001 has items 10 and 20
    with pytest.raises(upload.UploadError, match="EBELN and EBELP repeat in 1 rows"):
        upload.read(_csv(frame))


def test_a_column_given_twice_is_refused():
    frame = upload.template().assign(ebeln="x")
    with pytest.raises(upload.UploadError, match="Column EBELN appears twice"):
        upload.read(_csv(frame))


def test_semicolons_and_the_windows_encoding_excel_uses_are_read():
    frame = upload.template()
    frame.loc[0, "NAME1"] = "Vellicor Fasteners Ltd."
    semicolons = frame.to_csv(index=False, sep=";").encode("cp1252")
    assert len(upload.read(semicolons)) == 20
    accented = upload.template()
    accented["ORT01"] = accented["ORT01"].replace("Monterrey", "León")
    assert "León" in set(upload.read(accented.to_csv(index=False).encode("cp1252"))["ORT01"])


def test_a_usual_price_of_zero_gives_a_fix_line_not_a_crash():
    frame = upload.template()
    part = frame["MATNR"] == "FAST-0102"
    frame.loc[part, "NETPR"] = 0.0
    frame.loc[frame.index[part][0], "NETPR"] = 5.0
    fixes = page_upload.check(upload.read(_csv(frame)))["fixes"]
    assert "Check the price" in set(fixes["fix"])

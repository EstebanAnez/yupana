"""scripts/record_beats.py: the video's beats, in order, and the two that show Yupana saying no."""

import inspect

from ai import saved
from scripts import record_beats


def test_the_beats_in_the_video_order():
    assert list(record_beats.BEATS) == [
        "01_intro", "02_data_health", "03_supply_risk_drawer", "04_what_if", "05_analyst",
        "06_sheets", "07_architecture", "08_refusal", "09_clarify", "10_live_answer",
        "11_real_sheet",
    ]  # fmt: skip
    assert record_beats.VIEW == {"width": 1440, "height": 900}
    assert record_beats.CLIP == {"width": 2880, "height": 1800}, "twice the pixels, for zooming"
    # Without the flag Chromium sends 1440 x 900 frames and the clip is a quarter page on grey.
    assert record_beats.LAUNCH == ["--force-device-scale-factor=2"]
    assert "chromium.launch(args=LAUNCH)" in inspect.getsource(record_beats.main)


def test_the_beats_that_say_no_type_the_questions_with_saved_replies():
    """Each types a question that has a saved reply, so the clip needs no model and no key."""
    for name, kind in (("08_refusal", "refuse"), ("09_clarify", "clarify")):
        source = inspect.getsource(record_beats.BEATS[name])
        typed = next(q for q in saved.SAYS_NO if f'"{q}"' in source)
        assert saved.SAYS_NO[typed] == kind
        assert saved.load()[typed]["plan"]["action"] == kind


def test_the_live_beats_run_only_when_named_and_print_no_link():
    """10_live_answer makes a real model call and 11_real_sheet opens the real workbook."""
    assert record_beats.LIVE == ("10_live_answer", "11_real_sheet")
    main = inspect.getsource(record_beats.main)
    assert "[n for n in BEATS if n not in LIVE]" in main
    sheet = inspect.getsource(record_beats.real_sheet)
    assert 'settings.get("SHEETS_VIEW_URL")' in sheet
    assert "print(" not in sheet, "the link is never printed"


def test_the_live_question_is_typed_and_has_no_saved_answer():
    """A saved question replays with no model call, so the live beat must not type one."""
    assert record_beats.LIVE_QUESTION not in saved.load()
    assert "press_sequentially(LIVE_QUESTION" in inspect.getsource(record_beats.live_answer)

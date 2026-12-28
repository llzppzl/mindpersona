"""A user who goes back to an earlier preference gets it.

Where two saved adjustments disagree, the persona says to follow the newer one. Saving the older one
again changed nothing ("already saved"), so the one the user had just given up was still followed.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server
from mcp_server import ALREADY_SAVED, SAVED_AS_NEWEST, append_to_customized, list_adjustments

HEADER = "## Your personal adjustments\n\n"


@pytest.fixture
def path(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path)
    return tmp_path / "customized-intj.md"


def listed():
    """The saved adjustments in order, without their number and date"""
    return [re.sub(r"^\d+\. (\[[^\]]*\] )?", "", line) for line in list_adjustments("intj")[1].splitlines()[1:]]


def test_going_back_to_an_earlier_preference_makes_it_the_newest(path):
    assert append_to_customized("intj", "Keep answers short") == (True, "Feedback saved")
    assert append_to_customized("intj", "Give long answers") == (True, "Feedback saved")
    assert append_to_customized("intj", "keep answers short.") == (True, SAVED_AS_NEWEST)
    assert listed() == ["Give long answers", "keep answers short."]


def test_the_newest_adjustment_saved_again_changes_nothing(path):
    append_to_customized("intj", "Give long answers")
    append_to_customized("intj", "Keep answers short")
    before = path.read_bytes()
    assert append_to_customized("intj", "Keep answers short") == (True, ALREADY_SAVED)
    assert path.read_bytes() == before


def test_an_old_date_is_replaced_and_the_rest_of_the_file_is_kept(path):
    path.write_text("# INTJ\n\n" + HEADER + "- [2026-01-01 10:00] Keep answers\n  short\n"
                    "- [2026-02-01 10:00] Give long answers\n\n### Code reviews\n\n- Use tables\n\n"
                    "## Notes\n\nMine.\n", encoding="utf-8")
    assert append_to_customized("intj", "Keep answers short") == (True, SAVED_AS_NEWEST)
    text = path.read_text(encoding="utf-8")
    assert "2026-01-01" not in text
    assert text.startswith("# INTJ\n\n" + HEADER + "- [2026-02-01 10:00] Give long answers\n- [")
    assert text.endswith("] Keep answers short\n\n### Code reviews\n\n- Use tables\n\n## Notes\n\nMine.\n")


def test_a_later_date_counts_even_on_a_higher_line(path):
    # The second heading is from an older version: what is under the first one can be newer
    path.write_text(HEADER + "- [2026-02-01 10:00] Give long answers\n\n"
                    + HEADER + "- [2026-01-01 10:00] Keep answers short\n", encoding="utf-8")
    assert append_to_customized("intj", "Give long answers") == (True, ALREADY_SAVED)
    assert append_to_customized("intj", "Keep answers short") == (True, SAVED_AS_NEWEST)
    assert listed() == ["Give long answers", "Keep answers short"]


def test_an_adjustment_in_a_group_does_not_count_as_newer(path):
    # It applies only there, and new entries always go above the groups
    text = HEADER + "- Keep answers short\n\n### Code reviews\n\n- Give long answers\n"
    path.write_text(text, encoding="utf-8")
    assert append_to_customized("intj", "Keep answers short") == (True, ALREADY_SAVED)
    assert path.read_text(encoding="utf-8") == text


def test_the_model_is_told_to_save_it_again():
    # "Don't save something the persona above already says" covered the older adjustment too
    dont_save = mcp_server.TRIGGER_INSTRUCTION.split("Don't save:")[1]
    assert "do save an adjustment again when the user goes back to it" in dont_save

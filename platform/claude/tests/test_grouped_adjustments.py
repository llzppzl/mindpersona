"""Adjustments that the user grouped under "### ..." headings are loaded, listed and kept.

The saved adjustments are plain text that users edit by hand. Before, any line starting with "#"
ended the section, so everything under a "### Formatting" heading was in the file but never loaded
into the persona, never listed and could not be removed.
"""
import asyncio
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server
from mcp_server import append_to_customized, list_adjustments, remove_adjustment

GROUPED = """# INTJ - your personal version

## Your personal adjustments

- [2026-10-01 10:00] Lead with the conclusion

### Formatting
- Use tables for comparisons
- No emojis

## Notes for myself

Not an adjustment.
"""


@pytest.fixture
def memory(monkeypatch):
    folder = Path(tempfile.mkdtemp())
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", folder)
    (folder / "customized-intj.md").write_text(GROUPED, encoding="utf-8")
    yield folder
    shutil.rmtree(folder)


def persona():
    return asyncio.run(mcp_server.get_prompt("mbti-intj")).messages[0].content.text


def saved(memory):
    return (memory / "customized-intj.md").read_text(encoding="utf-8")


def test_grouped_adjustments_are_loaded_with_their_heading(memory):
    text = persona()
    assert "Lead with the conclusion" in text
    assert "### Formatting\n- Use tables for comparisons\n- No emojis" in text
    # A level-2 heading still ends the section
    assert "Not an adjustment" not in text


def test_grouped_adjustments_are_listed_without_the_heading(memory):
    listed = list_adjustments("intj")[1]
    assert listed.splitlines()[1:] == ["1. [2026-10-01 10:00] Lead with the conclusion",
                                       "2. Use tables for comparisons", "3. No emojis"]


def test_a_grouped_adjustment_can_be_removed(memory):
    ok, message = remove_adjustment("intj", 3)
    assert ok and "Removed: No emojis" in message
    assert "No emojis" not in saved(memory)
    assert "### Formatting\n- Use tables for comparisons\n" in saved(memory)


def test_group_headings_left_after_removing_every_entry_are_not_loaded(memory):
    # Removing the last entry of a group leaves its heading. Before, that heading alone was loaded
    # as the user's adjustments, with the note to follow them over the persona, while
    # list_adjustments said there were none
    for _ in range(3):
        assert remove_adjustment("intj", 1)[0]
    assert "### Formatting" in saved(memory)
    assert list_adjustments("intj")[1] == "No saved adjustments for INTJ."
    text = persona()
    assert mcp_server.PERSONAL_ADJUSTMENTS_HEADER not in text
    assert "### Formatting" not in text
    assert mcp_server.ADJUSTMENTS_FIRST.strip() not in text


def test_a_new_adjustment_goes_before_the_groups(memory):
    assert append_to_customized("intj", "Be brief")[0]
    text = saved(memory)
    assert text.index("Be brief") < text.index("### Formatting")
    assert text.index("Lead with the conclusion") < text.index("Be brief")


def test_a_line_starting_with_a_hashtag_is_an_adjustment_not_a_heading(memory):
    # "#nofluff" has no space after "#", so Markdown and the loaded persona treat it as text
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n#nofluff always\n- [2026-10-01 10:00] Be brief\n", encoding="utf-8")
    assert "#nofluff always" in persona()
    assert list_adjustments("intj")[1].splitlines()[1:] == ["1. #nofluff always", "2. [2026-10-01 10:00] Be brief"]
    assert append_to_customized("intj", "Use tables")[0]
    assert saved(memory).index("Be brief") < saved(memory).index("Use tables")
    ok, message = remove_adjustment("intj", 1)
    assert ok and "Removed: #nofluff always" in message
    assert "#nofluff" not in saved(memory)


def test_a_new_adjustment_with_only_groups_goes_under_the_heading(memory):
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n### Tone\n- Be gentle\n", encoding="utf-8")
    assert append_to_customized("intj", "Be brief")[0]
    lines = saved(memory).splitlines()
    assert lines[2].endswith("Be brief")
    assert lines[3] == "### Tone"
    assert "Be gentle" in persona()


@pytest.mark.parametrize("heading", ["## Your Personal Adjustments", "##  your personal adjustments ##",
                                     "## YOUR PERSONAL ADJUSTMENTS  "])
def test_a_heading_written_by_hand_in_another_case_is_found(memory, heading):
    # Before: nothing under it was loaded or listed, and a save added a second heading
    (memory / "customized-intj.md").write_text(f"{heading}\n\n- No emojis\n", encoding="utf-8")
    assert "- No emojis" in persona()
    assert list_adjustments("intj") == (True, "Saved adjustments for INTJ:\n1. No emojis")
    assert append_to_customized("intj", "Be brief")[0]
    text = saved(memory)
    assert text.casefold().count("your personal adjustments") == 1
    assert text.index("No emojis") < text.index("Be brief")


def test_the_same_words_in_a_group_do_not_stop_a_save_for_every_answer(memory):
    # "Use tables" under "### Code reviews" applies only there, but a later "Use tables" for every
    # answer was reported as already saved, so the other answers never got it
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- No emojis\n\n### Code reviews\n\n- Use tables\n", encoding="utf-8")
    assert append_to_customized("intj", "Use tables") == (True, "Feedback saved")
    text = saved(memory)
    assert text.count("Use tables") == 2
    assert text.index("Use tables") < text.index("### Code reviews")
    # Saved for every answer now, so it is not added a third time
    assert append_to_customized("intj", "use tables.")[1].startswith("This adjustment was already saved")
    assert saved(memory) == text


def test_an_adjustment_in_a_second_section_is_not_saved_again(memory):
    # Older versions could write a second adjustments heading; its ungrouped entries still count
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- One\n\n### Tone\n\n- Be gentle\n\n"
        "## Your personal adjustments\n\n- Use tables\n", encoding="utf-8")
    assert append_to_customized("intj", "Use tables")[1].startswith("This adjustment was already saved")

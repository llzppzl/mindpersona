"""Listing and removing saved adjustments"""
import asyncio
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server
from mcp_server import append_to_customized, list_adjustments, remove_adjustment


@pytest.fixture
def memory(monkeypatch):
    folder = Path(tempfile.mkdtemp())
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", folder)
    yield folder
    shutil.rmtree(folder)


def test_list_numbers_the_saved_adjustments(memory):
    append_to_customized("intj", "Lead with the conclusion")
    append_to_customized("intj", "Use tables for comparisons")
    ok, text = list_adjustments("INTJ")
    assert ok
    lines = text.splitlines()
    assert lines[0] == "Saved adjustments for INTJ:"
    assert lines[1].startswith("1. [") and lines[1].endswith("] Lead with the conclusion")
    assert lines[2].startswith("2. [") and lines[2].endswith("] Use tables for comparisons")


def test_nothing_saved(memory):
    assert list_adjustments("estj") == (True, "No saved adjustments for ESTJ.")
    ok, text = remove_adjustment("estj", 1)
    assert not ok and "No saved adjustments" in text


def test_remove_deletes_only_that_one_and_the_persona_stops_loading_it(memory):
    for summary in ["first", "second", "third"]:
        append_to_customized("intj", summary)
    ok, text = remove_adjustment("intj", 2)
    assert ok
    assert text.startswith("Removed: [") and "] second" in text.splitlines()[0]
    content = (memory / "customized-intj.md").read_text(encoding="utf-8")
    assert "first" in content and "third" in content and "second" not in content

    prompt = asyncio.run(mcp_server.get_prompt("mbti-intj")).messages[0].content.text
    assert "] first" in prompt and "] third" in prompt and "] second" not in prompt


def test_remove_tells_the_model_to_stop_following_it_now(memory):
    # The persona text loaded earlier in the conversation still lists the removed adjustment, and
    # the reply only said it was removed, so the model kept following it for the rest of the session
    append_to_customized("intj", "Use tables for everything")
    persona = asyncio.run(mcp_server.persona_text("intj"))
    assert "Use tables for everything" in persona
    ok, text = remove_adjustment("intj", 1)
    assert ok
    assert text.endswith(mcp_server.STOP_FOLLOWING)
    assert "stop following it from now on" in text and "earlier in this conversation" in text


def test_bad_numbers_change_nothing(memory):
    append_to_customized("intj", "only one")
    before = (memory / "customized-intj.md").read_text(encoding="utf-8")
    for bad in (0, 2, "x", None):
        ok, _ = remove_adjustment("intj", bad)
        assert not ok
    assert (memory / "customized-intj.md").read_text(encoding="utf-8") == before


def test_unknown_type(memory):
    ok, text = list_adjustments("abcd")
    assert not ok and "Valid types" in text


def test_old_format_files_can_be_listed_and_edited(memory):
    legacy = "## 你的私人调整"
    (memory / "customized-intj.md").write_text(f"# INTJ\n\n{legacy}\n\n- [2026-04-15 12:34] Be brief\n- [2026-04-16 09:00] No emoji\n",
                                               encoding="utf-8")
    assert "1. [2026-04-15 12:34] Be brief" in list_adjustments("intj")[1]
    assert remove_adjustment("intj", 1)[0]
    assert "1. [2026-04-16 09:00] No emoji" in list_adjustments("intj")[1]


def test_lines_written_by_hand_are_listed_and_can_be_removed(memory):
    # Everything under the heading is loaded into the persona, so the list must show all of it,
    # however it was written; the template's comments are not adjustments
    file = memory / "customized-intj.md"
    file.write_text("# INTJ\n\n## Your personal adjustments\n\n<!-- my notes\n- not an entry -->\n"
                    "* No emojis\nAnswer in British English\n- [2026-04-15 12:34] Be brief\n\n"
                    "<!-- Format: - [time] feedback -->\n", encoding="utf-8")
    loaded = mcp_server.extract_adjustments(file.read_text(encoding="utf-8"))
    assert "No emojis" in loaded and "British English" in loaded and "not an entry" not in loaded

    ok, text = list_adjustments("intj")
    assert ok
    assert text.splitlines()[1:] == ["1. No emojis", "2. Answer in British English", "3. [2026-04-15 12:34] Be brief"]

    ok, text = remove_adjustment("intj", 1)
    assert ok and text.startswith("Removed: No emojis")
    assert "No emojis" not in mcp_server.extract_adjustments(file.read_text(encoding="utf-8"))
    assert "<!-- my notes" in file.read_text(encoding="utf-8")


def test_text_after_a_comment_on_the_same_line_does_not_hide_later_adjustments(memory):
    # Before, the comment ran on to the template's closing "-->", so "No emojis" and every line in
    # between were neither loaded nor listed, though they are in the file
    file = memory / "customized-intj.md"
    file.write_text("# INTJ\n\n## Your personal adjustments\n\n<!-- tmp --> Use tables\n"
                    "- [2026-04-15 12:34] No emojis\n<!-- a --> <!-- b -->\n- Be brief\n\n"
                    "<!-- Format: - [time] feedback -->\n", encoding="utf-8")
    loaded = mcp_server.extract_adjustments(file.read_text(encoding="utf-8"))
    assert "No emojis" in loaded and "Be brief" in loaded and "Use tables" in loaded
    assert "<!-- a -->" not in loaded and "Format" not in loaded

    ok, text = list_adjustments("intj")
    assert ok
    assert text.splitlines()[1:] == ["1. <!-- tmp --> Use tables", "2. [2026-04-15 12:34] No emojis",
                                     "3. Be brief"]


def test_a_section_turned_off_with_a_comment_is_not_loaded_listed_or_saved_into(memory):
    # Before, the heading inside the comment was taken for the adjustments heading: "Old one" was
    # loaded and listed, "-->" was listed as "->", and the next save went inside the comment
    file = memory / "customized-intj.md"
    file.write_text("# INTJ\n\n<!--\n## Your personal adjustments\n\n- [2026-01-01 10:00] Old one\n-->\n\n"
                    "## Your personal adjustments\n\n- [2026-01-02 10:00] New one\n", encoding="utf-8")
    assert mcp_server.extract_adjustments(file.read_text(encoding="utf-8")) == "- [2026-01-02 10:00] New one"
    assert list_adjustments("intj")[1].splitlines()[1:] == ["1. [2026-01-02 10:00] New one"]

    assert append_to_customized("intj", "Lead with the verdict")[0]
    content = file.read_text(encoding="utf-8")
    assert content.index("Lead with the verdict") > content.index("New one")
    assert list_adjustments("intj")[1].splitlines()[2].endswith("] Lead with the verdict")

    # A heading in a comment inside the section does not end it either
    file.write_text("## Your personal adjustments\n\n- Use tables\n<!--\n## Notes\n-->\n- No emojis\n",
                    encoding="utf-8")
    assert list_adjustments("intj")[1].splitlines()[1:] == ["1. Use tables", "2. No emojis"]


def test_a_numbered_list_written_by_hand_is_listed_once_and_not_saved_again(memory):
    file = memory / "customized-intj.md"
    file.write_text("## Your personal adjustments\n\n1. No emojis\n2) Lead with the conclusion\n"
                    "3. 1.5x line spacing in tables\n", encoding="utf-8")
    ok, text = list_adjustments("intj")
    # Before, these were listed as "1. 1. No emojis"
    assert text.splitlines()[1:] == ["1. No emojis", "2. Lead with the conclusion",
                                     "3. 1.5x line spacing in tables"]

    before = file.read_text(encoding="utf-8")
    for summary in ("No emojis", "lead with the conclusion."):
        ok, msg = append_to_customized("intj", summary)
        assert ok and "already saved" in msg, summary
        assert file.read_text(encoding="utf-8").casefold().count(summary.casefold().rstrip(".")) == 1, summary

    file.write_text(before, encoding="utf-8")
    ok, text = remove_adjustment("intj", 2)
    assert ok and text.startswith("Removed: Lead with the conclusion\n")
    assert "Lead with the conclusion" not in file.read_text(encoding="utf-8")


def test_a_separator_line_is_not_an_adjustment(memory):
    # Before, "---" was listed as adjustment "--" and shifted the numbers of the ones after it
    file = memory / "customized-intj.md"
    file.write_text("## Your personal adjustments\n\n- No emojis\n\n---\n\n- Lead with the conclusion\n"
                    "* * *\n___\n", encoding="utf-8")
    ok, text = list_adjustments("intj")
    assert ok and text.splitlines()[1:] == ["1. No emojis", "2. Lead with the conclusion"]

    ok, text = remove_adjustment("intj", 2)
    assert ok and text.startswith("Removed: Lead with the conclusion\n")
    assert "No emojis" in file.read_text(encoding="utf-8")

    # A section with only separators left in it has no adjustments to load
    file.write_text("## Your personal adjustments\n\n---\n", encoding="utf-8")
    assert list_adjustments("intj") == (True, "No saved adjustments for INTJ.")
    assert mcp_server.extract_adjustments(file.read_text(encoding="utf-8")) == ""
    assert append_to_customized("intj", "Use tables")[0]
    assert list_adjustments("intj")[1].splitlines()[1].endswith("] Use tables")


def test_an_entry_written_over_several_lines_is_one_adjustment(memory):
    file = memory / "customized-intj.md"
    file.write_text("## Your personal adjustments\n\n- Keep answers short\n  unless I ask for detail\n"
                    "- Use tables\n  - for comparisons\n\n  - for schedules\n### Tone\n  No emojis\n"
                    "Answer in British English\n", encoding="utf-8")
    ok, text = list_adjustments("intj")
    # Before, each line was listed as its own adjustment
    assert text.splitlines()[1:] == ["1. Keep answers short unless I ask for detail",
                                     "2. Use tables; for comparisons; for schedules",
                                     "3. No emojis", "4. Answer in British English"]

    # Removing it leaves none of its lines behind
    ok, text = remove_adjustment("intj", 1)
    assert ok and text.startswith("Removed: Keep answers short unless I ask for detail\n")
    content = file.read_text(encoding="utf-8")
    assert "Keep answers short" not in content and "unless I ask" not in content
    assert list_adjustments("intj")[1].splitlines()[1] == "1. Use tables; for comparisons; for schedules"

    # A new one goes after the whole entry, not between its lines
    ok, msg = append_to_customized("intj", "Lead with the conclusion")
    assert msg == "Feedback saved"
    content = file.read_text(encoding="utf-8")
    assert content.index("for schedules") < content.index("Lead with the conclusion") < content.index("### Tone")
    ok, msg = append_to_customized("intj", "use tables; for comparisons; for schedules")
    assert "already saved" in msg


def test_the_tools_are_offered_and_work_through_call_tool(memory):
    names = {t.name for t in asyncio.run(mcp_server.list_tools())}
    assert {"list_adjustments", "remove_adjustment"} <= names
    append_to_customized("isfp", "Gentle tone")
    listed = asyncio.run(mcp_server.call_tool("list_adjustments", {"mbti_type": "isfp"}))[0].text
    assert "1. [" in listed
    removed = asyncio.run(mcp_server.call_tool("remove_adjustment", {"mbti_type": "isfp", "number": 1}))[0].text
    assert removed.startswith("Removed:") and "No saved adjustments for ISFP." in removed


@pytest.mark.parametrize("text", ["- Use tables\n- No emojis\n", "# INTJ\n\n## My preferences\n\n- Use tables\n"])
def test_list_says_why_text_without_the_heading_is_not_loaded(memory, text):
    # The reply was only "No saved adjustments", so a user who wrote the file by hand could not tell
    # why it had no effect
    path = memory / "customized-intj.md"
    path.write_text(text, encoding="utf-8")
    ok, reply = list_adjustments("intj")
    assert ok and reply.startswith("No saved adjustments for INTJ. But ")
    assert str(path) in reply and mcp_server.PERSONAL_ADJUSTMENTS_HEADER in reply
    # Doing what it says makes the adjustments load
    path.write_text(text.replace("- Use", f"{mcp_server.PERSONAL_ADJUSTMENTS_HEADER}\n- Use"), encoding="utf-8")
    assert list_adjustments("intj")[1].splitlines()[1] == "1. Use tables"


@pytest.mark.parametrize("text", ["", "# INTJ\n\n---\n", "<!--\n- Use tables\n-->\n",
                                  "## Your personal adjustments\n\n## Notes\n\nMine\n"])
def test_list_gives_no_heading_note_when_nothing_is_missed(memory, text):
    (memory / "customized-intj.md").write_text(text, encoding="utf-8")
    assert list_adjustments("intj") == (True, "No saved adjustments for INTJ.")


def test_a_line_that_starts_with_bold_or_italics_keeps_its_first_star(memory):
    # Its first "*" was taken for a bullet: the line was listed as "*Bold** the verdict", and saving the
    # same adjustment again added a second line
    path = memory / "customized-intj.md"
    path.write_text(f"{mcp_server.PERSONAL_ADJUSTMENTS_HEADER}\n\n**Bold** the verdict\n\n*Never* use emojis\n\n"
                    "* Lead with the answer\n  **except** in reviews\n\n**Use tables**\n", encoding="utf-8")
    assert list_adjustments("intj")[1].splitlines()[1:] == [
        "1. **Bold** the verdict", "2. *Never* use emojis", "3. Lead with the answer **except** in reviews",
        "4. **Use tables**"]
    ok, message = append_to_customized("intj", "Use tables")
    assert ok and message == mcp_server.ALREADY_SAVED
    for summary in ("**Bold** the verdict", "*Never* use emojis"):
        assert append_to_customized("intj", summary) == (True, mcp_server.SAVED_AS_NEWEST)
    assert len(list_adjustments("intj")[1].splitlines()) == 5


def remove(number, text=None):
    arguments = {"mbti_type": "intj", "number": number, **({"text": text} if text is not None else {})}
    return asyncio.run(mcp_server.call_tool("remove_adjustment", arguments))[0].text


def test_two_removals_from_one_list_delete_the_two_the_user_named(memory):
    # "Forget 1 and 2" as two calls from the same list: after the first, "third" was number 2, so it was
    # deleted, and "second" was kept
    for summary in ("first", "second", "third"):
        append_to_customized("intj", summary)
    listed = [line.split(". ", 1)[1] for line in list_adjustments("intj")[1].splitlines()[1:]]
    assert "] first" in remove(1, listed[0]).splitlines()[0]
    assert "] second" in remove(2, listed[1]).splitlines()[0]
    left = list_adjustments("intj")[1].splitlines()[1:]
    assert len(left) == 1 and left[0].endswith("] third")


def test_a_removal_whose_text_is_not_there_changes_nothing_and_shows_the_list(memory):
    for summary in ("first", "second"):
        append_to_customized("intj", summary)
    before = (memory / "customized-intj.md").read_text(encoding="utf-8")
    with pytest.raises(mcp_server.ToolError) as e:
        remove(1, "something else")
    assert "nothing was removed" in str(e.value) and "] first" in str(e.value) and "] second" in str(e.value)
    assert (memory / "customized-intj.md").read_text(encoding="utf-8") == before


def test_the_number_picks_between_two_adjustments_with_the_same_text(memory):
    path = memory / "customized-intj.md"
    path.write_text(f"{mcp_server.PERSONAL_ADJUSTMENTS_HEADER}\n\n- Use tables\n- Be brief\n\n### Code reviews\n\n"
                    "- Use tables\n", encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    # Neither of the two is number 2, so it is not clear which one is meant
    with pytest.raises(mcp_server.ToolError):
        remove(2, "Use tables")
    assert path.read_text(encoding="utf-8") == before
    assert remove(3, "3. Use tables").startswith("Removed: Use tables")
    assert path.read_text(encoding="utf-8").index("- Use tables") < path.read_text(encoding="utf-8").index("- Be brief")


def test_the_model_is_told_to_send_the_text():
    tool = next(t for t in asyncio.run(mcp_server.list_tools()) if t.name == "remove_adjustment")
    assert "Always give its text too" in tool.description
    schema = tool.model_dump(by_alias=True)["inputSchema"]
    assert schema["properties"]["text"]["type"] == "string" and "text" not in schema["required"]

"""A customized-*.md file that is not UTF-8 (edited by hand, saved in another encoding) or cannot be
opened at all must not stop the persona from loading, and the tools say how to fix it."""
import asyncio
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server

# What an editor writes when it saves "Cafe" with an accented e in Windows-1252 instead of UTF-8
NOT_UTF8 = ("# INTJ\n\n## Your personal adjustments\n\n- [2026-10-01 10:00] Café style\n").encode("cp1252")


@pytest.fixture
def memory(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path)
    (tmp_path / "customized-intj.md").write_bytes(NOT_UTF8)
    return tmp_path


def test_the_persona_still_loads_and_says_why_adjustments_are_missing(memory):
    # Before: UnicodeDecodeError, so neither /mbti-intj nor load_persona gave any persona
    text = asyncio.run(mcp_server.get_prompt("mbti-intj")).messages[0].content.text
    assert text.startswith("# INTJ")
    assert "could not be read" in text
    assert "UTF-8" in text
    loaded = asyncio.run(mcp_server.call_tool("load_persona", {"mbti_type": "intj"}))[0].text
    assert loaded.startswith("Persona INTJ loaded.")


def test_a_persona_picked_from_the_menu_reports_it_in_the_reply(memory):
    # The persona said to tell the user, but the end of the message asked for one short sentence that the
    # persona is on, and nothing else, so the user could go on without their adjustments and not hear why
    def reply(mbti):
        text = asyncio.run(mcp_server.get_prompt(f"mbti-{mbti}")).messages[0].content.text
        return text.split("## Your reply to this message", 1)[1]

    assert "one more sentence: their saved adjustments could not be read" in reply("intj")
    # Not when there is nothing to report: no file, or one that can be read
    assert "could not be read" not in reply("infp")
    assert mcp_server.append_to_customized("infp", "Say when a file could not be read")[0]
    assert "could not be read" not in reply("infp")


def test_the_default_persona_still_starts(memory):
    # --persona intj: the server used to stop at startup, so Claude Code showed "Failed to connect"
    assert "# INTJ" in asyncio.run(mcp_server.persona_instructions("intj"))


def test_the_tools_say_how_to_fix_the_file_and_change_nothing(memory):
    for ok, message in (mcp_server.list_adjustments("intj"),
                        mcp_server.remove_adjustment("intj", 1),
                        mcp_server.append_to_customized("intj", "Use tables")):
        assert ok is False
        assert "save it with the UTF-8 encoding" in message
    assert (memory / "customized-intj.md").read_bytes() == NOT_UTF8


def check_persona_loads_and_tools_explain(memory, mbti, why):
    text = asyncio.run(mcp_server.get_prompt(f"mbti-{mbti}")).messages[0].content.text
    assert text.startswith(f"# {mbti.upper()}")
    assert "could not be read" in text and "cannot be opened" in text
    assert "# " + mbti.upper() in asyncio.run(mcp_server.persona_instructions(mbti))
    for ok, message in (mcp_server.list_adjustments(mbti),
                        mcp_server.remove_adjustment(mbti, 1),
                        mcp_server.append_to_customized(mbti, "Use tables")):
        assert ok is False
        assert "cannot be opened" in message and why in message


def test_a_folder_named_like_the_file_does_not_stop_the_persona(tmp_path, monkeypatch):
    # Before: IsADirectoryError, so the persona did not load and --persona stopped the server
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path)
    (tmp_path / "customized-infp.md").mkdir()
    check_persona_loads_and_tools_explain(tmp_path, "infp", "customized-infp.md")


@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                    reason="file permissions are not enforced here")
def test_a_file_without_read_permission_does_not_stop_the_persona(tmp_path, monkeypatch):
    # Before: PermissionError (e.g. the file was created with sudo), so the persona did not load
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path)
    path = tmp_path / "customized-intj.md"
    path.write_text("## Your personal adjustments\n\n- No emojis\n", encoding="utf-8")
    path.chmod(0)
    try:
        check_persona_loads_and_tools_explain(tmp_path, "intj", "customized-intj.md")
    finally:
        path.chmod(0o600)
    assert path.read_text(encoding="utf-8") == "## Your personal adjustments\n\n- No emojis\n"


@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                    reason="folder permissions are not enforced here")
def test_a_memory_folder_that_cannot_be_opened_does_not_stop_the_persona(tmp_path, monkeypatch):
    # Before: PermissionError from path.exists() (the folder was created with sudo, for example), so no
    # persona loaded and --persona stopped the server
    folder = tmp_path / "memory"
    folder.mkdir()
    path = folder / "customized-intj.md"
    path.write_text("## Your personal adjustments\n\n- No emojis\n", encoding="utf-8")
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", folder)
    folder.chmod(0)
    try:
        text = asyncio.run(mcp_server.get_prompt("mbti-intj")).messages[0].content.text
        assert text.startswith("# INTJ")
        assert "could not be read" in text and "a folder your user can open" in text
        assert "# INTJ" in asyncio.run(mcp_server.persona_instructions("intj"))
        ok, message = mcp_server.list_adjustments("intj")
        assert not ok and "cannot be opened" in message
        ok, message = mcp_server.remove_adjustment("intj", 1)
        assert not ok and "nothing changed" in message
        ok, message = mcp_server.append_to_customized("intj", "Use tables")
        assert not ok and "Could not save" in message
    finally:
        folder.chmod(0o700)
    assert path.read_text(encoding="utf-8") == "## Your personal adjustments\n\n- No emojis\n"


def test_a_memory_folder_that_does_not_exist_means_nothing_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path / "missing")
    assert mcp_server.list_adjustments("intj") == (True, "No saved adjustments for INTJ.")
    text = asyncio.run(mcp_server.get_prompt("mbti-intj")).messages[0].content.text
    assert "could not be read" not in text


def test_a_file_saved_with_a_byte_order_mark_is_read(tmp_path, monkeypatch):
    # Notepad's "UTF-8 with BOM" puts \ufeff before the heading, which then was not found
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path)
    path = tmp_path / "customized-intj.md"
    path.write_text("\ufeff## Your personal adjustments\n\n- No emojis\n", encoding="utf-8")

    assert mcp_server.list_adjustments("intj") == (True, "Saved adjustments for INTJ:\n1. No emojis")
    text = asyncio.run(mcp_server.get_prompt("mbti-intj")).messages[0].content.text
    assert "- No emojis" in text

    assert mcp_server.append_to_customized("intj", "Use tables")[0]
    saved = path.read_text(encoding="utf-8")
    assert saved.count("## Your personal adjustments") == 1
    assert "- No emojis\n- [" in saved

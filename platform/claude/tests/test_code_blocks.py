"""A code block written by hand in the adjustments is part of the entry above it.

Users write adjustments by hand, and one can show an example in a fenced code block. Before, a
"# comment" line in the block was taken for a heading that ends the adjustments section, so every
adjustment after the block was neither loaded with the persona nor listed, and the fence "```"
was listed as an adjustment of its own.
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

WITH_CODE = """# INTJ - your personal version

## Your personal adjustments

- Write shell examples like this:
```bash
# install first

pip install x
```
- No emojis

## Notes for myself

Not an adjustment.
"""


@pytest.fixture
def memory(monkeypatch):
    folder = Path(tempfile.mkdtemp())
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", folder)
    (folder / "customized-intj.md").write_text(WITH_CODE, encoding="utf-8")
    yield folder
    shutil.rmtree(folder)


def persona():
    return asyncio.run(mcp_server.get_prompt("mbti-intj")).messages[0].content.text


def saved(memory):
    return (memory / "customized-intj.md").read_text(encoding="utf-8")


def test_adjustments_after_a_code_block_are_loaded(memory):
    text = persona()
    assert "```bash\n# install first\n\npip install x\n```\n- No emojis" in text
    assert "Not an adjustment" not in text


def test_a_code_block_is_listed_with_its_entry(memory):
    assert list_adjustments("intj")[1].splitlines()[1:] == [
        "1. Write shell examples like this: ```bash # install first pip install x ```",
        "2. No emojis"]


def test_an_entry_with_a_code_block_is_removed_whole(memory):
    ok, message = remove_adjustment("intj", 1)
    assert ok and "Removed: Write shell examples" in message
    text = saved(memory)
    assert "```" not in text and "install" not in text
    assert "- No emojis" in text


def test_a_new_adjustment_goes_after_the_code_block(memory):
    assert append_to_customized("intj", "Be brief")[0]
    text = saved(memory)
    assert text.index("- No emojis") < text.index("Be brief") < text.index("## Notes for myself")
    assert append_to_customized("intj", "No emojis")[1].startswith("This adjustment was already saved")


def test_a_heading_inside_a_code_block_is_not_the_adjustments_heading(memory):
    (memory / "customized-intj.md").write_text(
        "# Notes\n\n~~~\n## Your personal adjustments\n- not saved\n~~~\n", encoding="utf-8")
    assert list_adjustments("intj") == (True, "No saved adjustments for INTJ.")
    assert append_to_customized("intj", "Be brief")[0]
    # The real heading is added after the code block, which stays as it was
    assert saved(memory).startswith("# Notes\n\n~~~\n## Your personal adjustments\n- not saved\n~~~\n\n"
                                    "## Your personal adjustments\n\n- [")
    assert list_adjustments("intj")[1].splitlines()[1].endswith("Be brief")


def test_a_save_closes_a_code_block_left_open_before_adding_the_heading(memory):
    # The heading and the entry went inside the open block: reported as saved, but not loaded or
    # listed, and every later save added another heading inside the same block
    (memory / "customized-intj.md").write_text("# Notes\n\n````\nsome code\n", encoding="utf-8")
    assert append_to_customized("intj", "Be brief") == (True, "Feedback saved")
    assert saved(memory).startswith("# Notes\n\n````\nsome code\n````\n\n## Your personal adjustments\n\n- [")
    assert list_adjustments("intj")[1].splitlines()[1].endswith("Be brief")
    assert "Be brief" in persona()
    assert append_to_customized("intj", "be brief")[1].startswith("This adjustment was already saved")
    assert saved(memory).count("## Your personal adjustments") == 1


def test_a_save_closes_a_code_block_left_open_in_the_last_entry(memory):
    # The new entry went inside the block and was listed as part of the entry above it
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- Write examples like this:\n~~~\nexample\n", encoding="utf-8")
    assert append_to_customized("intj", "No emojis") == (True, "Feedback saved")
    assert saved(memory).startswith("## Your personal adjustments\n\n- Write examples like this:\n~~~\nexample\n~~~\n- [")
    listed = list_adjustments("intj")[1].splitlines()
    assert len(listed) == 3
    assert listed[1] == "1. Write examples like this: ~~~ example ~~~"
    assert listed[2].startswith("2. [") and listed[2].endswith("No emojis")


def test_a_code_block_that_opens_after_the_new_entry_is_left_alone(memory):
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- No emojis\n\n### Code\n\n- Like this:\n```\nx\n", encoding="utf-8")
    assert append_to_customized("intj", "Be brief")[0]
    text = saved(memory)
    assert text.count("```") == 1
    assert text.index("- No emojis") < text.index("Be brief") < text.index("### Code")


def test_a_fence_in_a_comment_does_not_join_the_adjustments_after_it(memory):
    # "One", "Two" and "Three" were listed as one adjustment, so forgetting number 1 deleted them all
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- One\n<!--\n- Old:\n```\n-->\n- Two\n- Three\n", encoding="utf-8")
    assert list_adjustments("intj")[1].splitlines()[1:] == ["1. One", "2. Two", "3. Three"]
    assert remove_adjustment("intj", 1)[0]
    assert saved(memory) == "## Your personal adjustments\n\n<!--\n- Old:\n```\n-->\n- Two\n- Three\n"


def test_a_fence_in_a_comment_above_the_heading_does_not_hide_the_adjustments(memory):
    # Nothing was loaded or listed, and the next save added a second heading at the end
    (memory / "customized-intj.md").write_text(
        "<!-- old notes\n```\nexample\n-->\n\n## Your personal adjustments\n\n- Use tables\n", encoding="utf-8")
    assert list_adjustments("intj")[1].splitlines()[1:] == ["1. Use tables"]
    assert "- Use tables" in persona()
    assert append_to_customized("intj", "Be brief")[0]
    assert saved(memory).count("## Your personal adjustments") == 1


def test_a_comment_in_a_code_block_is_loaded_with_the_example(memory):
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- Start HTML like this:\n```html\n<!-- page: name -->\n<h1>x</h1>\n```\n",
        encoding="utf-8")
    assert "```html\n<!-- page: name -->\n<h1>x</h1>\n```" in persona()


def test_inline_code_in_three_backticks_does_not_open_a_code_block(memory):
    # All three were listed as one adjustment, so forgetting number 1 deleted them all
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n```json``` only when I ask\n- No emojis\n- Be brief\n", encoding="utf-8")
    assert list_adjustments("intj")[1].splitlines()[1:] == ["1. ```json``` only when I ask", "2. No emojis", "3. Be brief"]
    assert remove_adjustment("intj", 1)[0]
    assert saved(memory) == "## Your personal adjustments\n\n- No emojis\n- Be brief\n"


@pytest.mark.parametrize("example", ["- ```json\n  {\"a\": 1}\n  ```\n", "1. ~~~\n   # x\n\n   y\n   ~~~\n",
                                     "- ```json\n{\"a\": 1}\n```\n"])
def test_a_code_block_opened_on_the_bullet_line_ends_at_its_closing_fence(memory, example):
    # The closing fence was taken for an opening one, so the entries below were listed as part of the
    # example, and forgetting the example deleted them all
    before, after = "## Your personal adjustments\n\n- One\n", "- Two\n- Three\n"
    (memory / "customized-intj.md").write_text(before + example + after, encoding="utf-8")
    listed = list_adjustments("intj")[1].splitlines()[1:]
    assert len(listed) == 4
    assert listed[0] == "1. One" and listed[2:] == ["3. Two", "4. Three"]
    assert append_to_customized("intj", "Three")[1].startswith("This adjustment was already saved")
    assert remove_adjustment("intj", 2)[0]
    assert saved(memory) == before + after


@pytest.mark.parametrize("after", ["- Two\n", "## Notes\n\nNot an adjustment.\n"])
def test_a_code_block_opened_on_the_bullet_line_and_never_closed_ends_with_its_item(memory, after):
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- ```json\n  x\n" + after, encoding="utf-8")
    assert list_adjustments("intj")[1].splitlines()[1] == "1. ```json x"
    assert "Not an adjustment" not in persona()
    assert remove_adjustment("intj", 1)[0]
    assert saved(memory) == "## Your personal adjustments\n\n" + after


def test_a_save_after_a_code_block_opened_on_the_last_bullet_line_is_its_own_entry(memory):
    (memory / "customized-intj.md").write_text(
        "## Your personal adjustments\n\n- ```json\n  x\n", encoding="utf-8")
    assert append_to_customized("intj", "Be brief") == (True, "Feedback saved")
    listed = list_adjustments("intj")[1].splitlines()[1:]
    assert len(listed) == 2 and listed[1].endswith("Be brief")

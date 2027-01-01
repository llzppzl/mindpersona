"""The persona tells the model what to do with it, and that the user's adjustments come first.

The skills describe a user of the type: what they need and what frustrates them about AI. The
prompt sent the description with no instruction to answer that way, and nothing said which wins
when a saved adjustment ("be warmer") disagrees with a persona default ("no comforting words").
"""
import asyncio
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server
from mcp_server import MBTI_TYPES, append_to_customized, call_tool, get_prompt, persona_instructions


@pytest.fixture(autouse=True)
def memory(monkeypatch):
    folder = Path(tempfile.mkdtemp())
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", folder)
    yield folder
    shutil.rmtree(folder)


def prompt_text(mbti_type):
    return asyncio.run(get_prompt(f"mbti-{mbti_type}")).messages[0].content.text


@pytest.mark.parametrize("mbti_type", MBTI_TYPES)
def test_every_persona_says_how_to_use_it(mbti_type):
    text = prompt_text(mbti_type)
    usage = text.index("## Using this persona")
    assert f"answer the user the way this {mbti_type.upper()} persona describes" in text
    # After the persona, before the instruction about saving feedback
    assert text.index("- North star:") < usage < text.index("## Saving feedback")
    # A blank line before ---, so it is a separator and not the underline of a heading
    assert "\n\n---\n\n## Using this persona" in text


@pytest.mark.parametrize("mbti_type", MBTI_TYPES)
def test_every_persona_puts_a_user_in_danger_first(mbti_type):
    # Only INFP and ISFP said what to do when the user may hurt themselves. The other types did not, and
    # INTJ asks for cold logic with no comforting words, also as the default persona of every session
    append_to_customized(mbti_type, "Never comfort me")
    for text in (prompt_text(mbti_type), asyncio.run(persona_instructions(mbti_type))):
        usage = text.split("## Using this persona", 1)[1]
        assert "If the user may hurt themselves or is not safe, that comes before the persona" in usage
        assert "emergency services, a crisis line" in usage
        assert text.index("Never comfort me") < text.index("everything else above")


def test_in_repo_mode_puts_a_user_in_danger_first():
    claude_md = (Path(__file__).resolve().parents[3] / "CLAUDE.md").read_text(encoding="utf-8")
    steps = claude_md.split("## Personas", 1)[1].split("\n## ", 1)[0]
    assert "If the user may hurt themselves or is not safe, that comes before the persona and every adjustment" in steps


@pytest.mark.parametrize("mbti_type", MBTI_TYPES)
def test_every_persona_keeps_its_style_out_of_what_the_user_asks_for(mbti_type):
    # A condolence email asked of INTJ came under "cold logic, no comforting words", and ESFP's jokes and
    # short rounds applied to a letter to a landlord too: only INFP said to do the whole task
    rule = "the persona is how you talk to the user, not the style of what you make, unless they ask for that"
    repo = Path(__file__).resolve().parents[3]
    copy = (repo / "platform" / "semantic-kernel" / mbti_type / "skprompt.txt").read_text(encoding="utf-8")
    steps = (repo / "CLAUDE.md").read_text(encoding="utf-8").split("## Personas", 1)[1].split("\n## ", 1)[0]
    for text in (prompt_text(mbti_type), asyncio.run(persona_instructions(mbti_type)), copy, steps):
        assert text.count(rule) == 1
        assert "do all of it and write it for its own reader and purpose" in text


def test_without_adjustments_there_is_nothing_about_them():
    assert "follow the adjustment" not in prompt_text("intj")


def test_saved_adjustments_win_over_the_persona():
    append_to_customized("intj", "Be a little warmer when I am stressed")
    text = prompt_text("intj")
    assert text.index("Be a little warmer") < text.index("## Using this persona")
    assert "where one of them disagrees with the persona, follow the adjustment" in text


def test_the_newer_of_two_adjustments_that_disagree_wins():
    # A save adds a line and replaces none, so after a change of mind both requests are in the prompt.
    # Nothing said which one counts, so the model could keep following the one the user gave up
    append_to_customized("intj", "Keep answers under three lines")
    append_to_customized("intj", "Give long, detailed answers")
    for text in (prompt_text("intj"), asyncio.run(persona_instructions("intj"))):
        assert text.index("Keep answers under three lines") < text.index("Give long, detailed answers")
        assert "Where two about the same thing disagree, follow the newer one" in text


def test_no_word_about_adjustments_when_none_are_saved():
    assert "follow the newer one" not in prompt_text("intj")


def test_a_persona_replaces_the_one_loaded_before_it():
    # After a switch the first persona and its saved adjustments are still in the conversation, each
    # saying to answer that way from now on. Nothing said that the first one was over
    replaces = "It replaces any other persona in this conversation: stop following that one and its saved adjustments."
    loaded = asyncio.run(call_tool("load_persona", {"mbti_type": "infp"}))[0].text
    for text in (prompt_text("infp"), loaded):
        assert f"The current MBTI persona is: infp. {replaces}" in text
    # The default persona is there from the start, so it has nothing to replace, and must not claim to
    # replace one the user picks later
    assert replaces not in asyncio.run(persona_instructions("infp"))
    claude_md = (Path(__file__).resolve().parents[3] / "CLAUDE.md").read_text(encoding="utf-8")
    assert "stop following the old one and its adjustments" in claude_md


def test_the_user_can_turn_a_persona_off():
    # A persona held "from now on" and nothing said how it ends, so "stop being intj" could be saved as a
    # lasting adjustment, which then worked against the persona every time it was loaded
    loaded = asyncio.run(call_tool("load_persona", {"mbti_type": "intj"}))[0].text
    for text in (prompt_text("intj"), loaded):
        feedback = text.split("## Saving feedback", 1)[1]
        assert 'asks to turn the persona off ("stop being intj", "answer normally again"), stop following it' in feedback
        assert "a request to turn the persona off or switch to another one" in feedback.split("Don't save:", 1)[1]
    assert "unless they ask for another persona or none." in asyncio.run(persona_instructions("intj"))
    repo = Path(__file__).resolve().parents[3]
    claude_md = (repo / "CLAUDE.md").read_text(encoding="utf-8")
    assert "When they ask to turn the persona off" in claude_md.split("## Saving feedback", 1)[0]
    assert "a request to turn the persona off or switch to another one" in claude_md.split("## Saving feedback", 1)[1]
    for readme in ("readme.md", "platform/claude/README.md"):
        assert '"Stop using the persona"' in (repo / readme).read_text(encoding="utf-8")


@pytest.mark.parametrize("mbti_type", MBTI_TYPES)
def test_a_persona_picked_from_the_menu_says_how_to_reply(mbti_type):
    # The prompt is the user's whole message. Nothing said how to answer it, so the model could sum up the
    # persona or start on a made-up task
    text = prompt_text(mbti_type)
    reply = text.split("## Your reply to this message", 1)[1]
    assert f"one short sentence saying that the {mbti_type.upper()} persona is on" in reply
    assert "in the language the user has written in so far" in reply
    # With load_persona ("use ESTJ to analyze this plan") or as the default there is a task to answer
    loaded = asyncio.run(call_tool("load_persona", {"mbti_type": mbti_type}))[0].text
    for other in (loaded, asyncio.run(persona_instructions(mbti_type))):
        assert "Your reply to this message" not in other and "wait for what they ask next" not in other


def test_load_persona_and_the_default_persona_say_it_once():
    loaded = asyncio.run(call_tool("load_persona", {"mbti_type": "estj"}))[0].text
    default = asyncio.run(persona_instructions("estj"))
    for text in (loaded, default):
        assert text.count("## Using this persona") == 1

"""The persona copies for the other platforms say how to use the persona, like the MCP server.

They had only the skill, which describes a user of the type and what frustrates them about AI, with
no instruction to answer that way: pasted into Coze, Dify, Semantic Kernel or a system prompt, the
model was left to guess what the description was for.
"""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server
from mcp_server import MBTI_TYPES

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
import sync_platforms

SK_DIR = REPO / "platform" / "semantic-kernel"


def usage(mbti_type):
    return mcp_server.USAGE_INSTRUCTION.format(mbti_type=mbti_type.upper()).strip()


def test_same_usage_text_as_the_mcp_server():
    assert sync_platforms.USAGE_INSTRUCTION == mcp_server.USAGE_INSTRUCTION


@pytest.mark.parametrize("mbti_type", MBTI_TYPES)
def test_semantic_kernel_prompts_say_how_to_use_the_persona(mbti_type):
    skprompt = (SK_DIR / mbti_type / "skprompt.txt").read_text(encoding="utf-8")
    template = json.loads((SK_DIR / mbti_type / "config.json").read_text(encoding="utf-8"))["prompts"][0]["template"]
    for text in (skprompt, template):
        assert text.rstrip().endswith(usage(mbti_type))
        assert text.index("- North star:") < text.index("## Using this persona")


@pytest.mark.parametrize("mbti_type", MBTI_TYPES)
def test_saas_guide_prompts_say_how_to_use_the_persona(mbti_type):
    guide = (REPO / "platform" / "saas" / "IMPORT_GUIDE.md").read_text(encoding="utf-8")
    block = re.search(rf"^## {mbti_type.upper()} - [^\n]*\n\s*### CLEAN Prompt\s*\n\s*```\n(.*?)\n```",
                      guide, re.MULTILINE | re.DOTALL).group(1)
    assert block.endswith(usage(mbti_type))


def test_saas_guide_puts_adjustments_above_the_safety_rule():
    # The guide said to add them at the end of the prompt, with "where one of these disagrees with the
    # persona, follow it". The rule about a user in danger comes before "everything else above", so an
    # adjustment such as "Never comfort me" below it was not under it. It also did not say which of two
    # adjustments that disagree counts, as the server and the direct API guide do
    guide = (REPO / "platform" / "saas" / "IMPORT_GUIDE.md").read_text(encoding="utf-8")
    notes = guide.split("\n## Notes\n", 1)[1]
    personalization = re.search(r"^\d+\. \*\*Personalization\*\*: (.*)$", notes, re.MULTILINE).group(1)
    assert "Don't add them at the end of the prompt" in personalization
    assert "above the `## Using this persona` heading" in personalization
    assert "disagrees with the persona, follow it" in personalization
    assert "Where two about the same thing disagree, follow the lower one" in personalization
    # Shortening a prompt to fit must not cut that rule off either
    limits = re.search(r"^\d+\. \*\*Platform limits\*\*: (.*)$", notes, re.MULTILINE).group(1)
    assert "keep the `## Using this persona` part" in limits


def test_saas_guide_says_what_each_persona_is_good_for_like_the_server():
    # Its "Good for" column was written apart from the personas: ISFP was for "Art, exploration" and
    # INTJ for "Strategic planning, long-term thinking", while the skills and the Task Index make ISFP
    # calm companionship and INTJ comparing options. A Coze or Dify user picked by that column
    guide = (REPO / "platform" / "saas" / "IMPORT_GUIDE.md").read_text(encoding="utf-8")
    table = dict(re.findall(r"^\| ([EI][SN][TF][JP]) \| [^|]+ \| ([^|]+?) \|$", guide, re.MULTILINE))
    expected = {t: g[0].upper() + g[1:]
                for t, g in re.findall(r"^- ([A-Z]{4}): (.+)$", mcp_server.PERSONA_GUIDE, re.MULTILINE)}
    assert len(expected) == 16
    assert table == expected


def test_api_index_says_what_each_persona_is_good_for_like_the_server():
    # Its descriptions described the personality type, not the persona: ISFP was a "Free spirit: keen
    # sense of beauty" and INTJ a "Strategic advisor ... good at long-term planning", while the
    # skills, the Task Index and load_persona make ISFP calm companionship and INTJ comparing options.
    # The API README tells readers to pick a persona by them
    index = (REPO / "platform" / "api" / "prompts.yaml").read_text(encoding="utf-8")
    described = dict(re.findall(r'^  - id: "mbti-(\w+)"\n(?:    .*\n)*?    description: "([^"]*)"$',
                                index, re.MULTILINE))
    expected = {t.lower(): g[0].upper() + g[1:]
                for t, g in re.findall(r"^- ([A-Z]{4}): (.+)$", mcp_server.PERSONA_GUIDE, re.MULTILINE)}
    assert len(expected) == 16
    assert described == expected


def test_api_readme_adds_the_same_usage_text():
    readme = (REPO / "platform" / "api" / "README.md").read_text(encoding="utf-8")
    code = readme[readme.index("```python"):]
    assert mcp_server.USAGE_INSTRUCTION.strip() in code
    assert "USAGE.format(" in code


def test_api_readme_puts_adjustments_above_the_safety_rule(monkeypatch):
    # The guide added them after the usage text, with "where one disagrees with the persona, follow it". The
    # rule about a user in danger comes before "everything else above", so "Never comfort me" was not under it
    # PyYAML is not a dependency here, so the index is read with a stand-in
    def safe_load(text):
        return {"prompts": [{"id": i, "file": f} for i, f in
                            re.findall(r'^  - id: "([^"]+)"\n(?:    .*\n)*?    file: "([^"]+)"$', text, re.MULTILINE)]}

    monkeypatch.setitem(sys.modules, "yaml", SimpleNamespace(safe_load=safe_load))
    monkeypatch.chdir(REPO)
    readme = (REPO / "platform" / "api" / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", readme, re.DOTALL)
    assert len(blocks) == 2
    names = {}
    for block in blocks:
        exec(block, names)
    assert "- Lead with the conclusion.\n- Use tables for comparisons." in names["system_prompt"]

    text = names["persona_prompt"]("mbti-intj", ["Never comfort me"])
    assert text.index("- North star:") < text.index("Never comfort me") < text.index("comes before the persona and everything else above")
    assert "follow the adjustment" in text
    assert "personal adjustments" not in names["persona_prompt"]("mbti-intj")

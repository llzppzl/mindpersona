"""--persona / MINDPERSONA_PERSONA make a persona the default for every session."""
import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

SERVER = Path(__file__).parent.parent / "mcp_server.py"
sys.path.insert(0, str(SERVER.parent))
import mcp_server
from mcp_server import startup_persona, persona_instructions, get_prompt


@pytest.fixture
def temp_memory_dir():
    original = mcp_server.MEMORY_DIR
    temp_dir = Path(tempfile.mkdtemp())
    mcp_server.MEMORY_DIR = temp_dir
    yield temp_dir
    mcp_server.MEMORY_DIR = original
    shutil.rmtree(temp_dir)


def test_no_persona_by_default():
    assert startup_persona([], {}) is None
    assert startup_persona([], {"MINDPERSONA_PERSONA": ""}) is None


def test_persona_from_argument_or_environment():
    assert startup_persona(["--persona", "INTJ"], {}) == "intj"
    assert startup_persona(["--persona=estj"], {}) == "estj"
    assert startup_persona([], {"MINDPERSONA_PERSONA": " Infp "}) == "infp"
    # The argument wins over the environment
    assert startup_persona(["--persona", "entj"], {"MINDPERSONA_PERSONA": "infp"}) == "entj"


def test_a_type_as_16personalities_gives_it_is_known():
    # The test most users take gives "INTJ-A" or "INTJ-T". `--persona INTJ-T` stopped the server, and
    # Claude Code only showed that it failed to connect
    for value in ("INTJ-T", "intj-a", " Intj T "):
        assert startup_persona(["--persona", value], {}) == "intj"
        assert startup_persona([], {"MINDPERSONA_PERSONA": value}) == "intj"
    for value in ("intj-x", "intj-", "intj-tt", "abcd-t", "../intj-t"):
        with pytest.raises(SystemExit):
            startup_persona(["--persona", value], {})


def test_version_prints_mindpersona_mcp_and_python_versions():
    # A bug report needs the versions the server really runs with; the issue template asked for
    # `pip show mcp`, which reads the first pip on the PATH, not the server's virtualenv
    import re
    import subprocess
    from importlib import metadata
    result = subprocess.run([sys.executable, str(SERVER), "--version"], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    pyproject = (SERVER.parent.parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version = "(.+)"$', pyproject, re.MULTILINE).group(1)
    python = ".".join(str(n) for n in sys.version_info[:3])
    assert result.stdout.strip() == (f"MindPersona {version} (mcp {metadata.version('mcp')}, "
                                     f"Python {python}, {sys.executable})")


def test_bug_report_asks_for_the_server_version():
    template = (SERVER.parent.parent.parent / ".github" / "ISSUE_TEMPLATE" / "bug_report.md").read_text(encoding="utf-8")
    assert "pip show mcp" not in template
    assert "mindpersona --version" in template and "mcp_server.py --version" in template
    # Claude Code shows MCP prompts as /mcp__<server>__<prompt>, not /mbti-intj
    assert "`/mbti-intj`" not in template and "/mcp__mindpersona__mbti-intj" in template


def test_unknown_persona_stops_with_the_valid_types():
    for args, env in [(["--persona", "abcd"], {}), ([], {"MINDPERSONA_PERSONA": "../x"})]:
        with pytest.raises(SystemExit) as e:
            startup_persona(args, env)
        assert "intj" in str(e.value.code)


def test_instructions_hold_the_persona_and_saved_adjustments(temp_memory_dir):
    assert mcp_server.append_to_customized("intj", "Answer in English")[0]
    text = asyncio.run(persona_instructions("intj"))
    prompt = asyncio.run(get_prompt("mbti-intj")).messages[0].content.text
    assert text.startswith("The user chose the MindPersona INTJ persona as their default.")
    # All of the prompt but its long part about saving feedback, which is one sentence here
    persona = prompt.split("\n---\n\n## Saving feedback")[0].rstrip()
    assert text.endswith(f"{persona}\n\n(End of the INTJ persona)")
    assert "Answer in English" in text and "## Using this persona" in text
    assert "`update_mbti_memory` tool (`mbti_type` = \"intj\")" in text


@pytest.mark.parametrize("mbti", mcp_server.MBTI_TYPES)
def test_a_cut_in_the_instructions_does_not_go_unnoticed(temp_memory_dir, mbti):
    # Claude Code drops what comes after 4,096 characters (2,048 before 2.1.296). Every persona was
    # longer than 3,100, so the end of it, and of the adjustments, did not always reach the model
    load = f'call the `load_persona` tool with `mbti_type` = "{mbti}"'
    end = f"(End of the {mbti.upper()} persona)"
    for n in range(12):
        text = asyncio.run(persona_instructions(mbti))
        assert len(text) <= 4096
        # An older Claude Code keeps the start, which says what to do when the end line is missing
        assert load in text[:2048]
        complete = text.endswith(end) and "## Using this persona" in text and text.count("Adjustment number") == n
        # All of the persona and the adjustments, or only where to get them; never a part
        assert complete or ("## Using this persona" not in text and "Adjustment number" not in text)
        assert complete or n > 0, "a persona without adjustments must fit"
        assert mcp_server.append_to_customized(mbti, f"Adjustment number {n}: " + "words " * 30)[0]
    assert not complete


def initialize(*args, env=None):
    """Start the server over stdio like Claude Code does and return its initialize result."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=[str(SERVER), *args],
                                       env={**os.environ, **(env or {})})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                return await session.initialize()

    return asyncio.run(go())


def test_server_sends_the_persona_as_instructions():
    skill = mcp_server.skill_prompt((mcp_server.SKILLS_DIR / "mbti-estj.md").read_text(encoding="utf-8"))
    assert skill in initialize("--persona", "estj").instructions
    assert skill in initialize(env={"MINDPERSONA_PERSONA": "estj"}).instructions


def test_server_without_persona_has_no_instructions(monkeypatch):
    monkeypatch.delenv("MINDPERSONA_PERSONA", raising=False)
    assert not initialize().instructions

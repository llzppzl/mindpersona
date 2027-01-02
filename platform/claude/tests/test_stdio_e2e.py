"""Start the real server over stdio and talk to it with the MCP client, the way Claude Code does.

Nothing is written to memory/: the tests that save adjustments use a temporary folder.
"""
import asyncio
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .mcp_fields import field

SERVER = Path(__file__).resolve().parent.parent / "mcp_server.py"
PYPROJECT = SERVER.parent.parent.parent / "pyproject.toml"


def pyproject_version():
    return re.search(r'^version = "(.+)"$', PYPROJECT.read_text(encoding="utf-8"), re.MULTILINE).group(1)


def test_server_version_comes_from_the_installed_package_without_a_pyproject(tmp_path, monkeypatch):
    """An installed copy has no pyproject.toml next to it, so the version comes from its metadata."""
    sys.path.insert(0, str(SERVER.parent))
    import mcp_server
    from importlib import metadata

    monkeypatch.setattr(metadata, "version", lambda name: {"mindpersona": "9.8.7"}[name])
    assert mcp_server.server_version(tmp_path) == "9.8.7"

    def not_installed(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", not_installed)
    assert mcp_server.server_version(tmp_path) == "unknown"


def run_session(scenario, env=None):
    async def main():
        params = StdioServerParameters(command=sys.executable, args=[str(SERVER)], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                return await scenario(session, init)

    return asyncio.run(asyncio.wait_for(main(), timeout=60))


def test_server_starts_and_serves_prompts_and_tools(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # must not depend on the working directory

    async def scenario(session, init):
        prompts = (await session.list_prompts()).prompts
        intj = await session.get_prompt("mbti-intj")
        tools = (await session.list_tools()).tools
        return init, prompts, intj, tools

    init, prompts, intj, tools = run_session(scenario)

    assert field(init, "serverInfo")["name"] == "mindpersona"
    # MindPersona's own version: before, mcp 1.x sent its version ("1.30.0") and mcp 2.x an empty one
    assert field(init, "serverInfo")["version"] == pyproject_version()
    assert len([p for p in prompts if p.name.startswith("mbti-")]) == 16
    assert intj.messages[0].content.text.startswith("# INTJ")
    assert "update_mbti_memory" in {t.name for t in tools}


def test_tools_say_whether_they_change_or_delete_anything():
    """The tools had no annotations. The MCP spec then has a client assume the worst of each: that it
    changes things, may delete, and reaches outside services. So listing the saved adjustments looked
    as risky as deleting one."""
    async def scenario(session, init):
        return (await session.list_tools()).tools

    hints = {t.name: field(t, "annotations") for t in run_session(scenario)}
    assert all(hints.values()), hints
    read_only = {name for name, hint in hints.items() if hint["readOnlyHint"]}
    assert read_only == {"list_adjustments", "load_persona"}
    assert hints["update_mbti_memory"]["readOnlyHint"] is False
    assert hints["update_mbti_memory"]["destructiveHint"] is False  # it only adds
    assert hints["remove_adjustment"]["readOnlyHint"] is False
    assert hints["remove_adjustment"]["destructiveHint"] is True
    # The server makes no network requests (SECURITY.md)
    assert all(hint["openWorldHint"] is False for hint in hints.values())


def test_an_unknown_prompt_is_an_invalid_params_error(tmp_path):
    """The MCP spec answers an unknown prompt name with "Invalid params" (-32602). Before, the error
    had code 0, and on mcp 2.x the server also wrote its whole traceback to stderr, which Claude Code
    shows in its MCP logs."""
    errlog_path = tmp_path / "stderr.txt"

    async def main():
        params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
        with open(errlog_path, "w", encoding="utf-8") as errlog:
            async with stdio_client(params, errlog=errlog) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    errors = []
                    for name in ("mbti-xxxx", "hello"):
                        try:
                            await session.get_prompt(name)
                        except Exception as e:  # McpError on mcp 1.x, MCPError on 2.x
                            errors.append(e)
                    still_works = await session.get_prompt("mbti-intj")
                    return errors, still_works

    errors, still_works = asyncio.run(asyncio.wait_for(main(), timeout=60))
    assert len(errors) == 2
    for error in errors:
        code = getattr(getattr(error, "error", None), "code", None) or getattr(error, "code", None)
        assert code == -32602
        assert "Unknown prompt:" in str(error) and "mbti-intj" in str(error)
    assert still_works.messages[0].content.text.startswith("# INTJ")
    assert "Traceback" not in errlog_path.read_text(encoding="utf-8")


def test_tools_take_the_type_in_capitals_and_the_number_as_text(tmp_path):
    """The MCP library checks arguments against the tool schema before call_tool runs. Before, the
    schema listed only lowercase types, so "ESTJ" got "Input validation error" and the model had to
    try again; a number sent as text ("1") was refused the same way."""
    env = dict(os.environ, MINDPERSONA_MEMORY_DIR=str(tmp_path))

    async def scenario(session, init):
        calls = [("load_persona", {"mbti_type": "ESTJ"}),
                 ("update_mbti_memory", {"mbti_type": "INTJ", "feedback_summary": "Lead with the verdict"}),
                 ("list_adjustments", {"mbti_type": "INTJ"}),
                 ("remove_adjustment", {"mbti_type": "INTJ", "number": "1"}),
                 ("load_persona", {"mbti_type": "esfp"})]
        return [await session.call_tool(name, args) for name, args in calls]

    results = run_session(scenario, env)
    texts = [r.content[0].text for r in results]
    assert not any(field(r, "isError") for r in results), texts
    assert texts[0].startswith("Persona ESTJ loaded.")
    assert texts[1].startswith("✅ Feedback saved")
    assert "1. [" in texts[2] and "Lead with the verdict" in texts[2]
    assert texts[3].startswith("Removed: ") and "No saved adjustments for INTJ." in texts[3]
    assert texts[4].startswith("Persona ESFP loaded.")


def test_a_tool_call_that_fails_is_marked_as_an_error(tmp_path):
    """Before, a failed call came back with isError False and only a "❌" in its text, so Claude
    Code showed it like a success and the model could tell the user it had saved the adjustment."""
    env = dict(os.environ, MINDPERSONA_MEMORY_DIR=str(tmp_path))

    async def scenario(session, init):
        calls = [("update_mbti_memory", {"mbti_type": "intj", "feedback_summary": "x" * 400}),
                 ("remove_adjustment", {"mbti_type": "intj", "number": 3}),
                 ("update_mbti_memory", {"mbti_type": "intj", "feedback_summary": "Lead with the verdict"}),
                 ("list_adjustments", {"mbti_type": "intj"})]
        return [await session.call_tool(name, args) for name, args in calls]

    too_long, nothing_to_remove, saved, listed = run_session(scenario, env)
    assert field(too_long, "isError") and "too long" in too_long.content[0].text
    assert field(nothing_to_remove, "isError") and "No saved adjustments" in nothing_to_remove.content[0].text
    assert not field(saved, "isError") and saved.content[0].text.startswith("✅ Feedback saved")
    assert not field(listed, "isError") and "Lead with the verdict" in listed.content[0].text


def test_server_runs_on_mcp_2_style_handlers(tmp_path, monkeypatch):
    """mcp 2.x has no decorators and takes the handlers in the Server constructor. Before, the
    server stopped with "MindPersona needs mcp 1.x" there. CI also runs this file on a real mcp 2."""
    sys.path.insert(0, str(SERVER.parent))
    import mcp_server

    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path)

    class Mcp2Server:
        def __init__(self, name, *, version, **handlers):
            self.name, self.version, self.handlers = name, version, handlers

    server = mcp_server.build_server(Mcp2Server)
    assert server.name == "mindpersona"
    assert server.version == pyproject_version()
    assert set(server.handlers) == {"on_list_prompts", "on_get_prompt", "on_list_tools", "on_call_tool"}

    def handle(handler, **params):
        return asyncio.run(server.handlers[handler](None, SimpleNamespace(**params) if params else None))

    assert len(handle("on_list_prompts").prompts) == 16
    assert handle("on_get_prompt", name="mbti-intj", arguments=None).messages[0].content.text.startswith("# INTJ")
    assert "load_persona" in {t.name for t in handle("on_list_tools").tools}

    def call(name, arguments):
        result = handle("on_call_tool", name=name, arguments=arguments)
        return field(result, "isError"), result.content[0].text

    assert call("update_mbti_memory", {"mbti_type": "INTJ", "feedback_summary": "Lead with the verdict"}) == (
        False, f"✅ Feedback saved\n\nFile: {tmp_path / 'customized-intj.md'}")
    # A failed call, and arguments that do not match the schema, come back as failed results instead
    # of failing the request
    assert call("remove_adjustment", {"mbti_type": "intj", "number": 5}) == (
        True, "❌ There is no adjustment 5 for INTJ; it has 1.")
    assert call("update_mbti_memory", None) == (True, "Input validation error: 'mbti_type' is a required property")
    failed, text = call("list_adjustments", {"mbti_type": 5})
    assert failed and text.startswith("Input validation error: 5 is not ")
    assert call("no_such_tool", {}) == (True, "❌ Unknown tool: no_such_tool")


def test_mcp_2_checks_tool_arguments_against_the_schema(tmp_path, monkeypatch):
    """mcp 1.x checks tool arguments against the schema; mcp 2.x's low-level server does not. Before,
    on mcp 2 "number": 2.5 removed adjustment 2, true removed adjustment 1, and a feedback_summary
    sent as a list was saved as "['a', 'b']"."""
    sys.path.insert(0, str(SERVER.parent))
    import mcp_server

    monkeypatch.setattr(mcp_server, "MEMORY_DIR", tmp_path)

    class Mcp2Server:
        def __init__(self, name, *, version, **handlers):
            self.handlers = handlers

    server = mcp_server.build_server(Mcp2Server)

    def call(name, arguments):
        result = asyncio.run(server.handlers["on_call_tool"](None, SimpleNamespace(name=name, arguments=arguments)))
        return field(result, "isError"), result.content[0].text

    assert call("update_mbti_memory", {"mbti_type": "intj", "feedback_summary": "Use tables"})[0] is False
    assert call("update_mbti_memory", {"mbti_type": "intj", "feedback_summary": "No emojis"})[0] is False

    for arguments in ({"mbti_type": "intj", "feedback_summary": ["a", "b"]},
                      {"mbti_type": "intj", "feedback_summary": 42}):
        failed, text = call("update_mbti_memory", arguments)
        assert failed and text.startswith("Input validation error:"), text
    for number in (2.5, True, 0):
        failed, text = call("remove_adjustment", {"mbti_type": "intj", "number": number})
        assert failed and text.startswith("Input validation error:"), text

    failed, text = call("list_adjustments", {"mbti_type": "intj"})
    assert not failed
    assert "1. " in text and "Use tables" in text and "2. " in text and "No emojis" in text
    assert "3. " not in text
    # What the schema allows still works: the type in capitals, the number as text
    assert call("remove_adjustment", {"mbti_type": "INTJ", "number": "2"})[1].startswith("Removed: ")

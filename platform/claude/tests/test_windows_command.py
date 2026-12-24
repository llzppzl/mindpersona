"""The `claude mcp add` line the server prints in a terminal can be pasted on Windows.

Before, paths were quoted for a Unix shell, in single quotes, which the Windows Command Prompt keeps
as part of the text. Every Windows path has a backslash, so the line always had the quotes, and
pasting it added a server that failed to start.
"""
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "mcp_server.py"
sys.path.insert(0, str(SERVER.parent))

from mcp_server import server_command  # noqa: E402


def test_a_windows_path_is_not_put_in_single_quotes():
    command = r"C:\Tools\mp\.venv\Scripts\mindpersona.exe"
    assert server_command({"MINDPERSONA_COMMAND": command}, windows=True) == command


def test_a_windows_path_with_a_space_is_put_in_double_quotes():
    command = r"C:\Users\Jo Smith\mp\.venv\Scripts\mindpersona.exe"
    assert server_command({"MINDPERSONA_COMMAND": command}, windows=True) == f'"{command}"'


def test_the_python_and_server_paths_are_quoted_for_windows_too():
    line = server_command({}, windows=True)
    assert "'" not in line or "'" in sys.executable + str(SERVER)
    assert str(SERVER) in line


def test_paths_are_still_quoted_for_a_unix_shell_elsewhere():
    assert server_command({"MINDPERSONA_COMMAND": "/my tools/bin/mindpersona"}, windows=False) \
        == "'/my tools/bin/mindpersona'"

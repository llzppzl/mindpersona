"""A save or removal keeps the line endings the adjustments file already has.

Before, the file was read with its line endings turned into \\n and written back with the
platform's: a file with Windows line endings (\\r\\n), edited on Windows or synced from there, came
back with \\n on every line after one save on macOS or Linux, and a \\n file came back with \\r\\n
on Windows. In a dotfiles repo or a synced folder, one saved adjustment changed every line.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import mcp_server
from mcp_server import append_to_customized, list_adjustments, remove_adjustment

CRLF_FILE = (b"# INTJ - your personal version\r\n\r\n## Your personal adjustments\r\n\r\n"
             b"- [2026-01-01 10:00] Use tables\r\n- [2026-01-01 10:01] No emojis\r\n\r\n"
             b"<!-- Format: - [time] feedback -->\r\n")


@pytest.fixture
def memory(monkeypatch):
    folder = Path(tempfile.mkdtemp())
    monkeypatch.setattr(mcp_server, "MEMORY_DIR", folder)
    yield folder
    shutil.rmtree(folder)


def bare_lf(data: bytes) -> int:
    return data.count(b"\n") - data.count(b"\r\n")


def test_save_keeps_windows_line_endings(memory):
    path = memory / "customized-intj.md"
    path.write_bytes(CRLF_FILE)

    assert append_to_customized("intj", "Lead with the conclusion")[0]

    data = path.read_bytes()
    assert b"Lead with the conclusion\r\n" in data
    assert bare_lf(data) == 0
    assert data.count(b"\r\n") == CRLF_FILE.count(b"\r\n") + 1


def test_remove_keeps_windows_line_endings(memory):
    path = memory / "customized-intj.md"
    path.write_bytes(CRLF_FILE)

    assert remove_adjustment("intj", 1)[0]

    data = path.read_bytes()
    assert b"Use tables" not in data
    assert bare_lf(data) == 0
    assert data == CRLF_FILE.replace(b"- [2026-01-01 10:00] Use tables\r\n", b"")


def test_save_keeps_unix_line_endings(memory):
    path = memory / "customized-intj.md"
    lf = CRLF_FILE.replace(b"\r\n", b"\n")
    path.write_bytes(lf)

    assert append_to_customized("intj", "Lead with the conclusion")[0]

    data = path.read_bytes()
    assert b"\r" not in data
    assert data.count(b"\n") == lf.count(b"\n") + 1


def test_windows_line_endings_still_read_as_before(memory):
    (memory / "customized-intj.md").write_bytes(CRLF_FILE)
    ok, text = list_adjustments("intj")
    assert ok and "1. [2026-01-01 10:00] Use tables\n2. [2026-01-01 10:01] No emojis" in text
    assert "\r" not in text

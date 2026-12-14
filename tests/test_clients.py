import json
import sys
from types import SimpleNamespace

import pytest

from onshape_jamcp import clients as c
from onshape_jamcp import oauth
from onshape_jamcp import setup_ui as ui


def test_cursor_safe_merge(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".cursor" / "mcp.json"
    assert c.registration(client="cursor") == c.READY and not path.exists()
    path.parent.mkdir()
    path.write_text('{"mcpServers":{"other":{"command":"existing"}},"keep":42}')
    assert c.registration(True, "cursor") == "Registered"
    data = json.loads(path.read_text())
    assert data["keep"] == 42 and "other" in data["mcpServers"]
    assert data["mcpServers"][c.NAME] == {"command": sys.executable, "args": c.ARGS}
    assert path.stat().st_mode & 0o777 == 0o600
    assert c.registration(True, "cursor") == "Registered"


@pytest.mark.parametrize(
    "raw",
    ["invalid", '{"mcpServers":null}', '{"mcpServers":{"onshape-pilot":{"command":"other"}}}'],
)
def test_cursor_preserves_conflicting_config(tmp_path, monkeypatch, raw):
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".cursor" / "mcp.json"
    path.parent.mkdir()
    path.write_text(raw)
    assert c.registration(True, "cursor") not in (c.READY, "Registered")
    assert path.read_text() == raw


def test_claude_user_scope(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(c.shutil, "which", lambda _: "claude")

    def run(command, **kwargs):
        assert command[:9] == [
            "claude",
            "mcp",
            "add",
            "--scope",
            "user",
            "--transport",
            "stdio",
            c.NAME,
            "--",
        ]
        assert command[9:] == [sys.executable, *c.ARGS]
        (tmp_path / ".claude.json").write_text(
            json.dumps({"mcpServers": {c.NAME: c.server_config()}})
        )
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(c.subprocess, "run", run)
    assert c.registration(client="claude") == c.READY
    assert c.registration(True, "claude") == "Registered"


def test_local_sign_out(tmp_path, monkeypatch):
    db = ui.Ledger(tmp_path / "db")
    db.grant_full()
    file = tmp_path / "oauth.json"
    file.write_text("test")
    removed = []
    window = SimpleNamespace(
        root=tmp_path,
        db=db,
        store=SimpleNamespace(
            get_password=lambda *_: "pair", delete_password=lambda *keys: removed.append(keys)
        ),
        reg="Registered",
        task=lambda msg, work, done: done(work()),
        checked=lambda result: None,
    )
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda *_: True)
    ui.Window.sign_out(window)
    assert removed == [ui.ENTRY] and not file.exists() and not db.status()["active"]


def test_redact_oauth_error():
    import httpx

    response = httpx.Response(401)
    assert (
        oauth._describe_rejection(
            response, {"error": "fake-secret", "error_description": "sensitive"}
        )
        == "HTTP 401"
    )

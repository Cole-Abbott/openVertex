import json
from types import SimpleNamespace

import pytest

from onshape_jamcp import clients
from onshape_jamcp import setup_ui as ui
from onshape_jamcp.errors import ConfigError, InputError

T = ui.Target("a" * 24, "b" * 24, "c" * 24)


class Store:
    def __init__(self):
        self.value = None

    def get_password(self, *args):
        return self.value

    def set_password(self, *args):
        self.value = args[-1]


def test_form():
    assert ui.access_request(ui.link(T), "25", "2") == (T, 25, 2)
    for limit, hours in [("0", "2"), ("5", "0"), ("2.3", "4"), ("20", "169")]:
        with pytest.raises(InputError):
            ui.access_request(ui.link(T), limit, hours)


def test_rejected_login_preserves_grant(tmp_path, monkeypatch):
    store = Store()
    db = ui.Ledger(tmp_path / "db")

    async def ok(settings, **kw):
        return ui.oauth.Tokens("fake", "refresh", 1234, settings.oauth_client_id)

    async def failed(settings, **kw):
        raise ConfigError("401")

    monkeypatch.setattr(ui.oauth, "login", ok)
    ui.connect(tmp_path, db, store, ["first", "fake"])
    assert ui.saved(store, tmp_path)
    db.grant(T, True, 10, 2)
    db.reserve(db.status()["id"])
    monkeypatch.setattr(ui.oauth, "login", failed)
    with pytest.raises(ConfigError):
        ui.connect(tmp_path, db, store, ["second", "fake"])
    assert json.loads(store.value)[0] == "first"
    assert db.status()["remaining"] == 9 and ui.saved(store, tmp_path)
    monkeypatch.setattr(ui.oauth, "login", ok)
    ui.connect(tmp_path, db, store, ["second", "fake"])
    assert not db.status()["active"] and ui.saved(store, tmp_path)


@pytest.mark.parametrize("conflict", [True, False])
def test_registration(conflict, monkeypatch):
    calls = []
    monkeypatch.setattr(clients.shutil, "which", lambda name: "codex")

    def run(args, **kwargs):
        calls.append(args[2])
        if len(calls) == 1 and not conflict:
            return SimpleNamespace(
                returncode=1, stderr="No MCP server named 'onshape-pilot' found."
            )
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {
                    "enabled": True,
                    "transport": {
                        "command": "other" if conflict else clients.sys.executable,
                        "args": clients.ARGS,
                    },
                }
            ),
        )

    monkeypatch.setattr(clients.subprocess, "run", run)
    if conflict:
        assert "another folder" in ui.registration(True)
        assert calls == ["get"]
    else:
        assert ui.registration(True) == "Registered"
        assert ui.registration(True) == "Registered"
        assert calls == ["get", "add", "get", "get"]

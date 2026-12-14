import json
import sys

import pytest
from mcp import StdioServerParameters

from onshape_jamcp import agent_setup as agent
from onshape_jamcp.pilot import Ledger, Target

TARGET = Target("a" * 24, "b" * 24, "c" * 24)


def test_resume_and_redaction(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "registration", lambda: "Registered")
    assert agent.status(tmp_path)["next"] == "sign_in"
    (tmp_path / "oauth.json").write_text("private token")
    assert agent.status(tmp_path)["next"] == "choose_access"
    db = Ledger(tmp_path / "usage.sqlite3")
    db.grant(TARGET, False, 1, 1)
    result = agent.status(tmp_path)
    assert result["next"] == "verify"
    assert TARGET.document_id not in json.dumps(result)
    assert "private token" not in json.dumps(result)
    db.reserve(db.status()["id"])
    assert agent.status(tmp_path)["next"] == "choose_access"
    monkeypatch.setattr(agent, "registration", lambda: "Registered from another folder")
    monkeypatch.setattr(agent, "ROOT", tmp_path)
    assert agent.run("open")["next"] == "resolve_registration"


@pytest.mark.parametrize("editable", [False, True, None])
async def test_desktop_stdio_zero_budget(tmp_path, editable):
    db = Ledger(tmp_path / "usage.sqlite3")
    if editable is None:
        db.grant_full()
    else:
        db.grant(TARGET, editable, 25, 1)
    code = """
from onshape_jamcp.pilot import Ledger,Pilot
from onshape_jamcp.server import build_server
from onshape_jamcp.config import Settings
import sys,httpx
def deny(req):raise AssertionError("Unexpected network call")
db=Ledger(sys.argv[1])
build_server(Settings.from_env({}),transport=Pilot(db,httpx.MockTransport(deny))).run("stdio")
"""
    launch = StdioServerParameters(command=sys.executable, args=["-I", "-c", code, str(db.path)])
    result = await agent.verify(launch)
    if editable is None:
        assert result["tools"] == 51 and result["mode"] == "full"
        assert result["remaining"] is None
    else:
        assert result["tools"] == (27 if editable else 13)
        assert result["remaining"] == 25
    assert db.status()["used"] == 0
    assert result["live_onshape_checked"] is False
    assert TARGET.element_id not in json.dumps(result)

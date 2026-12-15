"""Exercise the staged server without contacting Onshape."""

import asyncio
import sys
import tempfile
from pathlib import Path

from mcp import StdioServerParameters

from .agent_setup import ROOT, verify
from .pilot import Ledger

STUB = """
import httpx, sys
from onshape_jamcp.pilot import Ledger, Pilot
from onshape_jamcp.server import build_server
from onshape_jamcp.config import Settings
def deny(req):
    raise AssertionError("Unexpected network call")
db = Ledger(sys.argv[1])
build_server(Settings.from_env({}), transport=Pilot(db, httpx.MockTransport(deny))).run("stdio")
"""


def verify_install(version, live):
    if Path(sys.prefix).resolve() != (Path.cwd() / ".venv").resolve():
        raise ValueError("Unexpected virtual environment")
    db = ROOT / "usage.sqlite3"
    if live and db.is_file() and (ROOT / "oauth.json").is_file():
        grant = Ledger(db).status()
        if grant["active"] and grant["remaining"] != 0:
            return {"version": version, **asyncio.run(verify())}
    with tempfile.TemporaryDirectory() as tmp:
        ledger = Ledger(Path(tmp) / "test.sqlite3")
        ledger.grant_full()
        launch = StdioServerParameters(
            command=sys.executable, args=["-I", "-c", STUB, str(ledger.path)]
        )
        result = asyncio.run(verify(launch))
        return {"version": version, "verified": "isolated_mcp", "tools": result["tools"]}

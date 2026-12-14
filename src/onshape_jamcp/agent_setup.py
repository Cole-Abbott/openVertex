"""Agent setup checks. Emit only allowlisted local state, never credential or CAD data."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from mcp import Client, StdioServerParameters

from .pilot import EDIT, READ, Ledger
from .setup_ui import ARGS, application_fields, new_primary_format, registration

ROOT = Path.home() / "Library" / "Application Support" / "Onshape CAD Pilot"


def status(root):
    db = root / "usage.sqlite3"
    grant = Ledger(db).status() if db.is_file() else {"active": False}
    reg = registration()
    token = (root / "oauth.json").is_file()
    if reg in (
        "Registered from another folder",
        "Disabled in Codex",
        "Cannot read Codex settings",
        "Codex CLI missing",
    ):
        step = "resolve_registration"
    elif not token:
        step = "sign_in"
    elif not grant["active"] or grant["remaining"] == 0:
        step = "choose_access"
    elif reg != "Registered":
        step = "register"
    else:
        step = "verify"
    return {
        "registration": reg,
        "token_file_present": token,
        "grant_active": grant["active"],
        "full": grant.get("full", False),
        "remaining": grant.get("remaining", 0),
        "next": step,
    }


async def verify(launch=None):
    # registration() matched this exact executable and argument list. Never execute a
    # command obtained from unknown local config.
    launch = launch or StdioServerParameters(command=sys.executable, args=ARGS)
    async with Client(launch) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        if "usage_report" not in tools:
            raise ValueError("Missing local usage report")
        result = await client.call_tool("usage_report", {})
        grant = result.structured_content
        if result.is_error or not grant or not grant["active"] or grant["remaining"] == 0:
            raise ValueError("Grant unavailable")
        if grant.get("full"):
            from .config import Settings
            from .server import build_server

            base = build_server(Settings.from_env({}))
            expected = {t.name for t in await base.list_tools()} | {"usage_report", "studio_audit"}
            mode = "full"
        else:
            expected = READ | EDIT if grant["editable"] else READ
            mode = "edit" if grant["editable"] else "read-only"
        if tools != expected:
            raise ValueError("Tool set does not match grant")
        return {
            "verified": "local_mcp",
            "tools": len(tools),
            "mode": mode,
            "remaining": grant["remaining"],
            "live_onshape_checked": False,
        }


def run(action):
    state = status(ROOT)
    if action == "status":
        return state
    if state["next"] == "resolve_registration":
        return state
    if action == "verify":
        if state["next"] != "verify":
            return state
        return asyncio.run(asyncio.wait_for(verify(), timeout=25))
    # Detach so the user can finish private sign-in after an agent turn ends.
    primary_format = new_primary_format()
    process = subprocess.Popen(
        [sys.executable, "-I", "-m", "onshape_jamcp.setup_ui"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env={**os.environ, "OPENVERTEX_SETUP_FORMAT": primary_format},
    )
    time.sleep(1)
    if process.poll() is not None:
        raise RuntimeError("Window exited")
    if state["next"] == "sign_in":
        state["application_fields"] = application_fields(primary_format)
    return {**state, "window_started": True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["status", "open", "verify"])
    action = parser.parse_args().action
    try:
        result = run(action)
    except Exception:
        print(json.dumps({"error": "Check desktop access, Keychain and saved sign-in."}))
        return 1
    print(json.dumps(result))
    return int(
        action == "verify"
        and "verified" not in result
        or result.get("next") == "resolve_registration"
    )


if __name__ == "__main__":
    sys.exit(main())

"""Agent setup checks. Emit only allowlisted local state, never credential or CAD data."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time

from mcp import Client, StdioServerParameters

from .clients import ARGS, registration, selected
from .desktop_platform import LINUX, STORE_HELP, credential_store, data_root, session_env
from .pilot import EDIT, READ, Ledger
from .preferences import profile_path
from .skill_install import install

ROOT = data_root()


def status(root):
    db = root / "usage.sqlite3"
    grant = Ledger(db).status() if db.is_file() else {"active": False}
    reg = registration()
    token = (root / "oauth.json").is_file()
    if reg not in ("Registered", "Ready to register"):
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
        "client": selected(),
        "preferences_configured": profile_path(root).is_file(),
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
    launch = launch or StdioServerParameters(
        command=sys.executable,
        args=ARGS,
        env={**session_env(), "OPENVERTEX_SKIP_UPDATE_CHECK": "1"},
    )
    async with Client(launch) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        if "usage_report" not in tools:
            raise ValueError("Missing local usage report")
        result = await client.call_tool("usage_report", {})
        grant = result.structured_content
        if result.is_error or not grant or not grant["active"] or grant["remaining"] == 0:
            raise ValueError("Grant unavailable")
        settings = await client.call_tool("get_settings", {})
        profile = (settings.structured_content or {}).get("cad_preferences")
        if settings.is_error or not profile or profile.get("units") not in ("mm", "in"):
            raise ValueError("Preferences unavailable")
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
            "length_unit": profile["units"],
            "preferences_configured": profile_path(ROOT).is_file(),
            "tools": len(tools),
            "mode": mode,
            "remaining": grant["remaining"],
            "live_onshape_checked": False,
        }


def run(action):
    state = status(ROOT)
    if action == "prepare":
        state["skill"] = install(selected())
        if not state["preferences_configured"]:
            state["onboarding"] = (
                "Offer recommended CAD defaults, guided customization or skip. "
                "Follow docs/preferences.md before finishing setup."
            )
        return state
    if action == "status":
        return state
    if state["next"] == "resolve_registration":
        return state
    if action == "verify":
        if state["next"] != "verify":
            return state
        return asyncio.run(asyncio.wait_for(verify(), timeout=25))
    if LINUX:
        if not os.environ.get("DISPLAY"):
            return {"error": "Open setup in a graphical Linux session with X11 or XWayland."}
        credential_store()
    try:
        from .setup_ui import application_fields, new_primary_format
    except ImportError:
        return {"error": "Install Tk support for the setup Python interpreter."}
    # Detach so the user can finish private sign-in after an agent turn ends.
    primary_format = new_primary_format()
    process = subprocess.Popen(
        [sys.executable, "-I", "-m", "onshape_jamcp.setup_ui"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=sys.platform != "win32",
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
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
    parser.add_argument("action", choices=["prepare", "status", "open", "verify"])
    action = parser.parse_args().action
    try:
        result = run(action)
    except Exception:
        print(json.dumps({"error": "Check desktop access and saved sign-in. " + STORE_HELP}))
        return 1
    print(json.dumps(result))
    return int(
        "error" in result
        or action == "verify"
        and "verified" not in result
        or result.get("next") == "resolve_registration"
    )


if __name__ == "__main__":
    sys.exit(main())

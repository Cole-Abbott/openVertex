"""Register a local stdio endpoint without putting Onshape credentials in client files."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NAME = "onshape-pilot"
ARGS = ["-I", "-m", "onshape_jamcp.desktop", "serve"]
CLIENTS = {
    "codex": "Codex",
    "claude": "Claude Code",
    "cursor": "Cursor",
    "antigravity": "Antigravity",
}
CONFLICT = "Registered from another folder"
READY = "Ready to register"


def selected():
    key = os.environ.get("OPENVERTEX_CLIENT", "codex")
    if key not in CLIENTS:
        raise ValueError("Choose codex, claude, cursor or antigravity.")
    return key


def server_config():
    return {"command": sys.executable, "args": ARGS}


def _matches(entry):
    return (
        isinstance(entry, dict)
        and entry.get("command") == sys.executable
        and entry.get("args") == ARGS
        and entry.get("type", "stdio") == "stdio"
        and not any(entry.get(k) for k in ("url", "serverUrl", "env", "envFile", "env_file"))
    )


def _json_client(client, install):
    if client == "claude":
        cli = shutil.which("claude")
        if not cli:
            return "Claude Code CLI missing"
        path = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"
    elif client == "antigravity":
        path = Path.home() / ".gemini" / "config" / "mcp_config.json"
    else:
        path = Path.home() / ".cursor" / "mcp.json"
    if path.is_symlink():
        raise ValueError("Linked configuration")
    original = path.read_bytes() if path.exists() else None
    data = {} if original is None else json.loads(original)
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError("Invalid servers")
    if NAME in servers:
        entry = servers[NAME]
        if not _matches(entry):
            return CONFLICT
        if client == "antigravity":
            if entry.get("disabled"):
                return "Disabled in Antigravity"
            allowed = entry.get("enabledTools")
            denied = entry.get("disabledTools", [])
            if not isinstance(denied, list) or (
                allowed is not None and not isinstance(allowed, list)
            ):
                raise ValueError("Invalid tool filters")
            if "usage_report" in denied or (allowed is not None and "usage_report" not in allowed):
                return "usage_report unavailable in Antigravity"
        return "Registered"
    if not install:
        return READY
    if client == "claude":
        result = subprocess.run(
            [
                cli,
                "mcp",
                "add",
                "--scope",
                "user",
                "--transport",
                "stdio",
                NAME,
                "--",
                sys.executable,
                *ARGS,
            ],
            capture_output=True,
            timeout=60,
        )
        if result.returncode:
            return "Registration failed"
    else:
        servers[NAME] = server_config()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            if original is None:
                os.link(tmp, path)
            elif not path.is_symlink() and path.read_bytes() == original:
                os.replace(tmp, path)
            else:
                return "Settings changed. Refresh and retry."
        finally:
            tmp.unlink(missing_ok=True)
    return _json_client(client, False)


def _codex(install):
    cli = shutil.which("codex")
    if not cli:
        return "Codex CLI missing"

    def run(*args):
        return subprocess.run(
            [cli, "mcp", *args], capture_output=True, text=True, encoding="utf-8", timeout=10
        )

    r = run("get", NAME, "--json")
    if r.returncode:
        if "No MCP server named" not in r.stderr:
            return "Cannot read Codex settings"
        if not install:
            return READY
        if run("add", NAME, "--", sys.executable, *ARGS).returncode:
            return "Registration failed"
        return _codex(False)
    data = json.loads(r.stdout)
    if not _matches(data.get("transport")):
        return CONFLICT
    return "Registered" if data.get("enabled") else "Disabled in Codex"


def registration(install=False, client=None):
    key = client or selected()
    if key not in CLIENTS:
        raise ValueError("Unknown client")
    try:
        return _codex(install) if key == "codex" else _json_client(key, install)
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return f"Cannot read {CLIENTS[key]} settings"

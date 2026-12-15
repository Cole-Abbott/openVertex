"""Install the bundled skill without replacing existing user files."""

import os
from pathlib import Path

NAME = "openvertex-cad"


def install(client):
    home = Path.home()
    roots = {
        "codex": Path(os.environ.get("CODEX_HOME") or home / ".codex"),
        "claude": Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude"),
        "cursor": home / ".cursor",
        "antigravity": home / ".gemini" / "config",
    }
    source = Path(__file__).parent / "skills" / NAME / "SKILL.md"
    target = roots[client] / "skills" / NAME / "SKILL.md"
    try:
        if target.parent.is_symlink() or target.is_symlink():
            return "conflict"
        data = source.read_bytes()
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            return "installed" if target.read_bytes() == data else "conflict"
        with target.open("xb") as f:
            f.write(data)
        return "installed"
    except OSError:
        return "unavailable"

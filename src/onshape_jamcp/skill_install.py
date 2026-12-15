"""Install the bundled skill without replacing existing user files."""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

NAME = "openvertex-cad"


BUNDLED = {
    "264f7b04a4e97c60cd180a8a9cc517593018b62152f72747e76c056f14f577a6",
    "110508912da949812d8ca3853ffe6e31ed57d7457daa0c966ce284051e1a9244",
}


def install(client, *, existing_only=False):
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
        if existing_only and not target.is_file():
            return "absent"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            old = target.read_bytes()
            normalized = old.replace(b"\r\n", b"\n")
            if normalized == data.replace(b"\r\n", b"\n"):
                return "installed"
            if hashlib.sha256(normalized).hexdigest() not in BUNDLED:
                return "conflict"
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
                tmp.write(data)
            try:
                if target.is_symlink() or target.read_bytes() != old:
                    return "conflict"
                os.replace(tmp.name, target)
                return "installed"
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        with target.open("xb") as f:
            f.write(data)
        return "installed"
    except OSError:
        return "unavailable"


if __name__ == "__main__":
    print(
        json.dumps(
            {
                c: install(c, existing_only=c != sys.argv[1])
                for c in ("codex", "claude", "cursor", "antigravity")
            }
        )
    )

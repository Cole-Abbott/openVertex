"""Standalone openVertex release installer. No Onshape credentials or MCP write tools."""

import argparse
import asyncio
import contextlib
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

REPO = "Cole-Abbott/openVertex"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
WEB = f"https://github.com/{REPO}/releases"
ASSET = "openVertex.zip"
DAY = 86400
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?")
PACKAGE = Path("src/onshape_jamcp")
PYTHON = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"


class UpdateError(Exception):
    pass


def key(tag):
    match = TAG.fullmatch(tag)
    if not match:
        raise UpdateError("Unsupported release version.")
    major, minor, patch, beta = match.groups()
    return int(major), int(minor), int(patch), beta is None, int(beta or 0)


def tag_for(version):
    tag = "v" + version.replace("b", "-beta.")
    key(tag)
    return tag


def installed(root):
    init = root / PACKAGE / "__init__.py"
    if not init.is_file() or not (root / "uv.lock").is_file():
        raise UpdateError("Expected the dedicated openVertex source folder.")
    match = re.search(r'^__version__ = "([0-9.b]+)"', init.read_text(encoding="utf-8"), re.M)
    if not match:
        raise UpdateError("Cannot identify the installed version.")
    return tag_for(match[1])


def storage(root):
    return root.with_name("." + root.name + "-openvertex-updates")


def read(path):
    if not path.is_file():
        return {}
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise UpdateError("Invalid update settings.")
    return result


def write(path, values):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(json.dumps(values).encode())
    os.replace(f.name, path)


@contextlib.contextmanager
def lock(folder):
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (folder / "operation.lock").open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise UpdateError("An update operation is already running. Retry later.") from exc
        yield


def fetch(url, limit, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": "openVertex-updater"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read(limit + 1)
        if len(data) > limit or not response.geturl().startswith("https://"):
            raise UpdateError("Unexpected release response.")
        return data


def select(releases, channel):
    eligible = []
    for release in releases:
        tag = release.get("tag_name", "")
        if release.get("draft") or not TAG.fullmatch(tag):
            continue
        if channel == "stable" and (release.get("prerelease") or "-beta." in tag):
            continue
        eligible.append(release)
    if not eligible:
        return {}
    release = max(eligible, key=lambda r: key(r["tag_name"]))
    tag = release["tag_name"]
    digest = next(
        (a.get("digest") for a in release.get("assets", []) if a.get("name") == ASSET), None
    )
    return {"latest": tag, "url": WEB + "/tag/" + tag, "digest": digest}


def check(root, current, *, manual=False):
    state = storage(root)
    prefs = read(state / "settings.json")
    channel = prefs.get("channel", "beta" if "-beta." in current else "stable")
    if channel not in ("stable", "beta"):
        raise UpdateError("Invalid channel.")
    enabled = prefs.get("enabled", True)
    info = {"installed": current, "channel": channel, "notifications": enabled}
    if not manual and not enabled:
        return info
    cache = state / (channel + ".json")
    with lock(state):
        record = read(cache)
        now = time.time()
        if manual or not 0 <= now - record.get("checked", -DAY) < DAY:
            try:
                newest = select(json.loads(fetch(API, 4_000_000, 10 if manual else 3)), channel)
                record = {"checked": now, **newest}
            except (OSError, ValueError, UpdateError) as exc:
                if manual:
                    raise UpdateError("GitHub check failed. Installation unchanged.") from exc
                record = {"checked": now, "offline": True}
            write(cache, record)
    latest = record.get("latest")
    return {**info, **record, "available": bool(latest and key(latest) > key(current))}


async def notification(pilot):
    """Only actual desktop sessions opt into network checks. Never block CAD on failure."""
    from . import __version__

    tag = tag_for(__version__)
    if not getattr(pilot, "desktop_updates", False):
        return {"installed": tag}
    try:
        info = await asyncio.wait_for(asyncio.to_thread(check, Path(sys.prefix).parent, tag), 4)
        info.pop("digest", None)
        return info
    except Exception:
        return {"installed": tag, "offline": True}


def unpack(data, digest, target):
    if not digest or digest != "sha256:" + hashlib.sha256(data).hexdigest():
        raise UpdateError("Missing or mismatched GitHub SHA-256 digest. Nothing installed.")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(i.file_size for i in archive.infolist()) > 64_000_000:
            raise UpdateError("Release archive too large.")
        for entry in archive.infolist():
            name = entry.filename
            if (
                name.startswith("/")
                or "\\" in name
                or ":" in name
                or any(part in ("..", ".", ".git", ".venv") for part in name.split("/"))
                or stat.S_ISLNK(entry.external_attr >> 16)
            ):
                raise UpdateError("Unsafe archive entry.")
            if entry.is_dir():
                continue
            path = target / name
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as f:
                f.write(archive.read(entry))
            if entry.external_attr >> 16 & 0o111:
                path.chmod(0o755)


def run(args, cwd, timeout=240):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "VIRTUAL_ENV",
            "UV_PROJECT_ENVIRONMENT",
            "UV_PROJECT",
            "UV_WORKING_DIR",
            "PYTHONPATH",
        }
    }
    try:
        return subprocess.run(
            args, cwd=cwd, env=env, capture_output=True, check=True, timeout=timeout
        ).stdout
    except (subprocess.SubprocessError, OSError) as exc:
        raise UpdateError(
            f"Could not run {Path(args[0]).name} {args[1]}. Check permissions and network."
        ) from exc


def stage(target, release):
    tag = release["latest"]
    key(tag)
    data = fetch(f"{WEB}/download/{tag}/{ASSET}", 16_000_000, 60)
    unpack(data, release.get("digest"), target)
    if installed(target) != tag:
        raise UpdateError("Release tag and source version differ.")
    run(["uv", "venv", "--relocatable", "--managed-python", "--python", "3.12", ".venv"], target)
    run(
        [
            "uv",
            "sync",
            "--frozen",
            "--no-dev",
            "--no-editable",
            "--managed-python",
            "--python",
            "3.12",
        ],
        target,
    )
    probe(target, tag)


def probe(root, tag, *, live=False):
    exe = root / ".venv" / PYTHON
    code = """import json,sys
from onshape_jamcp import __version__, setup_ui
from onshape_jamcp.update_probe import verify_install
print(json.dumps(verify_install(__version__,sys.argv[1]=='active')))
"""
    out = run([str(exe), "-I", "-c", code, "active" if live else "test"], root, 60)
    result = json.loads(out)
    if tag_for(result["version"]) != tag or not result.get("verified"):
        raise UpdateError("The replacement server did not verify.")
    return result


def guard(root):
    if any(
        (root / name).exists()
        for name in ("oauth.json", "usage.sqlite3", ".env", "preferences.json")
    ):
        raise UpdateError("Keep private data outside the source directory before updating.")
    if (
        (root / ".venv").is_symlink()
        or root.is_symlink()
        or not (root / ".venv" / PYTHON).is_file()
    ):
        raise UpdateError("Use the registered installation folder with its existing .venv.")
    if (
        root in (Path.home(), Path(root.anchor), Path.cwd(), Path(sys.prefix))
        or root in Path.home().parents
        or root in Path.cwd().parents
        or root in Path(sys.prefix).parents
    ):
        raise UpdateError("Run the updater from outside the installation with a separate Python.")
    if (root / ".git").exists():
        if not (root / ".git").is_dir():
            raise UpdateError("Use a dedicated installation, not a linked developer worktree.")
        if run(["git", "status", "--porcelain", "--untracked-files=normal"], root).strip():
            raise UpdateError(
                "Local changes found. Preserve them before updating the installation."
            )
        origin = run(["git", "remote", "get-url", "origin"], root).decode().strip()
        if origin.removesuffix(".git").lower() not in {
            f"https://github.com/{REPO}".lower(),
            f"git@github.com:{REPO}".lower(),
        }:
            raise UpdateError("This checkout is not from the official repository.")


def activate(root, candidate, tag, *, fresh=False):
    """Keep the old directory intact. A failed post-switch check restores it."""
    state = storage(root)
    backup = state / ("previous-" + uuid.uuid4().hex)
    if not fresh:
        root.rename(backup)
    try:
        candidate.rename(root)
        result = probe(root, tag, live=not fresh)
        if not fresh:
            write(state / "previous.json", {"folder": backup.name, "version": installed(backup)})
    except BaseException:
        if not candidate.exists() and root.exists():
            root.rename(candidate)
        if not fresh:
            backup.rename(root)
        raise
    return result


def apply(root, *, fresh=False, client="codex"):
    state = storage(root)
    current = None if fresh else installed(root)
    if fresh and (root.exists() or root.is_symlink()):
        raise UpdateError("Choose a new installation directory.")
    if not fresh:
        guard(root)
    release = check(root, current or "v0.0.0-beta.0", manual=True)
    if not release["available"]:
        return {
            "installed": current,
            "status": "current" if release.get("latest") else "no_release",
            "channel": release["channel"],
        }
    tag = release["latest"]
    with lock(state):
        prefs = read(state / "settings.json")
        if prefs.get("channel", release["channel"]) != release["channel"]:
            raise UpdateError("Channel changed. Check again.")
        write(state / "settings.json", {**prefs, "channel": release["channel"]})
        with tempfile.TemporaryDirectory(dir=state, prefix="stage-") as tmp:
            candidate = Path(tmp) / "source"
            candidate.mkdir()
            stage(candidate, release)
            if fresh:
                if root.exists() or root.is_symlink():
                    raise UpdateError("Installation folder appeared during preparation.")
            else:
                guard(root)
                if installed(root) != current:
                    raise UpdateError("Installation changed during preparation.")
            result = activate(root, candidate, tag, fresh=fresh)
        try:
            skills = json.loads(
                run(
                    [
                        str(root / ".venv" / PYTHON),
                        "-I",
                        "-m",
                        "onshape_jamcp.skill_install",
                        client,
                    ],
                    root,
                    20,
                )
            )
        except (UpdateError, ValueError):
            skills = {"warning": "Check skill installation separately."}
        return {
            "installed": tag,
            "previous": current,
            "verification": result,
            "skills": skills,
            "restart_required": not fresh,
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "update", "check", "configure"])
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument(
        "--client", choices=["codex", "claude", "cursor", "antigravity"], default="codex"
    )
    parser.add_argument("--channel", choices=["stable", "beta"])
    parser.add_argument("--notifications", choices=["on", "off"])
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()
    if args.action != "configure" and (args.channel or args.notifications):
        parser.error("Use configure for update settings.")
    raw = args.root.expanduser().absolute()
    if raw.name in ("", "..", "."):
        parser.error("Choose a dedicated installation directory.")
    root = raw.parent.resolve() / raw.name
    try:
        if args.action != "install":
            current = installed(root)
        if args.action == "configure":
            state = storage(root)
            with lock(state):
                path = state / "settings.json"
                result = read(path)
                if args.channel:
                    result["channel"] = args.channel
                if args.notifications:
                    result["enabled"] = args.notifications == "on"
                write(path, result)
        elif args.action == "check":
            result = check(root, current, manual=True)
            result.pop("digest", None)
        else:
            if not args.approved:
                raise UpdateError("Install only after the user requests or approves an update.")
            result = apply(root, fresh=args.action == "install", client=args.client)
        print(json.dumps(result))
    except (UpdateError, OSError, ValueError, zipfile.BadZipFile) as exc:
        print(
            json.dumps(
                {
                    "error": str(exc)
                    if isinstance(exc, UpdateError)
                    else "Update failed. Check files and connection."
                }
            )
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

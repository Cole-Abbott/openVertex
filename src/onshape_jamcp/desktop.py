"""Onshape pilot CLI for macOS."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from .errors import InputError
from .pilot import Ledger, Pilot, Target


def check_pair(client_id, secret):
    if not client_id or not secret:
        raise InputError("Both OAuth values are required.")
    if client_id == secret:
        raise InputError("The same value was entered twice. Use the separate OAuth secret.")
    for value in (client_id, secret):
        if (
            not value.isascii()
            or not value.isprintable()
            or " " in value
            or value.startswith(("http:", "https:", "'", '"'))
            or value.endswith(("'", '"'))
            or "%3d" in value.lower()
        ):
            raise InputError(
                "Paste raw values from Keys and secret without quotes, spaces or URL encoding."
            )


def main():
    from getpass import getpass

    from . import oauth
    from .config import Settings
    from .errors import JamcpError
    from .server import build_server

    parser = argparse.ArgumentParser(description="Onshape private beta for macOS")
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("login", "status", "revoke", "logout", "serve", "full"):
        sub.add_parser(name)
    grant = sub.add_parser("grant")
    grant.add_argument("url")
    grant.add_argument(
        "--edit",
        action="store_true",
        help="Permit modeling and one workspace checkpoint per server process",
    )
    grant.add_argument("--calls", type=int, default=25)
    grant.add_argument("--hours", type=int, default=2)
    args = parser.parse_args()
    root = Path.home() / "Library" / "Application Support" / "Onshape CAD Pilot"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = Ledger(root / "usage.sqlite3")
    token = root / "oauth.json"
    try:
        if args.action == "full":
            db.grant_full()
        if args.action == "grant":
            target = Target.parse(args.url)
            db.grant(target, args.edit, args.calls, args.hours)
        if args.action == "revoke":
            db.revoke()
        if args.action in ("status", "grant", "full", "revoke"):
            state = db.status()
            state.pop("id", None)
            print(json.dumps(state, indent=2))
            return
        from keyring.backends.macOS import Keyring

        store = Keyring()
        entry = ("Onshape CAD private beta", "oauth-client")
        if args.action == "logout":
            db.revoke()
            oauth.TokenStore(token).delete()
            if store.get_password(*entry):
                store.delete_password(*entry)
            print("Local access removed. Revoke the application in Onshape settings too.")
            return
        if args.action == "login":
            import sys

            if not sys.stdin.isatty():
                parser.error("Run login in Terminal.")
            pair = [input("Private OAuth client ID: ").strip(), getpass("Client secret: ").strip()]
            check_pair(*pair)
        else:
            raw = store.get_password(*entry)
            if not raw or not token.is_file():
                parser.error("Run login before serving.")
            pair = json.loads(raw)
        settings = Settings.from_env(
            {
                "ONSHAPE_OAUTH_CLIENT_ID": pair[0],
                "ONSHAPE_OAUTH_CLIENT_SECRET": pair[1],
                "ONSHAPE_OAUTH_TOKEN_FILE": str(token),
                "ONSHAPE_OUTPUT_DIR": str(root / "views"),
                "ONSHAPE_READ_ONLY": str(not db.status().get("editable", False)),
            }
        )
        if args.action == "login":
            pending = db.status()
            keep = False
            if (
                pending["active"]
                and not pending["full"]
                and not token.exists()
                and pending["used"] == 0
            ):
                target = Target(**pending["target"])
                mode = "edit" if pending["editable"] else "read"
                print(
                    f"Existing {mode} grant for https://cad.onshape.com/documents{target.base[2:]}"
                )
                print(f"Remaining budget: {pending['remaining']} calls. Original expiry applies.")
                keep = input("Type KEEP to retain this grant for the new login: ").strip() == "KEEP"
            if not keep:
                db.revoke()
            asyncio.run(
                oauth.login(
                    settings,
                    announce=lambda _: print(
                        "Complete authorization in your browser, then return here."
                    ),
                )
            )
            store.set_password(*entry, json.dumps(pair))
            if keep and db.status().get("id") == pending["id"]:
                print("Signed in. Existing grant retained.")
            else:
                print("Signed in. Choose full or restricted access before starting the server.")
            return
        transport = Pilot(db)
        if transport.full:
            staging = root / "imports"
            staging.mkdir(exist_ok=True, mode=0o700)
            os.environ.setdefault("ONSHAPE_IMPORT_DIR", str(staging))
        build_server(settings, transport=transport).run("stdio")
    except JamcpError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

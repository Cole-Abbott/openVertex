"""Interactive macOS setup for the desktop server. No grant operations over MCP."""

import asyncio
import json
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from . import oauth
from .config import Settings
from .desktop import check_pair
from .errors import InputError, JamcpError
from .pilot import Ledger, Target

ENTRY = ("Onshape CAD private beta", "oauth-client")
NAME = "onshape-pilot"
ARGS = ["-I", "-m", "onshape_jamcp.desktop", "serve"]
CALLBACK = "http://localhost:18339/callback"
DEVELOPER = "https://cad.onshape.com/user/developer"


def registration(install=False):
    cli = shutil.which("codex")
    if not cli:
        return "Codex CLI missing"

    def run(*args):
        return subprocess.run([cli, "mcp", *args], capture_output=True, text=True, timeout=10)

    r = run("get", NAME, "--json")
    if r.returncode:
        if "No MCP server named" not in r.stderr:
            return "Cannot read Codex settings"
        if not install:
            return "Ready to register"
        if run("add", NAME, "--", sys.executable, *ARGS).returncode:
            return "Registration failed"
        return registration()
    data = json.loads(r.stdout)
    t = data.get("transport") or {}
    if t.get("command") != sys.executable or t.get("args") != ARGS:
        return "Registered from another folder"
    return "Registered" if data.get("enabled") else "Disabled in Codex"


def saved(store, root):
    raw = store.get_password(*ENTRY)
    if not raw:
        return False
    pair = json.loads(raw)
    token = oauth.TokenStore(root / "oauth.json").load()
    return bool(token and token.client_id == pair[0] and token.refresh_token and pair[1])


def connect(root, db, store, pair):
    check_pair(*pair)
    # A rejected OAuth exchange must never replace a valid token or a working grant.
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        config = Settings.from_env(
            {
                "ONSHAPE_OAUTH_CLIENT_ID": pair[0],
                "ONSHAPE_OAUTH_CLIENT_SECRET": pair[1],
                "ONSHAPE_OAUTH_TOKEN_FILE": str(Path(tmp) / "oauth.json"),
            }
        )
        tokens = asyncio.run(oauth.login(config, announce=lambda _: None))
        if tokens.client_id != pair[0] or not tokens.refresh_token:
            raise InputError("Unexpected OAuth response. Check your application settings.")
        db.revoke()
        store.set_password(*ENTRY, json.dumps(pair))
        oauth.TokenStore(root / "oauth.json").save(tokens)
        if not saved(store, root):
            raise InputError("Sign-in could not be saved. Check Keychain access.")


def link(target):
    return f"https://cad.onshape.com/documents{target.base[2:]}"


def access_request(url, cap, hours):
    t = Target.parse(url.strip())
    try:
        limit, duration = int(cap), int(hours)
    except ValueError:
        raise InputError("Enter whole numbers for calls and hours.") from None
    if not 1 <= limit <= 2500 or not 1 <= duration <= 168:
        raise InputError("Choose 1–2500 requests and 1–168 hours.")
    return t, limit, duration


class Window:
    def __init__(self, win, root, store):
        self.win, self.root, self.store = win, root, store
        self.db = Ledger(root / "usage.sqlite3")
        self.busy = False
        self.connected = False
        self.reg = "Checking Codex…"
        win.title("openVertex  ·  Onshape for Codex")
        win.resizable(False, False)
        self.panel = ttk.Frame(win, padding=(28, 20))
        self.panel.pack(fill="both", expand=True)
        self.panel.columnconfigure(0, weight=1, minsize=520)
        self.home()
        self.refresh()

    def refresh(self):
        self.task(
            "Checking saved sign-in and Codex settings…",
            lambda: (saved(self.store, self.root), registration()),
            self.checked,
        )

    def checked(self, result):
        self.connected, self.reg = result
        self.home()

    def reset(self, title, hint):
        for w in self.panel.winfo_children():
            w.destroy()
        self.row = 0
        self.text("openVertex     /     PRIVATE OAUTH", 11)
        self.text(title, 21)
        self.text(hint)
        self.notice = tk.StringVar()

    def add(self, item, pad=4):
        item.grid(row=self.row, column=0, sticky="ew", pady=pad)
        self.row += 1
        return item

    def text(self, text, size=13):
        self.add(
            ttk.Label(
                self.panel,
                text=text,
                wraplength=510,
                justify="left",
                font=("Helvetica Neue", size, "bold" if size != 13 else "normal"),
            )
        )

    def field(self, title, value="", hidden=False):
        self.text(title)
        v = tk.StringVar(value=value)
        self.add(ttk.Entry(self.panel, textvariable=v, show="•" if hidden else ""))
        return v

    def actions(self, *items):
        frame = self.add(ttk.Frame(self.panel))
        for title, command in items:
            ttk.Button(
                frame, text=title, command=lambda f=command: None if self.busy else f()
            ).pack(side="left", padx=2)

    def bottom(self):
        self.add(ttk.Label(self.panel, textvariable=self.notice, wraplength=510, justify="left"))

    def task(self, note, work, done):
        if self.busy:
            return
        self.busy = True
        self.notice.set(note)
        q = queue.Queue()

        def run():
            try:
                q.put((True, work()))
            except Exception as exc:
                if isinstance(exc, JamcpError) and "401" in str(exc):
                    msg = (
                        "Onshape rejected this pair. Copy the client ID"
                        " and current secret from the same OAuth app."
                    )
                elif isinstance(exc, InputError):
                    msg = str(exc)
                elif isinstance(exc, JamcpError):
                    msg = (
                        "Authorization failed. Check the callback URL,"
                        " browser consent and port 18339."
                    )
                else:
                    msg = (
                        "Could not complete setup. Check macOS Keychain"
                        " access and Codex CLI availability."
                    )
                q.put((False, msg))

        def poll():
            if q.empty():
                self.win.after(100, poll)
                return
            ok, value = q.get()
            self.busy = False
            if ok:
                done(value)
            else:
                self.notice.set(value)

        threading.Thread(target=run, daemon=True).start()
        self.win.after(100, poll)

    def home(self):
        state = self.db.status()
        ready = (
            self.connected
            and self.reg == "Registered"
            and state["active"]
            and state["remaining"] != 0
        )
        self.reset(
            "Setup complete" if ready else "Connect Onshape to Codex",
            (
                "Private OAuth requests count toward the app"
                " owner’s allowance. Opening this window uses no Onshape API calls."
            ),
        )
        self.text(
            "1    Onshape   ·   " + ("Sign-in saved" if self.connected else "Sign-in required"), 15
        )
        self.actions(("Change sign-in" if self.connected else "Connect Onshape", self.login))
        self.text("2    Agent access", 15)
        if state.get("full"):
            self.text(f"Full access until revoked   ·   {state['used']} requests used")
        elif state["active"]:
            self.text(link(Target(**state["target"])))
            mode = "Editing" if state["editable"] else "Read only"
            expiry = time.strftime("%b %d at %H:%M", time.localtime(state["expires_utc_epoch"]))
            self.text(
                f"{mode}   ·   {state['remaining']} of {state['cap']}"
                f" requests left   ·   Expires {expiry}"
            )
        else:
            self.text("Full access covers all accessible documents with no local cap or expiry.")
        buttons = []
        if self.connected:
            if not state.get("full"):
                buttons.append(("Allow full access", self.full_access))
            buttons.append(("Restrict access", self.grant))
        if state["active"]:
            buttons.append(("Revoke access", self.revoke))
        if buttons:
            self.actions(*buttons)
        self.text("3    Codex   ·   " + self.reg, 15)
        if self.reg == "Ready to register" and self.connected and state["active"]:
            self.actions(("Register onshape-pilot", self.install))
        elif self.reg == "Codex CLI missing":
            self.text("Install the Codex CLI and reopen this window.")
        elif self.reg == "Registered from another folder":
            self.text(
                "Open the originally registered folder. This copy"
                " will not overwrite another installation."
            )
        if ready:
            self.text(
                "After changes, restart the MCP connection. Ask"
                " Codex to use only onshape-pilot and check usage_report."
            )
        self.actions(("Refresh", self.refresh), ("Close", self.win.destroy))
        self.bottom()

    def full_access(self):
        if messagebox.askyesno(
            "Allow full access?",
            "Enable all tools across documents your Onshape account and OAuth app permit? "
            "This includes edits, deletion where authorized, raw API requests, FeatureScript "
            "and local file transfers. No automatic checkpoint, local cap or expiry. "
            "Onshape quota still applies. This replaces any current grant until revoked.",
        ):
            self.db.grant_full()
            self.home()

    def revoke(self):
        if messagebox.askyesno(
            "Revoke access", "Stop future pilot calls for this grant? Your sign-in stays saved."
        ):
            self.db.revoke()
            self.home()

    def install(self):
        if messagebox.askyesno(
            "Register in Codex",
            (
                "Add onshape-pilot to this Mac’s Codex"
                " configuration? This leaves other connections enabled."
            ),
        ):
            self.task(
                "Registering…",
                lambda: registration(True),
                lambda result: self.checked((True, result)),
            )

    def login(self):
        self.reset(
            "Connect your OAuth app",
            (
                "Create a Connected Desktop App in Onshape"
                " Developer settings. Leave OAuth URL blank."
                " Select Read and Write for modeling. Include Delete only for deletion."
            ),
        )
        self.actions(
            ("Open Developer settings", lambda: webbrowser.open(DEVELOPER)),
            ("Copy redirect URL", self.copy),
        )
        self.text(CALLBACK)
        self.text(
            "Use a unique, permanent primary format such as"
            " com.yourname.cadmcp. Copy the secret when Onshape displays it."
        )
        cid = self.field("OAuth client ID")
        secret = self.field("Client secret", hidden=True)

        def go():
            pair = [cid.get().strip(), secret.get().strip()]
            try:
                check_pair(*pair)
            except InputError as e:
                self.notice.set(str(e))
                return
            if self.db.status()["active"] and not messagebox.askyesno(
                "Change sign-in",
                "A successful new sign-in will revoke the previous access grant. Continue?",
            ):
                return
            secret.set("")
            self.task(
                "Authorize in your browser and return here. This can take up to five minutes.",
                lambda: connect(self.root, self.db, self.store, pair),
                lambda _: self.checked((True, self.reg)),
            )

        self.actions(("Sign in with Onshape", go), ("Back", self.home))
        self.bottom()

    def copy(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(CALLBACK)
        self.notice.set("Redirect URL copied.")

    def grant(self):
        s = self.db.status()
        self.reset(
            "Choose a Part Studio",
            (
                "Grant access to one workspace tab. Saving a new"
                " grant replaces the current grant and starts a new local request budget."
            ),
        )
        url = self.field("Part Studio URL", link(Target(**s["target"])) if s.get("target") else "")
        edit = tk.BooleanVar(value=False)
        self.add(
            ttk.Checkbutton(
                self.panel,
                text="Allow edits and a workspace version before the first write",
                variable=edit,
            )
        )
        self.text(
            "Read only by default. Editing creates a version"
            " of every tab in the workspace once per editing process."
        )
        cap = self.field("Maximum requests", "25")
        hours = self.field("Duration in hours", "2")

        def save():
            try:
                t, n, h = access_request(url.get(), cap.get(), hours.get())
            except InputError as e:
                self.notice.set(str(e))
                return
            mode = "edits and a workspace checkpoint" if edit.get() else "read-only access"
            if messagebox.askyesno(
                "Confirm access", f"Allow {mode} for {h} hour(s), up to {n} requests?\n\n{link(t)}"
            ):
                self.db.grant(t, edit.get(), n, h)
                self.home()

        self.actions(("Review access", save), ("Back", self.home))
        self.bottom()


def main():
    from keyring.backends.macOS import Keyring

    root = Path.home() / "Library" / "Application Support" / "Onshape CAD Pilot"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    win = tk.Tk()
    Window(win, root, Keyring())
    win.mainloop()


if __name__ == "__main__":
    main()

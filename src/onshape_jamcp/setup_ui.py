"""Interactive setup for the desktop server. No grant operations over MCP."""

import asyncio
import json
import os
import queue
import secrets
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from . import oauth
from .clients import CLIENTS, registration, selected
from .config import Settings
from .desktop import check_pair
from .desktop_platform import ENTRY, STORE_HELP, credential_store, data_root
from .errors import InputError, JamcpError
from .pilot import Ledger, Target

CALLBACK = "http://localhost:18339/callback"
DEVELOPER = "https://cad.onshape.com/user/developer"


def new_primary_format():
    return "com.openvertex.local" + secrets.token_hex(6)


def application_fields(primary_format):
    """Public form values shared with the setup agent. Never include OAuth credentials."""
    return {
        "Name": f"openVertex-{primary_format[-8:]}",
        "Primary format": primary_format,
        "Summary": "Connect my local AI assistant to inspect and model in Onshape.",
        "Redirect URLs": CALLBACK,
        "Type": "Connected Desktop App",
        "OAuth URL": "Leave blank",
        "Supports collaboration": "Unchecked",
    }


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
            raise InputError("Sign-in could not be saved. " + STORE_HELP)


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
        self.primary_format = os.environ.get("OPENVERTEX_SETUP_FORMAT") or new_primary_format()
        self.connected = False
        self.client = selected()
        self.reg = "Checking settings…"
        win.title("openVertex  ·  Onshape setup")
        win.resizable(False, False)
        self.panel = ttk.Frame(win, padding=(28, 14))
        self.panel.pack(fill="both", expand=True)
        self.panel.columnconfigure(0, weight=1, minsize=520)
        self.home()
        self.refresh()

    def choose(self, key):
        self.client = key
        self.reg = "Checking settings…"
        self.home()
        self.refresh()

    def refresh(self):
        self.task(
            "Checking saved sign-in and client settings…",
            lambda: (saved(self.store, self.root), registration(client=self.client)),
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

    def add(self, item, pad=2):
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
                    msg = "Check your client installation. " + STORE_HELP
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
        label = CLIENTS[self.client]
        state = self.db.status()
        ready = (
            self.connected
            and self.reg == "Registered"
            and state["active"]
            and state["remaining"] != 0
        )
        self.reset(
            "Setup complete" if ready else f"Connect Onshape to {label}",
            (
                "Private OAuth requests count toward the app"
                " owner’s allowance. Opening this window uses no Onshape API calls."
            ),
        )
        self.actions(
            *[
                (("✓ " if key == self.client else "") + name, lambda k=key: self.choose(k))
                for key, name in CLIENTS.items()
            ]
        )
        self.text("Connected clients share this computer’s sign-in, access and request count.")
        self.text(
            "1    Onshape   ·   " + ("Sign-in saved" if self.connected else "Sign-in required"), 15
        )
        if not self.connected:
            self.text("Start here to create a private OAuth app or use an existing one.")
        if self.connected:
            self.actions(("Change sign-in", self.login), ("Sign out locally", self.sign_out))
        else:
            self.actions(("Connect Onshape", self.login))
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
            self.text(
                "Choose full access for everyday modeling across documents, with no local cap "
                "or expiry. Choose Restrict access for one Part Studio with limits."
            )
        buttons = []
        if self.connected:
            if not state.get("full"):
                buttons.append(("Allow full access", self.full_access))
            buttons.append(("Restrict access", self.grant))
        if state["active"]:
            buttons.append(("Revoke access", self.revoke))
        if buttons:
            self.actions(*buttons)
        self.text(f"3    {label}   ·   " + self.reg, 15)
        if self.reg == "Ready to register" and self.connected and state["active"]:
            self.text(f"Register once to add openVertex to {label} as onshape-pilot.")
            self.actions(("Register onshape-pilot", self.install))
        elif self.reg.endswith("CLI missing"):
            self.text(f"Ask your agent to locate the {label} CLI, then reopen setup.")
        elif self.reg == "Registered from another folder":
            self.text(
                "Open the originally registered folder. This copy"
                " will not overwrite another installation."
            )
        if ready:
            self.text(
                f"Return to chat and ask your agent to verify openVertex and walk you through "
                f"CAD preferences. If {label} cannot "
                f"see onshape-pilot, check MCP settings or reopen {label}."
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

    def sign_out(self):
        if not messagebox.askyesno(
            "Sign out on this computer?",
            "Revoke local access for all clients and remove the saved sign-in and keys? "
            "Files and usage history remain. Revoke the app in Onshape → My account → "
            "Applications to end remote authorization.",
        ):
            return

        def clear():
            self.db.revoke()
            oauth.TokenStore(self.root / "oauth.json").delete()
            if self.store.get_password(*ENTRY):
                self.store.delete_password(*ENTRY)
            return False, self.reg

        self.task("Removing local credentials…", clear, self.checked)

    def revoke(self):
        if messagebox.askyesno(
            "Revoke access",
            "Stop local access? Your sign-in stays saved. To revoke Onshape authorization too, "
            "open My account → Applications in Onshape.",
        ):
            self.db.revoke()
            self.home()

    def install(self):
        if messagebox.askyesno(
            f"Register in {CLIENTS[self.client]}",
            (
                f"Add onshape-pilot to this computer’s {CLIENTS[self.client]}"
                " configuration? This leaves other connections enabled."
            ),
        ):
            self.task(
                "Registering…",
                lambda: registration(True, self.client),
                lambda result: self.checked((True, result)),
            )

    def login(self):
        self.reset(
            "Create your private Onshape app",
            "In Developer settings, open OAuth applications → Create new OAuth application. "
            "If you already have an app, check its type and redirect URL, then use your keys.",
        )
        self.actions(
            ("Open Developer settings", lambda: webbrowser.open(DEVELOPER)),
            ("I already have keys", self.credentials),
        )
        grid = self.add(ttk.Frame(self.panel))
        grid.columnconfigure(1, weight=1)
        for row, (label, value) in enumerate(application_fields(self.primary_format).items()):
            ttk.Label(grid, text=label, font=("Helvetica Neue", 12, "bold")).grid(
                row=row, column=0, sticky="w", padx=(0, 10), pady=2
            )
            ttk.Label(grid, text=value, wraplength=280, justify="left").grid(
                row=row, column=1, sticky="w", pady=2
            )
            if label in {"Name", "Primary format", "Summary", "Redirect URLs"}:
                ttk.Button(
                    grid, text="Copy", width=6, command=lambda k=label, v=value: self.copy(k, v)
                ).grid(row=row, column=2)
        self.text(
            "Copy the full Name. If Onshape reports a duplicate, change only the Name suffix. "
            "Keep the generated Primary format."
        )
        self.text("Permissions for modeling", 15)
        self.text(
            "Check document Read and Write. For inspection only, "
            "check Read alone. Leave profile, deletion, purchases and sharing off unless needed."
        )
        self.text(
            "Click Next here before you click Create application in Onshape. "
            "Onshape shows the secret only once."
        )
        self.actions(("Next · Enter keys", self.credentials), ("Back", self.home))
        self.bottom()

    def credentials(self):
        self.reset(
            "Enter keys from the same OAuth app",
            "In Onshape, click Create application if you are setting up a new app. "
            "Paste both values here only. Keep them out of chat.",
        )
        self.text("1    Copy the secret before closing the Onshape dialog.", 15)
        secret = self.field("OAuth secret key", hidden=True)
        self.text("2    Open your app → Keys and secret. Copy the client identifier.", 15)
        cid = self.field("OAuth client ID")
        self.text(
            "Keep any trailing = characters. Use the original values without quotes. "
            "If you lost the secret, check your password manager before replacing it."
        )
        self.text("3    Sign in below and authorize in the browser.", 15)
        self.text("Return here and wait for Sign-in saved. Unlock your keyring if prompted.")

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
            self.task(
                "Authorize in your browser and return here. This can take up to five minutes.",
                lambda: connect(self.root, self.db, self.store, pair),
                lambda _: self.checked((True, self.reg)),
            )

        self.actions(("Sign in with Onshape", go), ("Back to app settings", self.login))
        self.bottom()

    def copy(self, label, value):
        self.win.clipboard_clear()
        self.win.clipboard_append(value)
        self.notice.set(f"{label} copied. Paste into the matching Onshape field.")

    def grant(self):
        s = self.db.status()
        self.reset(
            "Choose a Part Studio",
            (
                "Open the Part Studio in a workspace and copy the browser URL. "
                "Version links cannot be edited. Saving a new"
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
        cap = self.field("Maximum requests · 1–2500, including failed calls and retries", "25")
        hours = self.field("Duration in hours · 1–168, starting at confirmation", "2")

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
    root = data_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    win = tk.Tk()
    try:
        store = credential_store()
    except JamcpError as exc:
        win.withdraw()
        messagebox.showerror("openVertex · Credential store unavailable", str(exc), parent=win)
        win.destroy()
        return
    Window(win, root, store)
    win.mainloop()


if __name__ == "__main__":
    main()

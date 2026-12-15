"""Local desktop storage shared by setup, account management and the MCP server."""

import os
import sys
from pathlib import Path

from .errors import ConfigError

# Keep existing macOS installations and credentials working across upgrades.
ENTRY = ("Onshape CAD private beta", "oauth-client")
LINUX = sys.platform == "linux"
STORE_HELP = (
    "Unlock your desktop keyring and check that Secret Service is running in this D-Bus "
    "session (for example, GNOME Keyring)."
    if LINUX
    else "Allow openVertex to access the macOS login Keychain."
)

if sys.platform == "win32":
    STORE_HELP = "Check Windows Credential Manager access in your signed-in desktop account."


def data_root():
    if LINUX:
        base = Path(os.environ.get("XDG_DATA_HOME", ""))
        if not base.is_absolute():
            base = Path.home() / ".local" / "share"
        return base / "openvertex"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", ""))
        if not base.is_absolute():
            base = Path.home() / "AppData" / "Local"
        return base / "openVertex"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Onshape CAD Pilot"
    raise ConfigError("openVertex desktop requires macOS, Linux or Windows.")


def session_env():
    """Forward only desktop paths and session variables needed by the stdio child."""
    if not LINUX and sys.platform == "win32":
        names = ("LOCALAPPDATA", "USERPROFILE")
        return {key: os.environ[key] for key in names if os.environ.get(key)}
    if not LINUX:
        return {}
    names = (
        "XDG_DATA_HOME",
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
        "DISPLAY",
        "WAYLAND_DISPLAY",
    )
    return {key: os.environ[key] for key in names if os.environ.get(key)}


def credential_store():
    """Use only the explicit OS backend. Never fall back to a plaintext keyring."""
    if not LINUX and sys.platform == "win32":
        try:
            from keyring.backends.Windows import WinVaultKeyring

            if WinVaultKeyring.priority > 0:
                store = WinVaultKeyring()
                store.persist = "local machine"
                return store
        except (ImportError, RuntimeError, OSError):
            pass
        raise ConfigError(STORE_HELP)
    if not LINUX:
        from keyring.backends.macOS import Keyring

        return Keyring()

    from keyring.backends.SecretService import Keyring

    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        # Some MCP clients forward HOME and PATH only. Try the user's session bus.
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        bus = runtime / "bus"
        if runtime.is_absolute() and bus.is_socket() and bus.stat().st_uid == os.getuid():
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus}"
    try:
        if Keyring.priority > 0:
            return Keyring()
    except RuntimeError:
        pass
    raise ConfigError(STORE_HELP)

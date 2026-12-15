from types import SimpleNamespace

import pytest

from onshape_jamcp import agent_setup, desktop_platform
from onshape_jamcp.errors import ConfigError


def test_data_locations(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(desktop_platform, "LINUX", True)
    for invalid in ("", "relative"):
        monkeypatch.setenv("XDG_DATA_HOME", invalid)
        assert desktop_platform.data_root() == tmp_path / ".local/share/openvertex"
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "custom"))
    assert desktop_platform.data_root() == tmp_path / "custom/openvertex"
    monkeypatch.setattr(desktop_platform, "LINUX", False)
    monkeypatch.setattr(desktop_platform, "sys", SimpleNamespace(platform="darwin"))
    expected = tmp_path / "Library/Application Support/Onshape CAD Pilot"
    assert desktop_platform.data_root() == expected


def test_stdio_forwards_session_only(monkeypatch):
    monkeypatch.setattr(desktop_platform, "LINUX", True)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/example/bus")
    monkeypatch.setenv("ONSHAPE_SECRET_KEY", "fake")
    env = desktop_platform.session_env()
    assert env["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/example/bus"
    assert "ONSHAPE_SECRET_KEY" not in env


def test_headless_open(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_setup, "LINUX", True)
    monkeypatch.setattr(agent_setup, "ROOT", tmp_path)
    monkeypatch.setattr(agent_setup, "registration", lambda: "Ready to register")
    monkeypatch.delenv("DISPLAY", raising=False)
    assert "XWayland" in agent_setup.run("open")["error"]


def test_no_plaintext_fallback(monkeypatch):
    from keyring.backends import SecretService

    monkeypatch.setattr(desktop_platform, "LINUX", True)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/example/bus")
    monkeypatch.setattr(SecretService, "Keyring", SimpleNamespace(priority=0))
    with pytest.raises(ConfigError):
        desktop_platform.credential_store()


def test_windows_data_and_session(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop_platform, "LINUX", False)
    monkeypatch.setattr(desktop_platform, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", "relative")
    assert desktop_platform.data_root() == tmp_path / "AppData/Local/openVertex"
    local = tmp_path / "Local Data"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    assert desktop_platform.data_root() == local / "openVertex"
    assert desktop_platform.session_env() == {
        "LOCALAPPDATA": str(local),
        "USERPROFILE": str(tmp_path),
    }


def test_windows_keyring_is_machine_local(monkeypatch):
    from keyring.backends import Windows

    class FakeVault:
        priority = 5

    monkeypatch.setattr(desktop_platform, "LINUX", False)
    monkeypatch.setattr(desktop_platform, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(Windows, "WinVaultKeyring", FakeVault)
    assert desktop_platform.credential_store().persist == "local machine"
    FakeVault.priority = 0
    with pytest.raises(ConfigError):
        desktop_platform.credential_store()


def test_windows_window_launch(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_setup, "ROOT", tmp_path)
    monkeypatch.setattr(agent_setup, "LINUX", False)
    monkeypatch.setattr(agent_setup, "registration", lambda: "Ready to register")
    monkeypatch.setattr(
        agent_setup, "sys", SimpleNamespace(platform="win32", executable="python.exe")
    )
    monkeypatch.setattr(agent_setup.time, "sleep", lambda _: None)

    def launch(command, **kwargs):
        assert command == ["python.exe", "-I", "-m", "onshape_jamcp.setup_ui"]
        assert kwargs["creationflags"] == 0x08000000
        assert not kwargs["start_new_session"]
        return SimpleNamespace(poll=lambda: None)

    monkeypatch.setattr(agent_setup.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(agent_setup.subprocess, "Popen", launch)
    assert agent_setup.run("open")["window_started"]


@pytest.mark.skipif(desktop_platform.sys.platform != "win32", reason="Native Windows launcher")
def test_windows_native_setup(tmp_path, monkeypatch):
    import json
    import subprocess
    from pathlib import Path

    from onshape_jamcp.clients import ARGS, NAME

    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local Data"))

    def run(action):
        return subprocess.check_output(
            ["cmd.exe", "/d", "/c", r"scripts\agent-setup.cmd", action, "cursor"],
            cwd=root,
            text=True,
            timeout=30,
        )

    assert "environment:" in run("check")
    assert desktop_platform.credential_store().__class__.__name__ == "WinVaultKeyring"
    python = root / ".venv/Scripts/python.exe"
    if python.exists():
        server = json.loads(run("config"))["mcpServers"][NAME]
        assert Path(server["command"]) == python
        assert server["args"] == ARGS
        assert json.loads(run("status"))["next"] == "sign_in"

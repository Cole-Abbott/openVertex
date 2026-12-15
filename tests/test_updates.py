import hashlib
import io
import json
import zipfile

import pytest

from onshape_jamcp import updates as u


def test_channels():
    releases = [
        {"tag_name": tag} for tag in ["v0.2.0-beta.9", "v0.2.0-beta.10", "v0.1.0", "invalid"]
    ]
    releases.append({"tag_name": "v5.0.0", "draft": True})
    assert u.select(releases, "beta")["latest"] == "v0.2.0-beta.10"
    assert u.select(releases, "stable")["latest"] == "v0.1.0"
    assert u.key("v0.2.0") > u.key("v0.2.0-beta.10")


@pytest.mark.parametrize("offline", [True, False])
def test_cache_and_opt_out(monkeypatch, tmp_path, offline):
    root = tmp_path / "app"
    calls = []

    def fetch(*args):
        calls.append(args)
        if offline:
            raise OSError()
        return json.dumps([{"tag_name": "v0.2.0-beta.4"}])

    monkeypatch.setattr(u, "fetch", fetch)
    now = 100
    monkeypatch.setattr(u.time, "time", lambda: now)
    for _ in range(2):
        info = u.check(root, "v0.2.0-beta.3")
        assert info["available"] is not offline
    assert len(calls) == 1
    now += u.DAY
    u.check(root, "v0.2.0-beta.3")
    assert len(calls) == 2
    now += u.DAY
    u.write(u.storage(root) / "settings.json", {"enabled": False})
    assert not u.check(root, "v0.2.0-beta.3")["notifications"]
    assert len(calls) == 2


def test_archive(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../outside", b"fail")
    data = buf.getvalue()
    with pytest.raises(u.UpdateError, match="digest"):
        u.unpack(data, "wrong", tmp_path / "stage")
    with pytest.raises(u.UpdateError, match="Unsafe"):
        u.unpack(data, "sha256:" + hashlib.sha256(data).hexdigest(), tmp_path / "stage")
    assert not (tmp_path / "outside").exists()


def test_restore_after_failed_probe(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    (root / "old").write_text("original")
    stage = u.storage(root) / "stage"
    stage.mkdir(parents=True)

    def fail(*a, **kw):
        assert not (root / "old").exists()
        raise u.UpdateError("test")

    monkeypatch.setattr(u, "probe", fail)
    with pytest.raises(u.UpdateError, match="test"):
        u.activate(root, stage, "v1.0.0")
    assert (root / "old").read_text() == "original"


def test_requires_approval(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(u.sys, "argv", ["installer", "install", "--root", str(tmp_path / "new")])
    assert u.main() == 1
    assert "approves" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())

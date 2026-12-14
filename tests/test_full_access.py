import asyncio
import time

import httpx
import pytest
from mcp import Client

from onshape_jamcp.app import App
from onshape_jamcp.config import Settings
from onshape_jamcp.errors import ConfigError
from onshape_jamcp.pilot import Ledger, Pilot, Target
from onshape_jamcp.server import build_server

T = Target("a" * 24, "b" * 24, "c" * 24)
SETTINGS = Settings.from_env({"ONSHAPE_ACCESS_KEY": "mock", "ONSHAPE_SECRET_KEY": "mock"})


def test_no_implicit_upgrade_or_expiry(tmp_path, monkeypatch):
    db = Ledger(tmp_path / "db")
    db.grant(T, False, 2, 1)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 7200)
    with pytest.raises(ConfigError):
        Pilot(db)
    db.grant_full()
    key = db.status()["id"]
    monkeypatch.setattr(time, "time", lambda: now + 365 * 86400)
    for _ in range(26):
        db.reserve(key)
    state = Ledger(db.path).status()
    assert state["full"] and state["used"] == 26
    assert state["target"] is state["remaining"] is state["expires_utc_epoch"] is None
    db.revoke()
    with pytest.raises(ConfigError):
        db.reserve(key)


async def test_full_access_and_downgrade(tmp_path):
    db = Ledger(tmp_path / "db")
    db.grant_full()
    log = []

    def handle(req):
        log.append((req.method, req.url.path))
        if req.url.path.endswith("/elements"):
            return httpx.Response(
                200, json=[{"id": T.element_id, "elementType": "PARTSTUDIO", "name": "Tab"}]
            )
        if req.url.path.endswith("/features"):
            return httpx.Response(200, json={"features": [{"featureId": "X", "name": "Plate"}]})
        if "/parts/" in req.url.path:
            return httpx.Response(200, json=[{"partId": "P", "name": "Plate"}])
        return httpx.Response(200, json={"ok": True})

    server = build_server(SETTINGS, transport=Pilot(db, httpx.MockTransport(handle)))
    async with Client(server) as client:
        assert (await client.call_tool("studio_audit", {})).is_error
        report = (await client.call_tool("studio_audit", vars(T))).structured_content
        assert report["features"][0]["feature_id"] == "X" and report["parts"][0]["part_id"] == "P"
        assert len(log) == 3
        assert not (
            await client.call_tool("list_parts", {**vars(T), "document_id": "f" * 24})
        ).is_error
        args = {"method": "DELETE", "path": "/partstudios" + T.base + "/features/featureid/X"}
        assert not (await client.call_tool("onshape_api_request", args)).is_error
        assert len(log) == 5 and log[-1][0] == "DELETE"
        db.grant(T, False, 5, 1)
        assert (await client.call_tool("onshape_api_request", args)).is_error
        assert len(log) == 5 and db.status()["local_attempts"] == 5


async def test_document_and_screenshot_reuse_ids(tmp_path):
    db = Ledger(tmp_path / "db")
    db.grant_full()

    def handle(req):
        path = req.url.path
        if path.endswith("/elements"):
            return httpx.Response(200, json=[{"id": T.element_id, "elementType": "PARTSTUDIO"}])
        if path.endswith("/shadedviews"):
            return httpx.Response(200, json={"images": ["YWJj"]})
        return httpx.Response(
            200, json={"id": T.document_id, "defaultWorkspace": {"id": T.workspace_id}}
        )

    settings = Settings.from_env(
        {
            "ONSHAPE_ACCESS_KEY": "mock",
            "ONSHAPE_SECRET_KEY": "mock",
            "ONSHAPE_OUTPUT_DIR": str(tmp_path),
        }
    )
    async with Client(
        build_server(settings, transport=Pilot(db, httpx.MockTransport(handle)))
    ) as client:
        assert not (await client.call_tool("get_document", {"document_id": T.document_id})).is_error
        args = {"document_id": T.document_id, "element_id": T.element_id}
        response = await client.call_tool("capture_screenshot", args)
        assert not response.is_error, response.content
        assert db.status()["used"] == 3


async def test_parallel_catalog_and_refresh():
    app = App(SETTINGS)
    calls = []

    async def load():
        calls.append(1)
        await asyncio.sleep(0)
        return len(calls)

    assert await asyncio.gather(*(app.cached("spec", 300, load) for _ in range(5))) == [1] * 5
    assert await app.cached("spec", 300, load, fresh=True) == 2


def test_window_requires_confirmation_and_can_revoke(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from onshape_jamcp import setup_ui as ui

    window = SimpleNamespace(db=Ledger(tmp_path / "db"), home=lambda: None)
    window.db.grant(T, False, 4, 1)
    replies = iter([False, True, True])
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda *args: next(replies))
    ui.Window.full_access(window)
    assert window.db.status()["remaining"] == 4
    ui.Window.full_access(window)
    assert window.db.status()["full"]
    ui.Window.revoke(window)
    assert not window.db.status()["active"]


async def test_restricted_audit_rejects_other_tab(tmp_path):
    db = Ledger(tmp_path / "db")
    db.grant(T, False, 4, 1)
    pilot = Pilot(db, httpx.MockTransport(lambda _: httpx.Response(403)))
    async with Client(build_server(SETTINGS, transport=pilot)) as client:
        assert (
            await client.call_tool("studio_audit", {**vars(T), "element_id": "f" * 24})
        ).is_error
        assert db.status()["used"] == 0


async def test_export_poll_backoff(monkeypatch):
    from types import SimpleNamespace

    from onshape_jamcp.tools import output

    pauses = []

    async def sleep(seconds):
        pauses.append(seconds)

    async def get(path, **kwargs):
        if path.endswith("/externaldata/file"):
            return b"file"
        if len(pauses) == 5:
            return {"requestState": "DONE", "resultExternalDataIds": ["file"]}
        return {"requestState": "ACTIVE"}

    monkeypatch.setattr(output.asyncio, "sleep", sleep)
    app = SimpleNamespace(client=SimpleNamespace(get=get))
    assert (
        await output._download_translation(
            app, T.document_id, {"id": "test", "requestState": "ACTIVE"}
        )
        == b"file"
    )
    assert pauses == [1, 2, 4, 8, 8]

import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from mcp import Client

from onshape_jamcp.config import Settings
from onshape_jamcp.errors import ConfigError, InputError
from onshape_jamcp.pilot import EDIT, READ, Ledger, Pilot, Target, audit
from onshape_jamcp.server import build_server

T = Target("a" * 24, "b" * 24, "c" * 24)
URL = "https://cad.onshape.com/documents" + T.base[2:]
BASE = vars(T)


def test_url():
    assert Target.parse(URL + "?mode=test") == T
    for u in [URL.replace("/w/", "/v/"), URL.replace(".com", ".com.evil"), URL + "/x"]:
        with pytest.raises(InputError):
            Target.parse(u)


def test_concurrent(tmp_path):
    path = tmp_path / "budget"
    db = Ledger(path)
    db.grant(T, True, 5, 1)
    key = db.status()["id"]

    def attempt(i):
        try:
            Ledger(path).reserve(key)
        except ConfigError:
            return 0
        return 1

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(attempt, range(20))) == 5
    db.grant(T, False, 9, 1)
    assert db.status()["local_attempts"] == 5 and attempt(0) == 0


def setup(tmp_path, write=True, cap=20, fail=False):
    db = Ledger(tmp_path / "budget")
    db.grant(T, write, cap, 1)
    log = []

    def handle(req):
        path = req.url.path
        log.append(path.split("/")[-1])
        if path.endswith("/versions"):
            assert json.loads(req.content)["workspaceId"] == T.workspace_id
            return (
                httpx.Response(403, json={"message": "denied"})
                if fail
                else httpx.Response(200, json={"id": "saved"})
            )
        if path.endswith("/elements"):
            return httpx.Response(
                200, json=[{"id": T.element_id, "elementType": "PARTSTUDIO", "name": "Keep me"}]
            )
        if path.endswith("/sketches"):
            return httpx.Response(
                200, json={"sketches": [{"featureId": "F", "sketchSolveStatus": "WELL_DEFINED"}]}
            )
        if path.endswith("/features"):
            return httpx.Response(
                200, json={"feature": {"featureId": "F"}, "featureState": {"featureStatus": "OK"}}
            )
        if "/parts/" in path:
            return httpx.Response(200, json=[])
        raise AssertionError(path)

    pilot = Pilot(db, httpx.MockTransport(handle))
    settings = Settings.from_env({"ONSHAPE_ACCESS_KEY": "fake", "ONSHAPE_SECRET_KEY": "fake"})
    return db, log, pilot, build_server(settings, transport=pilot)


@pytest.mark.parametrize("write", [True, False])
async def test_catalog_and_scope(tmp_path, write):
    db, log, pilot, s = setup(tmp_path, write)
    async with Client(s) as c:
        tools = {t.name for t in (await c.list_tools()).tools}
        assert tools == (READ | EDIT if write else READ)
        assert (await c.call_tool("usage_report", {})).structured_content["remaining"] == 20
        assert (await c.call_tool("list_parts", {**BASE, "element_id": "d" * 24})).is_error
        assert not log
        assert not (await c.call_tool("list_parts", BASE)).is_error
        db.revoke()
        assert (await c.call_tool("list_parts", BASE)).is_error
        assert len(log) == 1


async def test_checkpoint(tmp_path):
    db, log, pilot, s = setup(tmp_path)
    async with Client(s) as c:
        for _ in range(2):
            r = await c.call_tool(
                "create_sketch",
                {
                    **BASE,
                    "plane": "JDC",
                    "shapes": [{"type": "rectangle", "corner1": [0, 0], "corner2": [30, 40]}],
                },
            )
            assert not r.is_error, r.content
            assert r.structured_content["solver_verified"]
        assert log == ["elements", "versions", "features", "sketches", "features", "sketches"]
        assert db.status()["used"] == 6
        assert (await c.call_tool("rename", {**BASE, "name": "Changed"})).is_error
        assert log[-1] == "elements"


async def test_failure(tmp_path):
    db, log, pilot, s = setup(tmp_path, fail=True)
    async with Client(s) as c:
        for _ in range(2):
            r = await c.call_tool(
                "create_sketch",
                {**BASE, "plane": "JDC", "shapes": [{"type": "point", "position": [10, 20]}]},
            )
            assert r.is_error
        assert log == ["elements", "versions"]


async def test_transport(tmp_path):
    db, log, pilot, s = setup(tmp_path, cap=1)
    async with httpx.AsyncClient(transport=pilot) as c:
        url = "https://cad.onshape.com/api/v17/parts" + T.base
        for u in [url.replace(".com", ".com.evil"), url.replace("/w/", "/v/"), url + "/other"]:
            with pytest.raises(ConfigError):
                await c.get(u)
        with pytest.raises(ConfigError):
            await c.delete(url)
        await c.get(url)
        with pytest.raises(ConfigError):
            await c.get(url)
        assert len(log) == 1


def test_audit():
    out = audit(
        {"name": "Part Studio 1"},
        [{"name": "Part 1", "partId": "x"}, {"name": "Plate", "partId": "y"}],
        {
            "features": [
                {
                    "name": "Rib centerline",
                    "featureType": "newSketch",
                    "entities": [{"entityId": "line1"}],
                }
            ]
        },
    )
    assert out["needs_tab_name"] and out["unnamed_parts"] == ["x"]
    assert out["sketches"][0]["no_local_constraints"] == ["line1"]


@pytest.mark.parametrize("end,direction", [([46, 0], "HORIZONTAL"), ([0, 24], "VERTICAL")])
def test_rib_constraints(end, direction):
    from onshape_jamcp.sketch import Line, build_sketch_feature
    from onshape_jamcp.units import METRIC

    line = Line(type="line", start=[0, 0], end=end)
    cs = build_sketch_feature("Rib", "Plane", [line], METRIC)["feature"]["constraints"]
    assert [c["constraintType"] for c in cs] == ["FIX", direction, "LENGTH"]
    assert cs[-1]["parameters"][-1]["expression"] == f"{max(end)} mm"


async def test_block_raw_or_wrong_kind(tmp_path):
    db, log, pilot, s = setup(tmp_path)
    async with Client(s) as c:
        for args in [
            {"feature_type": "deleteBodies"},
            {"feature_type": "rib", "raw_parameters": {"a": {}}},
        ]:
            r = await c.call_tool(
                "prepare_native", {**BASE, **args, "name": "Test", "parameters": {}}
            )
            assert r.is_error and not log


async def test_oauth_refresh_and_audit(tmp_path):
    from onshape_jamcp.oauth import Tokens, TokenStore

    db = Ledger(tmp_path / "budget")
    db.grant(T, False, 3, 1)
    store = TokenStore(tmp_path / "oauth.json")
    store.save(Tokens("expired", "refresh", 0, "test-app"))
    settings = Settings.from_env(
        {
            "ONSHAPE_OAUTH_CLIENT_ID": "test-app",
            "ONSHAPE_OAUTH_CLIENT_SECRET": "mock-secret",
            "ONSHAPE_OAUTH_TOKEN_FILE": str(tmp_path / "oauth.json"),
            "ONSHAPE_READ_ONLY": "true",
        }
    )

    def handle(req):
        if req.url.host == "oauth.onshape.com":
            assert req.url.path == "/oauth/token"
            return httpx.Response(
                200, json={"access_token": "fresh", "refresh_token": "new", "expires_in": 3600}
            )
        assert req.headers["Authorization"] == "Bearer fresh"
        if req.url.path.endswith("/elements"):
            return httpx.Response(
                200, json=[{"id": T.element_id, "elementType": "PARTSTUDIO", "name": "Test plate"}]
            )
        if req.url.path.endswith("/features"):
            return httpx.Response(200, json={"features": [], "featureStates": {}})
        return httpx.Response(200, json=[{"name": "Part 1", "partId": "P"}])

    async with Client(
        build_server(settings, transport=Pilot(db, httpx.MockTransport(handle)))
    ) as client:
        report = await client.call_tool("studio_audit", {})
        assert report.structured_content["unnamed_parts"] == ["P"]
        assert db.status()["remaining"] == 0
        assert store.load().refresh_token == "new"
        assert (await client.call_tool("list_parts", BASE)).is_error


async def test_expiry_and_redirect(tmp_path, monkeypatch):
    import time

    db = Ledger(tmp_path / "grant")
    db.grant(T, False, 3, 1)
    pilot = Pilot(
        db,
        httpx.MockTransport(
            lambda req: httpx.Response(307, headers={"location": "https://example.com/"})
        ),
    )
    async with httpx.AsyncClient(transport=pilot, follow_redirects=True) as c:
        with pytest.raises(ConfigError, match="redirect"):
            await c.get("https://cad.onshape.com/api/v17/parts" + T.base)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 3700)
    with pytest.raises(ConfigError):
        pilot.current()
    assert db.status()["local_attempts"] == 1


def test_oauth_paste_check():
    from onshape_jamcp.desktop import check_pair

    check_pair("client=", "secret+/=")
    for value in ("client=", "", "secret%3D", "secret\x1b[201~", "abc def", '"secret"'):
        with pytest.raises(InputError):
            check_pair("client=", value)


def test_axis_relation_alone_is_flagged():
    line = {
        "entityId": "line1",
        "startPointId": "line1.start",
        "geometry": {"btType": "BTCurveGeometryLine-117"},
    }
    constraint = {
        "constraintType": "HORIZONTAL",
        "parameters": [{"parameterId": "localFirst", "value": "line1.start"}],
    }
    f = {"featureType": "newSketch", "entities": [line], "constraints": [constraint]}
    result = audit({}, [], {"features": [f]})["sketches"][0]
    assert result["only_directional_relations"] == ["line1"]
    assert result["solver_verified"] is False

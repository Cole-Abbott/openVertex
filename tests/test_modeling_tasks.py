import json
import math
from collections import Counter

import httpx
import pytest
from mcp import Client

from fake_onshape import DID, EID, WID
from onshape_jamcp import sketch
from onshape_jamcp.config import Settings
from onshape_jamcp.errors import InputError
from onshape_jamcp.pilot import Ledger, Pilot, Target
from onshape_jamcp.server import build_server
from onshape_jamcp.units import METRIC

T = Target(DID, WID, EID)
SETTINGS = Settings.from_env({"ONSHAPE_ACCESS_KEY": "mock", "ONSHAPE_SECRET_KEY": "mock"})
SLOTS = [
    {"type": "slot", "width": 2.35, "travel": 1.85, "start": p, "axis": axis}
    for p, axis in [
        ([-14.925, 12], "x"),
        ([-2.925, 12], "x"),
        ([-8, 5.075], "y"),
        ([-8, 17.075], "y"),
    ]
]


def build(shape):
    return sketch.build_sketch_feature(
        "Test", "JDC", [shape], METRIC, {"width": 0.004, "travel": 0.008, "r": 0.002}
    )["feature"]


def kinds(feat):
    return Counter(c["constraintType"] for c in feat["constraints"])


async def call(client, name, **args):
    result = await client.call_tool(name, args)
    assert not result.is_error, result.content
    return result.structured_content


async def test_single_sketch_slot_plate(make_server, fake):
    async with Client(make_server()) as client:
        await call(client, "usage_report", action="start")
        shapes = [{"type": "rectangle", "corner1": [-20, 0], "width": 40, "height": 24}, *SLOTS]
        result = await call(client, "create_sketch", **vars(T), plane="JDC", shapes=shapes)
        assert result["solver_verified"]
        await call(
            client,
            "extrude",
            **vars(T),
            operation="new",
            part_name="Slotted plate",
            depth=3,
            sketch_feature_id=result["feature_id"],
        )
        report = await call(client, "usage_report", action="finish")
        assert report["task"]["by_tool"]["create_sketch"] == 2
        assert report["task"]["attempts"] == len(fake.requests)
    calls = fake.calls("POST", "/features$")
    plate, solid = [json.loads(c.content)["feature"] for c in calls]
    assert len(plate["entities"]) == 20
    assert kinds(plate)["TANGENT"] == 16
    assert kinds(plate)["FIX"] == 5
    assert kinds(plate)["RADIUS"] == 4
    assert kinds(plate)["LENGTH"] == 6
    assert len({c["entityId"] for c in plate["constraints"]}) == len(plate["constraints"])
    query = next(p for p in solid["parameters"] if p["parameterId"] == "entities")["queries"][0]
    assert query["filterInnerLoops"] and result["feature_id"] in query["queryString"]


def test_slot_driving_variables():
    s = sketch.Slot(type="slot", start=[0, 0], width="#width", travel="#travel", axis="y")
    assert sketch.referenced_variables([s]) == {"width", "travel"}
    f = build(s)
    assert f["entities"][1]["geometry"]["yCenter"] == pytest.approx(0.008)
    assert f["entities"][1]["geometry"]["radius"] == pytest.approx(0.002)
    assert [c["parameters"][-1]["expression"] for c in f["constraints"][-2:]] == [
        "#travel",
        "#width / 2",
    ]
    with pytest.raises(InputError):
        build(s.model_copy(update={"width": -1}))


@pytest.mark.parametrize("reverse", [True, False])
def test_tangent_profile(reverse):
    points = [[0, 0], [30, 0], [30, 10], [12, 10], [12, 20], [0, 20]]
    radii = [0, 2, 0, "#r", 0, 0]
    if reverse:
        points.reverse()
        radii.reverse()
    s = sketch.Profile(type="profile", points=points, radii=radii)
    assert sketch.referenced_variables([s]) == {"r"}
    f = build(s)
    assert kinds(f)["LENGTH"] == 4 and kinds(f)["FIX"] == 1
    assert kinds(f)["TANGENT"] == 4 and kinds(f)["RADIUS"] == 2
    assert sum(e["isConstruction"] for e in f["entities"]) == 6
    ends = {}
    for e in f["entities"]:
        g = e["geometry"]
        for tip in ("start", "end"):
            t = e[tip + "Param"]
            if "radius" in g:
                pos = (
                    g["xCenter"] + g["radius"] * math.cos(t),
                    g["yCenter"] + g["radius"] * math.sin(t),
                )
            else:
                pos = (g["pntX"] + t * g["dirX"], g["pntY"] + t * g["dirY"])
            ends[e[tip + "PointId"]] = pos
    for c in f["constraints"]:
        if c["constraintType"] == "COINCIDENT":
            a, b = [p["value"] for p in c["parameters"]]
            if b in ends:
                assert ends[a] == pytest.approx(ends[b])


@pytest.mark.parametrize(
    ("points", "radii"),
    [
        ([[0, 0], [4, 0], [4, 4], [0, 4]], [2, 2, 0, 0]),
        ([[0, 0], [4, 0], [4, 4]], [1]),
        ([[0, 0], [4, 4], [0, 4], [4, 0]], None),
        ([[0, 0], [4, 0], [4, 4], [0, 0]], None),
    ],
)
def test_invalid_profiles(points, radii):
    with pytest.raises(InputError):
        build(sketch.Profile(type="profile", points=points, radii=radii))


@pytest.mark.parametrize("full", [True, False])
async def test_audit_and_usage(tmp_path, full):
    target = Target(DID, "b" * 24, EID)
    db = Ledger(tmp_path / "db")
    if full:
        db.grant_full()
    else:
        db.grant(target, False, 4, 1)
    requests = []

    def handle(req):
        path = req.url.path
        requests.append(path)
        if path.endswith("/elements"):
            return httpx.Response(
                200, json=[{"id": EID, "elementType": "PARTSTUDIO", "name": "Base"}]
            )
        if path.endswith("/features"):
            return httpx.Response(
                200,
                json={
                    "features": [
                        {"featureId": i, "featureType": "newSketch", "name": "Same"} for i in "ABC"
                    ]
                },
            )
        if path.endswith("/sketches"):
            return httpx.Response(
                200,
                json={
                    "sketches": [
                        {"featureId": "B", "sketchSolveStatus": "UNDER_DEFINED"},
                        {"featureId": "A", "sketchSolveStatus": "WELL_DEFINED"},
                    ]
                },
            )
        assert "/parts/" in path
        return httpx.Response(200, json=[])

    async with Client(
        build_server(SETTINGS, transport=Pilot(db, httpx.MockTransport(handle)))
    ) as client:
        await call(client, "usage_report", action="start")
        out = await call(client, "studio_audit", **vars(target))
        assert [(s["solver_status"], s["solver_verified"]) for s in out["sketches"]] == [
            ("WELL_DEFINED", True),
            ("UNDER_DEFINED", False),
            ("UNKNOWN", False),
        ]
        assert (await client.call_tool("usage_report", {"action": "start"})).is_error
        report = await call(client, "usage_report", action="finish")
        assert report["task"] == {"running": False, "attempts": 4, "by_tool": {"studio_audit": 4}}
        assert report["used"] == len(requests) == 4
        assert (await call(client, "usage_report", action="start"))["task"]["attempts"] == 0
        assert db.status()["used"] == 4


@pytest.mark.parametrize("defer", [True, False])
async def test_solver_read_failure_preserves_write(tmp_path, defer):
    db = Ledger(tmp_path / "db")
    db.grant_full()

    def handle(req):
        if req.url.path.endswith("/features"):
            return httpx.Response(
                200, json={"feature": {"featureId": "F"}, "featureState": {"featureStatus": "OK"}}
            )
        assert req.url.path.endswith("/sketches")
        return httpx.Response(403, json={"message": "denied"})

    async with Client(
        build_server(SETTINGS, transport=Pilot(db, httpx.MockTransport(handle)))
    ) as client:
        await call(client, "usage_report", action="start")
        result = await call(
            client, "create_sketch", **vars(T), plane="JDC", shapes=SLOTS, verify=not defer
        )
        assert result["feature_id"] == "F" and not result["solver_verified"]
        assert result["solver_status"] == ("UNCHECKED" if defer else "UNKNOWN")
        assert (await call(client, "usage_report"))["task"]["attempts"] == (1 if defer else 2)

import json
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from mcp import Client

from onshape_jamcp.config import Settings
from onshape_jamcp.errors import InputError, OnshapeError
from onshape_jamcp.pilot import Ledger, Pilot, Target
from onshape_jamcp.server import build_server
from onshape_jamcp.tools import drawings as dr

T = Target("a" * 24, "b" * 24, "c" * 24)
BASE = vars(T)
TOOLS = {
    "add_drawing_gdt",
    "create_drawing",
    "dimension_drawing",
    "annotate_drawing",
    "add_drawing_views",
    "inspect_drawing",
    "export_drawing",
}


def server(tmp_path, handler, restricted=False):
    ledger = Ledger(tmp_path / "usage.db")
    if restricted:
        ledger.grant(T, True, 10, 1)
    else:
        ledger.grant_full()
    settings = Settings.from_env(
        {
            "ONSHAPE_ACCESS_KEY": "fake",
            "ONSHAPE_SECRET_KEY": "fake",
            "ONSHAPE_OUTPUT_DIR": str(tmp_path),
        }
    )
    return build_server(settings, transport=Pilot(ledger, httpx.MockTransport(handler)))


async def invoke(client, tool, **kw):
    r = await client.call_tool(tool, {**BASE, **kw})
    assert not r.is_error, r.content
    return r.structured_content


async def test_grants_and_read_only(tmp_path, make_server):
    async with Client(server(tmp_path, lambda _: pytest.fail(), True)) as client:
        assert not TOOLS & {t.name for t in (await client.list_tools()).tools}
    async with Client(make_server(ONSHAPE_READ_ONLY="true")) as client:
        assert TOOLS & {t.name for t in (await client.list_tools()).tools} == {
            "inspect_drawing",
            "export_drawing",
        }


async def test_create_and_modify(tmp_path, monkeypatch):
    log = []

    def handle(req):
        if req.method == "GET":
            assert req.url.path.endswith("/drawings/modify/status/job")
            return httpx.Response(
                200,
                json={
                    "requestState": "DONE",
                    "output": json.dumps(
                        {"status": "OK", "results": [{"status": "OK", "logicalId": "h:1"}]}
                    ),
                },
            )
        log.append(json.loads(req.content))
        if req.url.path.endswith("/create"):
            assert req.url.path.endswith("/drawings" + T.base.split("/e/")[0] + "/create")
            return httpx.Response(
                200, json={"id": T.element_id, "name": "Drawing", "elementType": "APPLICATION"}
            )
        assert req.url.path.endswith("/drawings" + T.base + "/modify")
        return httpx.Response(200, json={"id": "job", "requestState": "ACTIVE"})

    monkeypatch.setattr(dr, "asyncio", AsyncMock())
    async with Client(server(tmp_path, handle)) as client:
        assert {t.name for t in (await client.list_tools()).tools} >= TOOLS
        r = await client.call_tool(
            "create_drawing",
            dict(
                document_id=T.document_id,
                workspace_id=T.workspace_id,
                name="Drawing",
                source_element_id="source",
                part_id="P",
                template=BASE,
            ),
        )
        assert r.structured_content["element_id"] == T.element_id
        assert log[0]["templateElementId"] == T.element_id and log[0]["views"] == "four"
        r = await invoke(
            client,
            "add_drawing_views",
            views=[
                dict(
                    kind="TopLevel",
                    position=[2, 3],
                    source_element_id="source",
                    part_id="P",
                    scale=[2, 1],
                )
            ],
        )
        assert r["success"] and r["output"]["results"][0]["logicalId"] == "h:1"
        view = log[-1]["jsonRequests"][0]["views"][0]
        assert view["scale"]["denumerator"] == 1 and view["reference"]["idTag"] == "P"
        await invoke(
            client,
            "add_drawing_views",
            views=[dict(kind="Move", logical_id="h:1", position=[1, 2])],
        )
        assert log[-1]["jsonRequests"][0]["messageName"] == "onshapeEditViews"
        await invoke(client, "annotate_drawing", annotations=[dict(text="Study", position=[1, 2])])
        assert log[-1]["jsonRequests"][0]["annotations"][0]["note"]["contents"] == "Study"
        edge = dict(view_id="v", deterministic_id="A")
        await invoke(
            client,
            "dimension_drawing",
            dimensions=[
                dict(
                    kind="LineToLine",
                    position=[2, 5],
                    first=edge,
                    second={**edge, "deterministic_id": "B"},
                )
            ],
        )
        dim = log[-1]["jsonRequests"][0]["annotations"][0]["lineToLineDimension"]
        assert dim["unit"] == {"unit": "Millimeter", "isUnitOverridden": True, "isVisible": True}
        assert dim["edge1"]["deterministicId"] == "A"
        await invoke(
            client,
            "dimension_drawing",
            dimensions=[dict(kind="LineToLine", logical_id="h:2", position=[1, 3], unit="Inches")],
        )
        assert log[-1]["jsonRequests"][0]["messageName"] == "onshapeEditAnnotations"


async def test_partial_and_invalid(tmp_path):
    calls = []

    def handle(req):
        calls.append(req)
        return httpx.Response(
            200,
            json={
                "id": "job",
                "requestState": "DONE",
                "output": json.dumps(
                    {
                        "status": "Partial_success",
                        "results": [{"status": "OK"}, {"status": "Failed"}],
                    }
                ),
            },
        )

    async with Client(server(tmp_path, handle)) as client:
        r = await invoke(
            client,
            "annotate_drawing",
            annotations=[dict(position=[1, 1], text="A"), dict(position=[3, 3], text="B")],
        )
        assert r["success"] is False and len(calls) == 1
        for tool, args in [
            ("dimension_drawing", dict(dimensions=[dict(kind="Radial", position=[2, 3])])),
            ("add_drawing_views", dict(views=[dict(kind="Projected", position=[1, 2])])),
            ("annotate_drawing", dict(annotations=[dict(kind="HoleCallout", position=[2, 3])])),
        ]:
            assert (await client.call_tool(tool, {**BASE, **args})).is_error
        assert len(calls) == 1


def test_geometry():
    ref = dr.Reference(
        view_id="V", coordinate=[0.001, 0, 0], deterministic_id="A", snap="ModeCenter"
    )
    other = ref.model_copy(update={"coordinate": (0.002, 0, 0), "snap": "ModeNear"})
    for kind in ["PointToPoint", "Radial", "Diametric"]:
        d = dr.Dimension(kind=kind, first=ref, second=other, position=[3, 2])
        assert d.native()["type"] == "Onshape::Dimension::" + kind
    hole = dr.Annotation(kind="HoleCallout", leader=ref, position=[3, 2]).native()
    assert hole["holeCallout"]["leaderPosition"]["coordinate"][0] == 0.001
    with pytest.raises(InputError):
        dr.View(kind="Section", parent_view_id="v", position=[1, 2]).native()
    with pytest.raises(OnshapeError):
        dr._review(b"bad")


@pytest.mark.parametrize("fmt", ["PDF", "DWG", "DXF", "DRAWING_JSON"])
async def test_translation(tmp_path, fmt):
    bounds = {"min": {"x": 0, "y": 0}, "max": {"x": 10, "y": 10}}
    view = {"viewId": "v", "name": "Front", "boundingBoxPoints": bounds}
    data = (
        json.dumps(
            {
                "sheets": [
                    {
                        "name": "Sheet",
                        "boundingBoxPoints": bounds,
                        "views": [view, view],
                        "annotations": [{"note": {"isDangling": True}}],
                    }
                ]
            }
        ).encode()
        if fmt == "DRAWING_JSON"
        else b"binary"
    )

    def handle(req):
        if req.method == "POST":
            assert req.url.path.endswith("/drawings" + T.base + "/translations")
            assert json.loads(req.content) == {"formatName": fmt, "storeInDocument": False}
            return httpx.Response(
                200, json={"id": "job", "requestState": "DONE", "resultExternalDataIds": ["file"]}
            )
        assert req.url.path.endswith("/externaldata/file")
        return httpx.Response(200, content=data)

    async with Client(server(tmp_path, handle)) as client:
        if fmt == "DRAWING_JSON":
            out = await invoke(client, "inspect_drawing")
            assert len(out["issues"]) == 2 and out["sheets"][0]["views"][0]["viewId"] == "v"
        else:
            out = await invoke(client, "export_drawing", format=fmt, filename="../../test")
        path = Path(out["path"])
        assert path.is_relative_to(tmp_path) and path.read_bytes() == data


async def test_template_selection(tmp_path):
    from onshape_jamcp.preferences import save

    bodies = []

    def handle(req):
        assert req.method == "POST" and req.url.path.endswith("/create")
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={"id": "drawing"})

    args = dict(
        document_id=T.document_id,
        workspace_id=T.workspace_id,
        name="Plate",
        source_element_id="source",
    )
    async with Client(server(tmp_path, handle)) as client:

        async def create(**opts):
            r = await client.call_tool("create_drawing", {**args, **opts})
            assert not r.is_error, r.content
            return bodies[-1].get("templateElementId")

        assert await create(views="zero") == "a331fe7fecef45e4bef068a0"
        save(tmp_path, {"units": "in"})
        assert await create() == "17eef7862b224f6fb12cbc46"
        link = "https://cad.onshape.com/documents" + T.base[2:]
        save(tmp_path, {"drawing_template": link})
        assert await create() == T.element_id
        save(tmp_path, {"drawing_template": link[:-24] + "e" * 24}, T.document_id)
        assert await create() == "e" * 24
        assert await create(template=BASE) == T.element_id
        assert await create(template="blank") is None
        assert len(bodies) == 6


async def test_gdt_is_opt_in_and_native(tmp_path):
    calls = []

    def handle(req):
        calls.append(json.loads(req.content))
        return httpx.Response(
            200,
            json={
                "id": "job",
                "requestState": "DONE",
                "output": {"status": "OK", "results": [{"status": "OK"}, {"status": "OK"}]},
            },
        )

    target = dict(view_id="v", deterministic_id="edge", coordinate=[0, 0.001, 0], snap="ModeNear")
    frame = dict(
        characteristic="position",
        diameter=True,
        tolerance="0.020",
        modifier="MMC",
        datums=[{"label": "A"}, {"label": "B", "boundary": "MMB"}],
    )
    args = dict(
        **BASE,
        datums=[dict(label="A", position=[2, 3], target=target)],
        controls=[dict(position=[4, 5], parent_annotation="h:1", frames=[frame])],
    )
    async with Client(server(tmp_path, handle)) as client:
        for opts in ({}, {"user_requested": False}, {"user_requested": "true"}):
            assert (await client.call_tool("add_drawing_gdt", {**args, **opts})).is_error
        assert (
            await client.call_tool("add_drawing_gdt", {**BASE, "user_requested": True})
        ).is_error
        assert (
            await client.call_tool(
                "annotate_drawing",
                {**BASE, "annotations": [{"kind": "Datum", "position": [1, 1], "text": "A"}]},
            )
        ).is_error
        assert not calls
        result = await client.call_tool("add_drawing_gdt", {**args, "user_requested": True})
        assert result.structured_content["success"]
    assert len(calls) == 1
    msg = calls[0]["jsonRequests"][0]
    assert msg["messageName"] == "onshapeCreateAnnotations"
    datum, control = msg["annotations"]
    assert datum["type"] == "Onshape::Datum"
    assert datum["datum"]["targetPosition"]["deterministicId"] == "edge"
    assert control["type"] == "Onshape::GeometricTolerance"
    assert control["geometricTolerance"]["parentAnnotation"] == "h:1"
    encoded = control["geometricTolerance"]["frames"][0]
    assert "0.020" in encoded and "∅" in encoded and "⌖" in encoded and encoded.count("Ⓜ") == 2
    assert encoded.split("%%v")[3:5] == ["A", r"B{\fDrawing Symbols Sans;Ⓜ}"]
    review = dr._review(json.dumps({"sheets": [{"annotations": [datum, control]}]}))
    annotations = review["sheets"][0]["annotations"]
    assert annotations[0]["contents"] == "A"
    assert annotations[1]["frames"] == [encoded]


def test_gdt_requires_complete_specifications():
    from pydantic import ValidationError

    for tolerance in (None, "", "-0.01", "0.1%%vA", "1 mm"):
        with pytest.raises(ValidationError):
            dr.ControlFrame(characteristic="flatness", tolerance=tolerance)
    with pytest.raises(InputError):
        dr.ControlFrame(characteristic="parallelism", tolerance="0.01").native()
    with pytest.raises(InputError):
        dr.ControlFrame(
            characteristic="flatness", tolerance="0.01", datums=[{"label": "A"}]
        ).native()
    form = dr.ControlFrame(characteristic="flatness", tolerance="0.01")
    with pytest.raises(InputError):
        dr.GeometricTolerance(position=[3, 4], frames=[form]).native()
    ref = dr.Reference(view_id="v", coordinate=[0, 0, 0], unique_id="point")
    obj = dr.GeometricTolerance(position=[3, 4], frames=[form], leader=ref).native()
    assert obj["geometricTolerance"]["leaderPosition"]["uniqueId"] == "point"

import json

import httpx
import pytest
from mcp import Client

from onshape_jamcp import sketch
from onshape_jamcp.client import sign_request
from onshape_jamcp.config import Settings
from onshape_jamcp.server import build_server
from onshape_jamcp.units import METRIC

BASE = {"document_id": "d", "workspace_id": "w", "element_id": "e"}
PARAMS = [
    {"parameterId": "selection", "btType": "BTParameterSpecQuery-1"},
    {"parameterId": "size", "quantityType": "LENGTH", "btType": "BTParameterSpecQuantity-2"},
]


@pytest.fixture
def bridge():
    posts = []

    def handler(req):
        path = req.url.path
        if req.method == "POST":
            posts.append(req)
            if "/blobelements/" in path:
                return httpx.Response(200, json={"translationId": "t"})
            body = json.loads(req.content)
            if "/featurestudios/" in path:
                return httpx.Response(200, json=body)
            return httpx.Response(200, json={"feature": {**body["feature"], "featureId": "F"}})
        if path.endswith("/featurespecs"):
            return httpx.Response(
                200,
                json={
                    "featureSpecs": [
                        {"featureType": k, "featureTypeName": k, "parameters": PARAMS}
                        for k in (
                            "hole",
                            "cPlane",
                            "rib",
                            "sheetMetalStart",
                            "sheetMetalFlange",
                            "fitSpline",
                            "shell",
                            "extrude",
                        )
                    ]
                },
            )
        assert path.endswith("/features")
        return httpx.Response(
            200,
            json={
                "sourceMicroversion": "m1",
                "featureStates": {"F": {"featureStatus": "WARNING"}} if posts else {},
            },
        )

    settings = Settings.from_env({"ONSHAPE_ACCESS_KEY": "access", "ONSHAPE_SECRET_KEY": "secret"})
    return build_server(settings, transport=httpx.MockTransport(handler)), posts


def test_point():
    data = sketch.build_sketch_feature(
        "Locations", "P", [sketch.SketchPoint(type="point", position=[10, 20], fixed=True)], METRIC
    )
    point = data["feature"]["entities"][0]
    assert point["btType"] == "BTMSketchPoint-158" and point["x"] == 0.01 and point["y"] == 0.02
    assert data["feature"]["constraints"][0]["constraintType"] == "FIX"


@pytest.mark.parametrize(
    "kind", ["hole", "cPlane", "rib", "sheetMetalStart", "sheetMetalFlange", "fitSpline", "shell"]
)
async def test_native(bridge, kind):
    server, posts = bridge
    async with Client(server) as c:
        info = await c.call_tool("native_catalog", {**BASE, "feature_type": kind})
        assert info.structured_content["feature_type"] == kind
        args = {**BASE, "feature_type": kind, "name": "Test", "parameters": {"size": 5}}
        if kind == "hole":
            args.update(location_parameter="selection", point_ids=["A"])
            preview = await c.call_tool("prepare_hole", args)
        else:
            args["parameters"]["selection"] = ["A"]
            preview = await c.call_tool("prepare_native", args)
        assert not posts and not preview.is_error
        token = {"preview": preview.structured_content["preview"]}
        result = await c.call_tool("apply_native", token)
        assert result.structured_content["new_issues"] == {"F": "WARNING"}
        assert (await c.call_tool("apply_native", token)).is_error
        assert len(posts) == 1
        body = json.loads(posts[0].content)
        assert body["rejectMicroversionSkew"] and body["sourceMicroversion"] == "m1"
        assert body["feature"]["featureType"] == kind
        q, size = body["feature"]["parameters"]
        assert q["queries"][0]["deterministicIds"] == ["A"] and size["expression"] == "5 mm"


async def test_wrong_type(bridge):
    server, posts = bridge
    async with Client(server) as c:
        result = await c.call_tool(
            "prepare_hole",
            {
                **BASE,
                "feature_type": "extrude",
                "location_parameter": "selection",
                "point_ids": ["A"],
                "name": "Hole",
                "parameters": {},
            },
        )
        assert result.is_error and not posts


async def test_feature_studio(bridge):
    server, posts = bridge
    async with Client(server) as c:
        result = await c.call_tool(
            "update_feature_studio", {**BASE, "contents": "// test", "source_microversion": "rev"}
        )
        assert result.structured_content["source_matches_response"]
        assert json.loads(posts[0].content)["rejectMicroversionSkew"]


async def test_step(bridge, tmp_path, monkeypatch):
    monkeypatch.setenv("ONSHAPE_IMPORT_DIR", str(tmp_path))
    (tmp_path / "plate.step").write_bytes(b"ISO-10303-21;\nEND-ISO-10303-21;")
    server, posts = bridge
    async with Client(server) as c:
        args = {"document_id": "d", "workspace_id": "w", "filename": "plate.step"}
        assert (await c.call_tool("import_step", {**args, "filename": "../plate.step"})).is_error
        assert not (await c.call_tool("import_step", args)).is_error
        req = posts[0]
        h = req.headers
        assert (
            "multipart/form-data" in h["content-type"] and b'filename="plate.step"' in req.content
        )
        assert h["authorization"] == sign_request(
            "POST",
            req.url.path,
            "",
            nonce=h["on-nonce"],
            date=h["date"],
            access_key="access",
            secret_key="secret",
            content_type=h["content-type"],
        )


async def test_read_only(make_server):
    async with Client(make_server(ONSHAPE_READ_ONLY="true")) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        assert {"native_catalog", "prepare_native", "read_feature_studio"} <= names
        assert not names & {
            "apply_native",
            "create_feature_studio",
            "import_step",
            "update_feature_studio",
            "checkpoint_version",
        }


async def test_vertex_coordinates(make_server, monkeypatch):
    from onshape_jamcp.app import App

    async def get_vertices(self, d, w, e, script):
        assert "evVertexPoint" in script
        return {"result": [[["A"], [-22, -12, 6]], [["B"], [-30, -20, 6]]]}

    monkeypatch.setattr(App, "evaluate_featurescript", get_vertices)
    async with Client(make_server()) as client:
        out = await client.call_tool("feature_entities", {**BASE, "feature_id": "F1"})
        assert out.structured_content["vertices"][0] == {"id": "A", "xyz_mm": [-22, -12, 6]}
        assert out.structured_content["ids"] == ["A", "B"]

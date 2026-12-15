import asyncio
import json
import os
import subprocess
import sys

import httpx
import pytest
from mcp import Client

from onshape_jamcp import agent_setup, skill_install
from onshape_jamcp import preferences as prefs
from onshape_jamcp.app import App
from onshape_jamcp.config import Settings
from onshape_jamcp.errors import InputError
from onshape_jamcp.pilot import Ledger, Pilot, Target
from onshape_jamcp.server import build_server

D, W, E = "a" * 24, "b" * 24, "c" * 24
OTHER = "d" * 24
URL = f"https://cad.onshape.com/documents/{D}/v/{W}/e/{E}"


def test_layering_and_validation(tmp_path):
    assert prefs.effective(tmp_path, D) == prefs.DEFAULTS
    prefs.save(tmp_path, dict(units="in", manufacturing="fdm"))
    prefs.save(tmp_path, dict(units="mm", holes="ask"), D)
    assert prefs.effective(tmp_path, D)["units"] == "mm"
    assert prefs.effective(tmp_path, D)["manufacturing"] == "fdm"
    assert prefs.effective(tmp_path, OTHER)["units"] == "in"
    prefs.save(tmp_path, dict(units=None), D)
    assert prefs.effective(tmp_path, D)["units"] == "in"
    if sys.platform != "win32":
        assert prefs.profile_path(tmp_path, D).stat().st_mode & 0o777 == 0o600
    assert D not in prefs.profile_path(tmp_path, D).name
    for bad in [
        {"units": "feet"},
        {"drawing_template": URL},
        {"drawing_template": URL.replace("/v/", "/w/") + "?token=x"},
        {"edit": True},
        {"custom_features": {"insert": URL + "?token=x"}},
        {"custom_features": {"insert": URL.replace("/v/", "/w/")}},
    ]:
        with pytest.raises(InputError):
            prefs.save(tmp_path, bad, D)
    assert prefs.load(prefs.profile_path(tmp_path, D)) == {"holes": "ask"}
    with pytest.raises(InputError):
        prefs.save(tmp_path, {}, "../../elsewhere")


def test_all_choices_in_interview():
    assert {k for _, keys in prefs.INTERVIEW for k in keys} == set(prefs.DEFAULTS) | {
        "custom_features",
        "drawing_template",
    }


@pytest.mark.parametrize(
    "client,folder",
    [
        ("codex", ".codex"),
        ("claude", ".claude"),
        ("cursor", ".cursor"),
        ("antigravity", ".gemini/config"),
    ],
)
def test_install_and_resume(client, folder, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("OPENVERTEX_CLIENT", client)
    monkeypatch.setattr(agent_setup, "ROOT", tmp_path)
    monkeypatch.setattr(agent_setup, "registration", lambda: "Ready to register")
    first = agent_setup.run("prepare")
    assert first["skill"] == "installed" and "onboarding" in first
    skill = tmp_path / folder / "skills" / "openvertex-cad" / "SKILL.md"
    assert skill.read_text().startswith("---")
    prefs.save(tmp_path, {})
    assert "onboarding" not in agent_setup.run("prepare")
    skill.write_text("my own skill")
    assert skill_install.install(client) == "conflict"
    assert skill.read_text() == "my own skill"


@pytest.mark.parametrize("restricted", [False, True])
async def test_profiles_local_and_scoped(tmp_path, restricted):
    db = Ledger(tmp_path / "usage.sqlite3")
    if restricted:
        db.grant(Target(D, W, E), False, 25, 2)
    else:
        db.grant_full()
    prefs.save(tmp_path, {"units": "in", "custom_features": {"heat_set_insert": URL}})
    prefs.save(tmp_path, {"units": "mm"}, D)

    def deny(req):
        raise AssertionError("unexpected API call")

    pilot = Pilot(db, httpx.MockTransport(deny))
    async with Client(build_server(Settings.from_env({}), transport=pilot)) as client:
        result = await client.call_tool("get_settings", {"document_id": D})
        assert not result.is_error and result.structured_content["length_unit"] == "mm"
        cad = result.structured_content["cad_preferences"]
        if restricted:
            assert "custom_features" not in cad
            assert (await client.call_tool("get_settings", {"document_id": OTHER})).is_error
            assert (await client.call_tool("get_settings", {})).structured_content[
                "length_unit"
            ] == "mm"
        else:
            assert cad["custom_features"]["heat_set_insert"] == URL
            assert (
                await client.call_tool("get_settings", {"document_id": OTHER})
            ).structured_content["length_unit"] == "in"
        prefs.save(tmp_path, {"units": "in"}, D)
        assert (await client.call_tool("get_settings", {"document_id": D})).structured_content[
            "units"
        ] == "imperial"
        assert db.status()["used"] == 0


async def test_concurrent_units(tmp_path):
    db = Ledger(tmp_path / "ledger")
    db.grant_full()
    prefs.save(tmp_path, {"units": "in"}, D)
    app = App(
        Settings.from_env({}),
        transport=Pilot(db, httpx.MockTransport(lambda _: httpx.Response(404))),
    )

    async def convert(doc):
        with prefs.for_call(app.pilot, doc):
            await asyncio.sleep(0)
            return app.units.length_expression(2)

    assert await asyncio.gather(convert(D), convert(OTHER)) == ["2 in", "2 mm"]
    assert app.units.length_unit == "mm"


def test_cli_persistence(tmp_path):
    def run(*args, payload=None):
        result = subprocess.run(
            [sys.executable, "-I", "-m", "onshape_jamcp.preferences", *args],
            env={
                **os.environ,
                "HOME": str(tmp_path),
                "XDG_DATA_HOME": str(tmp_path),
                "LOCALAPPDATA": str(tmp_path),
                "USERPROFILE": str(tmp_path),
            },
            input=payload,
            text=True,
            capture_output=True,
            check=True,
        )
        return json.loads(result.stdout)

    assert not run("show")["configured"]
    assert run("save", payload='{"units":"in"}')["configured"]
    assert run("save", "--document", D, payload='{"units":"mm"}')["effective"]["units"] == "mm"
    assert run("reset", "--document", D)["effective"]["units"] == "in"
    assert not run("reset")["configured"]


async def test_extrude_serializes_document_units(tmp_path):
    db = Ledger(tmp_path / "usage.sqlite3")
    db.grant_full()
    prefs.save(tmp_path, {"units": "in"}, D)
    depths = []

    def handler(req):
        assert req.method == "POST"
        feature = json.loads(req.content)["feature"]
        depths.append(
            next(p["expression"] for p in feature["parameters"] if p["parameterId"] == "depth")
        )
        return httpx.Response(
            200, json={"feature": feature, "featureState": {"featureStatus": "OK"}}
        )

    settings = Settings.from_env({"ONSHAPE_ACCESS_KEY": "mock", "ONSHAPE_SECRET_KEY": "mock"})
    async with Client(
        build_server(settings, transport=Pilot(db, httpx.MockTransport(handler)))
    ) as c:
        for doc in (D, OTHER):
            res = await c.call_tool(
                "extrude",
                {
                    "document_id": doc,
                    "workspace_id": W,
                    "element_id": E,
                    "operation": "add",
                    "depth": 2,
                    "sketch_feature_id": "S",
                },
            )
            assert not res.is_error, res.content
    assert depths == ["2 in", "2 mm"]

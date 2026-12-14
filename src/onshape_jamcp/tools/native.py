"""Drive native Part Studio tools using the target studio's actual feature definitions."""

import re
import secrets
import time
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from .. import custom_features as cf
from .. import features, fs
from ..app import App
from ..errors import InputError, JamcpError
from .applying import features_path
from .common import DocumentId, ElementId, Registrar


def label(spec):
    return spec.get("featureTypeName") or spec.get("localizedName") or spec["featureType"]


def errors(data):
    return {
        k: v.get("featureStatus")
        for k, v in (data.get("featureStates") or {}).items()
        if v.get("featureStatus") in ("ERROR", "WARNING")
    }


def register(mcp: MCPServer, app: App, tool: Registrar) -> None:
    pending: dict[str, tuple] = {}

    async def catalog(d, w, e, fresh=False):
        path = features_path(d, w, e).removesuffix("features") + "featurespecs"
        data = await app.cached(path, 300, lambda: app.client.get(path), fresh=fresh)
        return [
            s for s in data.get("featureSpecs", []) if s.get("featureType") and not cf.is_custom(s)
        ]

    async def spec_for(d, w, e, kind):
        matches = [s for s in await catalog(d, w, e) if s["featureType"] == kind]
        if len(matches) != 1:
            raise InputError(
                "Expected exactly one built-in matching feature_type. Check native_catalog."
            )
        return matches[0]

    @tool(title="Discover native Part Studio features", read_only=True)
    async def native_catalog(
        document_id: DocumentId,
        workspace_id: str,
        element_id: ElementId,
        search: str = "",
        feature_type: str | None = None,
        parameter_id: str | None = None,
        fresh: bool = False,
    ) -> dict[str, Any]:
        """Search installed built-ins by name/type, or pass exact feature_type for parameter IDs,
        enum choices and units. Add parameter_id for its complete specification including
        defaults. Search sheet metal, flange, rib, plane, hole or spline. Availability varies by
        studio."""
        specs = await catalog(document_id, workspace_id, element_id, fresh)
        if feature_type:
            spec = await spec_for(document_id, workspace_id, element_id, feature_type)
            if parameter_id:
                param = cf.parameter_specs(spec).get(parameter_id)
                if not param:
                    raise InputError("Unknown parameter ID")
                return param
            return cf.summarize_spec(spec, app.units)
        words = search.lower().split()
        return {
            "features": [
                {"type": s["featureType"], "name": label(s)}
                for s in specs
                if all(
                    word
                    in (
                        s["featureType"]
                        + " "
                        + label(s)
                        + " "
                        + str(s.get("featureTypeDescription", ""))
                    ).lower()
                    for word in words
                )
            ]
        }

    @tool(title="Resolve geometry produced by a feature", read_only=True)
    async def feature_entities(
        document_id: DocumentId,
        workspace_id: str,
        element_id: ElementId,
        feature_id: str,
        entity: Literal["VERTEX", "EDGE", "FACE", "BODY"] = "VERTEX",
    ) -> dict[str, Any]:
        """Resolve sketch points, edges, planes or bodies for native selections. Use a points-only
        sketch for Hole. IDs are transient, resolve again after changing geometry."""
        if not re.fullmatch(r"[a-zA-Z0-9_+.-]+", feature_id):
            raise InputError("Invalid feature ID")
        script = (
            "function(context is Context, queries) { return transientQueriesToStrings("
            f'evaluateQuery(context, qCreatedBy(makeId("{feature_id}"), EntityType.{entity}))); }}'
        )
        if entity == "VERTEX":
            # Sketching on a face can also return the supporting face's boundary vertices.
            script = (
                "function(context is Context, queries) { var r=[]; "
                f'for (var v in evaluateQuery(context,qCreatedBy(makeId("{feature_id}"),'
                "EntityType.VERTEX))){ r=append(r,[transientQueriesToStrings([v]),"
                'evVertexPoint(context,{"vertex":v})/millimeter]); } return r; }'
            )
        data = await app.evaluate_featurescript(document_id, workspace_id, element_id, script)
        ids = fs.unwrap(data.get("result"))
        if entity == "VERTEX" and isinstance(ids, list):
            try:
                points = [{"id": row[0][0], "xyz_mm": row[1]} for row in ids]
            except (IndexError, TypeError, KeyError):
                raise InputError("Unexpected vertex response. Check sketch geometry.") from None
            return {
                "entity": entity,
                "ids": [pt["id"] for pt in points],
                "vertices": points,
                "note": "Check XYZ in mm. Onshape may include supporting face corners.",
            }
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise InputError("No entity list returned. Inspect the source feature.")
        return {"entity": entity, "ids": ids}

    async def prepare(d, w, e, spec, name, values, raw):
        if not w.strip() or not name.strip():
            raise InputError("Supply explicit workspace and feature name.")
        if spec["featureType"] in ("newSketch", "sketch"):
            raise InputError("Use create_sketch for sketch geometry.")
        params = cf.parameter_specs(spec)
        if not (values or raw) and params:
            raise InputError("Provide explicit selections or parameters.")
        if app.pilot and spec["featureType"] == "sheetMetalStart" and "regionSketch" in values:
            values = values.copy()
            sid = values.pop("regionSketch")
            if not isinstance(sid, str) or not re.fullmatch(r"[a-zA-Z0-9_]+", sid):
                raise InputError("Invalid sketch feature ID.")
            raw = {"regions": features.sketch_region_param("regions", sid)}
        if set(values) & set(raw) or set(raw) - set(params):
            raise InputError("Duplicate or unknown raw parameter IDs.")
        body = cf.build_custom_feature(spec, name=name, values=values, units=app.units, native=True)
        items = {p["parameterId"]: p for p in body["feature"]["parameters"]}
        for key, p in raw.items():
            default = params[key].get("defaultValue") or {}
            if (
                p.get("parameterId") != key
                or not str(p.get("btType", "")).startswith("BTMParameter")
                or (default.get("btType") and default["btType"] != p["btType"])
            ):
                raise InputError(f"Invalid native parameter for {key}")
            items[key] = p
        body["feature"]["parameters"] = [items[k] for k in params if k in items]
        path = features_path(d, w, e)
        before = await app.client.get(path)
        rev = before.get("sourceMicroversion")
        if not rev:
            raise InputError("Missing sourceMicroversion. No change made.")
        body.update(sourceMicroversion=rev, rejectMicroversionSkew=True)
        token = secrets.token_hex(16)
        if len(pending) >= 24:
            pending.pop(next(iter(pending)))
        pending[token] = (time.monotonic(), path, body, errors(before))
        return {
            "preview": token,
            "target": [d, w, e],
            "revision": rev,
            "type": spec["featureType"],
            "name": name,
            "parameters": [
                p for p in items.values() if p["parameterId"] in values or p["parameterId"] in raw
            ],
            "defaults": [k for k in items if k not in values and k not in raw],
            "omitted": [k for k in params if k not in items],
            "note": "Local preview only. Check inputs. Expires in 5 min.",
        }

    @tool(title="Preview native feature", read_only=True)
    async def prepare_native(
        document_id: DocumentId,
        workspace_id: str,
        element_id: ElementId,
        feature_type: str,
        name: str,
        parameters: dict[str, Any],
        raw_parameters: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Build an editable native operation from native_catalog. Pass parameter IDs to values,
        query IDs as lists, units as expressions. For complex fields pass exact BTM parameter
        objects by ID in raw_parameters. For ordered selections use separate queries. No write."""
        spec = await spec_for(document_id, workspace_id, element_id, feature_type)
        return await prepare(
            document_id, workspace_id, element_id, spec, name, parameters, raw_parameters or {}
        )

    @tool(title="Preview native Hole at selected points", read_only=True)
    async def prepare_hole(
        document_id: DocumentId,
        workspace_id: str,
        element_id: ElementId,
        feature_type: str,
        location_parameter: str,
        point_ids: list[str],
        name: str,
        parameters: dict[str, Any],
        raw_parameters: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Prepare a real Hole feature. Read native_catalog for the active Hole type, location
        query and standard, tap, depth, countersink or counterbore options. Select only the
        intended sketch vertices using feature_entities."""
        spec = await spec_for(document_id, workspace_id, element_id, feature_type)
        if (
            not re.fullmatch(r"hole(?:v?\d+)?", feature_type, re.I)
            and label(spec).lower() != "hole"
        ):
            raise InputError("Only the native Hole feature is accepted.")
        loc = cf.parameter_specs(spec).get(location_parameter, {})
        if (
            cf._kind_name(loc) != "BTParameterSpecQuery"
            or location_parameter in parameters
            or not point_ids
            or len(set(point_ids)) != len(point_ids)
        ):
            raise InputError("Supply a distinct location query and unique sketch point IDs.")
        return await prepare(
            document_id,
            workspace_id,
            element_id,
            spec,
            name,
            {**parameters, location_parameter: point_ids},
            raw_parameters or {},
        )

    @tool(title="Apply previewed native feature", writes=True)
    async def apply_native(preview: str) -> dict[str, Any]:
        """Apply a single-use native preview to its original workspace with a revision guard.
        Inspect returned feature and new warnings. After uncertain network errors inspect the tree
        before another write."""
        record = pending.pop(preview, None)
        if not record or time.monotonic() - record[0] > 300:
            raise InputError("Expired or consumed preview. Inspect tree and prepare again.")
        _, path, body, old = record
        response = await app.client.post(path, body)
        out = features.summarize_feature_response(response)
        out["post_completed"] = True
        try:
            after = await app.client.get(path)
        except JamcpError:
            return {**out, "verification": "Readback failed. Inspect manually before retrying."}
        fid = out["feature_id"]
        if not fid or fid not in (after.get("featureStates") or {}):
            out.update(
                status="UNVERIFIED",
                warning="No matching feature state. Inspect the tree before retrying.",
            )
        state = (after.get("featureStates") or {}).get(fid, {})
        out["status"] = state.get("featureStatus", "UNVERIFIED")
        out["new_issues"] = {k: v for k, v in errors(after).items() if old.get(k) != v}
        out["revision"] = after.get("sourceMicroversion")
        return out

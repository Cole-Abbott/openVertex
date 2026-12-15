"""Native drawing creation, editing and export."""

import asyncio
import contextlib
import json
import tempfile
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, PositiveInt

from ..client import q
from ..errors import InputError, JamcpError, OnshapeError
from ..preferences import ACTIVE, TEMPLATE_URL
from .common import DocumentId, ElementId, WorkspaceId
from .output import _download_translation, _safe_stem

Position = tuple[FiniteFloat, FiniteFloat]
Handle = Annotated[str, Field(min_length=1)]


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Reference(Item):
    """Geometry handle from drawing JSON or body details. Model coordinates in meters."""

    view_id: Handle
    deterministic_id: Handle | None = None
    unique_id: Handle | None = None
    logical_id: Handle | None = None
    coordinate: tuple[FiniteFloat, FiniteFloat, FiniteFloat] | None = None
    snap: str | None = None

    def native(self, kind="Point"):
        if not (self.unique_id or self.deterministic_id or self.logical_id):
            raise InputError("Select geometry with a deterministic, unique or logical ID.")
        if kind == "Point" and self.coordinate is None:
            raise InputError("Point references require a model coordinate in meters.")
        data = {
            "type": "Onshape::Reference::" + kind,
            "viewId": self.view_id,
            "deterministicId": self.deterministic_id,
            "uniqueId": self.unique_id,
            "logicalId": self.logical_id,
            "coordinate": self.coordinate,
            "snapPointType": self.snap,
        }
        return {k: v for k, v in data.items() if v is not None}


def paper(position):
    return {"type": "Onshape::Reference::Point", "coordinate": [*position, 0]}


class View(Item):
    kind: Literal["TopLevel", "Projected", "Section", "Detail", "Auxiliary", "Move"]
    logical_id: Handle | None = None
    position: Position
    source_element_id: ElementId | None = None
    part_id: Handle | None = None
    orientation: str | None = None
    parent_view_id: Handle | None = None
    scale: tuple[PositiveInt, PositiveInt] | None = None
    sheet: Handle | None = None
    options: dict[str, Any] = Field(
        default_factory=dict,
        description="Native view fields, e.g. sectionType, attachmentPoints or profile.",
    )

    def native(self):
        data = {
            "viewType": self.kind,
            "position": dict(zip(("x", "y"), self.position, strict=True)),
        }
        if self.kind == "Move":
            if not self.logical_id or any(
                (
                    self.options,
                    self.source_element_id,
                    self.part_id,
                    self.parent_view_id,
                    self.orientation,
                    self.sheet,
                    self.scale,
                )
            ):
                raise InputError("Move takes only a logical_id and new position.")
            return {"logicalId": self.logical_id, "position": data["position"]}
        if self.logical_id:
            raise InputError("Only Move accepts an existing view logical_id.")
        if self.kind == "TopLevel":
            if not self.source_element_id or self.parent_view_id:
                raise InputError("TopLevel requires source_element_id and no parent.")
            ref = {"elementId": self.source_element_id}
            if self.part_id:
                ref["idTag"] = self.part_id
            data.update(reference=ref, orientation=self.orientation or "front")
        else:
            if (
                not self.parent_view_id
                or self.source_element_id
                or self.part_id
                or self.orientation
            ):
                raise InputError("Derived views require a parent_view_id instead of a source.")
            if self.kind in ("Section", "Auxiliary"):
                data["parentViewId"] = self.parent_view_id
            else:
                data["parentView"] = {"viewId": self.parent_view_id}
            required = {
                "Section": ["sectionType", "attachmentPoints"],
                "Auxiliary": ["referenceEntity"],
                "Detail": ["profile"],
            }
            for key in required.get(self.kind, []):
                if key not in self.options:
                    raise InputError(f"{self.kind} requires options.{key}.")
        if self.scale:
            data["scale"] = {
                "scaleSource": "Custom",
                "numerator": self.scale[0],
                "denumerator": self.scale[1],
            }
        if self.sheet:
            data["sheetDetails"] = {"name": self.sheet}
        if self.options.keys() & {
            "logicalId",
            "viewId",
            "viewType",
            "position",
            "scale",
            "reference",
            "parentView",
            "parentViewId",
            "orientation",
            "sheetDetails",
        }:
            raise InputError("Set view identity, position, sheet and scale in the typed fields.")
        return {**data, **self.options}


class Dimension(Item):
    kind: Literal["PointToPoint", "LineToLine", "Radial", "Diametric"]
    logical_id: Handle | None = None
    first: Reference | None = None
    second: Reference | None = None
    position: Position
    unit: Literal["Millimeter", "Inches"] | None = None

    def native(self):
        if self.logical_id:
            if self.first or self.second:
                raise InputError("An edit preserves existing dimension references.")
            obj = {"logicalId": self.logical_id, "textPosition": paper(self.position)}
        else:
            if not self.first or not self.second:
                raise InputError("New dimensions require first and second references.")
            if self.first.view_id != self.second.view_id or self.first == self.second:
                raise InputError("Choose two distinct references in the same view.")
            a, b = {
                "PointToPoint": ("point1", "point2"),
                "LineToLine": ("edge1", "edge2"),
                "Radial": ("centerPoint", "chordPoint"),
                "Diametric": ("chordPoint", "farChordPoint"),
            }[self.kind]
            kind = "Edge" if self.kind == "LineToLine" else "Point"
            obj = {
                a: self.first.native(kind),
                b: self.second.native(kind),
                "textPosition": paper(self.position),
            }
        if self.unit:
            obj["unit"] = {"unit": self.unit, "isUnitOverridden": True, "isVisible": True}
        return {
            "type": "Onshape::Dimension::" + self.kind,
            self.kind[0].lower() + self.kind[1:] + "Dimension": obj,
        }


class Annotation(Item):
    kind: Literal["Note", "Callout", "HoleCallout"] = "Note"
    text: Handle | None = None
    position: Position
    leader: Reference | None = None
    height: Annotated[FiniteFloat, Field(gt=0)] | None = None

    def native(self):
        if self.kind == "HoleCallout":
            if not self.leader or self.text or self.height:
                raise InputError(
                    "HoleCallout needs a leader. Onshape derives the hole specification."
                )
            obj = {"leaderPosition": self.leader.native(), "textPosition": paper(self.position)}
        else:
            if not self.text:
                raise InputError("Supply annotation text.")
            obj = {"contents": self.text, "position": paper(self.position)}
            if self.height:
                obj["textHeight"] = self.height
            if self.leader:
                obj["leaders"] = [{"position": self.leader.native()}]
        return {"type": "Onshape::" + self.kind, self.kind[0].lower() + self.kind[1:]: obj}


DatumLabel = Annotated[str, Field(pattern=r"^[A-Z]{1,3}$")]
Modifier = Literal["MMC", "LMC"]


class DatumSymbol(Item):
    label: DatumLabel
    position: Position
    target: Reference
    arrow: Literal["DatumFilled", "DatumBlank"] = "DatumFilled"

    def native(self):
        return {
            "type": "Onshape::Datum",
            "datum": {
                "contents": self.label,
                "isDatumTarget": False,
                "arrowType": self.arrow,
                "position": paper(self.position),
                "targetPosition": self.target.native(),
            },
        }


def _symbol(glyph):
    return "{\\fDrawing Symbols Sans;" + glyph + "}"


def _modifier(value):
    return _symbol({"MMC": "Ⓜ", "LMC": "Ⓛ"}[value]) if value else ""


class DatumReference(Item):
    label: DatumLabel
    boundary: Literal["MMB", "LMB"] | None = None

    def cell(self):
        return self.label + _modifier({"MMB": "MMC", "LMB": "LMC"}.get(self.boundary))


class ControlFrame(Item):
    characteristic: Literal[
        "position",
        "flatness",
        "straightness",
        "circularity",
        "cylindricity",
        "parallelism",
        "perpendicularity",
        "angularity",
        "profile_line",
        "profile_surface",
        "circular_runout",
        "total_runout",
    ]
    tolerance: Annotated[
        str,
        Field(
            pattern=r"^([0-9]+(\.[0-9]+)?|\.[0-9]+)$",
            max_length=32,
            description="Exact user-supplied value in drawing units. Preserve trailing zeros.",
        ),
    ]
    diameter: bool = False
    modifier: Modifier | None = None
    datums: list[DatumReference] = Field(default_factory=list, max_length=3)

    def native(self):
        glyph = {
            "position": "⌖",
            "flatness": "⏥",
            "straightness": "⏤",
            "circularity": "○",
            "cylindricity": "⌭",
            "parallelism": "∥",
            "perpendicularity": "⟂",
            "angularity": "∠",
            "profile_line": "⌒",
            "profile_surface": "⌓",
            "circular_runout": "↗",
            "total_runout": "⌰",
        }[self.characteristic]
        if self.datums and self.characteristic in {
            "flatness",
            "straightness",
            "circularity",
            "cylindricity",
        }:
            raise InputError("Form controls cannot reference datums.")
        if (
            self.characteristic
            in {"parallelism", "perpendicularity", "angularity", "circular_runout", "total_runout"}
            and not self.datums
        ):
            raise InputError("Supply the requested datum reference for this control.")
        if len({d.label for d in self.datums}) != len(self.datums):
            raise InputError("Repeated datum in one frame. Check the supplied datum order.")
        zone = (_symbol("∅") if self.diameter else "") + self.tolerance + _modifier(self.modifier)
        # Native drawing text has two tolerance cells followed by three ordered datums.
        cells = [_symbol(glyph), zone, "", *[d.cell() for d in self.datums]]
        return "%%v".join(cells + [""] * (7 - len(cells))) + "\n"


class GeometricTolerance(Item):
    position: Position
    frames: list[ControlFrame] = Field(min_length=1, max_length=8)
    leader: Reference | None = None
    parent_annotation: Handle | None = None

    def native(self):
        if bool(self.leader) == bool(self.parent_annotation):
            raise InputError("Attach the frame to one geometry leader or parent annotation.")
        obj = {"position": paper(self.position), "frames": [f.native() for f in self.frames]}
        if self.leader:
            obj["leaderPosition"] = self.leader.native()
        else:
            obj["parentAnnotation"] = self.parent_annotation
        return {"type": "Onshape::GeometricTolerance", "geometricTolerance": obj}


class Template(Item):
    document_id: DocumentId
    workspace_id: str = Field(min_length=1)
    element_id: ElementId


def _default_template(unit: str) -> Template:
    saved = (ACTIVE.get() or {}).get("drawing_template")
    if saved:
        match = TEMPLATE_URL.fullmatch(saved)
        if not match:
            raise InputError("Check the saved drawing template URL.")
        doc, wid, eid = match.groups()
        return Template(document_id=doc, workspace_id=wid, element_id=eid)
    # Onshape ANSI Drawing Templates, landscape ANSI_A_INCH.dwt and ANSI_A_MM.dwt.
    return Template(
        document_id="cbe6e776694549b5ba1a3e88",
        workspace_id="24d08acf10234dbc8d3ab585",
        element_id="17eef7862b224f6fb12cbc46"
        if unit in ("in", "ft", "yd")
        else "a331fe7fecef45e4bef068a0",
    )


async def _path(app, document_id, workspace_id, element_id=None):
    wid = await app.workspace(document_id, workspace_id)
    path = f"/drawings/d/{q(document_id)}/w/{q(wid)}"
    return path if element_id is None else path + f"/e/{q(element_id)}"


async def _translate(app, document_id, path, fmt):
    job = await app.client.post(
        path + "/translations", {"formatName": fmt, "storeInDocument": False}
    )
    return await _download_translation(app, document_id, job)


async def _modify(app, d, w, e, items, views=False):
    key = "views" if views else "annotations"
    message = "onshapeCreateViews" if views else "onshapeCreateAnnotations"
    editing = [bool(getattr(item, "logical_id", None)) for item in items]
    if any(editing):
        if not all(editing):
            raise InputError("Batch new items separately from edits.")
        message = "onshapeEditViews" if views else "onshapeEditAnnotations"
    body = {
        "description": "openVertex " + key,
        "jsonRequests": [
            {
                "messageName": message,
                "formatVersion": "2021-01-01",
                key: [item.native() for item in items],
            }
        ],
    }
    path = await _path(app, d, w, e)
    state = await app.client.post(path + "/modify", body)
    job = state.get("id")
    for delay in (1, 2, 4, 8):
        if not job or state.get("requestState") != "ACTIVE":
            break
        await asyncio.sleep(delay)
        try:
            state = await app.client.get("/drawings/modify/status/" + q(job))
        except JamcpError:
            return {
                "id": job,
                "requestState": "UNKNOWN",
                "success": False,
                "warning": "Check modification status before retrying.",
            }
    output = state.get("output")
    if isinstance(output, str):
        with contextlib.suppress(ValueError):
            output = json.loads(output)
    result = {"id": job, "requestState": state.get("requestState"), "output": output}
    if (
        isinstance(output, dict)
        and output.get("status") == "OK"
        and state.get("requestState") == "DONE"
        and isinstance(output.get("results"), list)
        and len(output["results"]) == len(items)
        and all(isinstance(r, dict) and r.get("status") == "OK" for r in output["results"])
    ):
        result["success"] = True
    else:
        result.update(
            success=False,
            warning="Inspect per-item results or check job status before retrying.",
            failure=state.get("failureReason"),
        )
    return result


def _review(data):
    """Summarize actual sheet coordinates, without assuming they match dimension units."""
    try:
        drawing = json.loads(data)
    except (ValueError, UnicodeError) as exc:
        raise OnshapeError(502, "The drawing export was not valid JSON.") from exc
    if not isinstance(drawing, dict) or not isinstance(drawing.get("sheets"), list):
        raise OnshapeError(502, "Drawing JSON has no sheets array.")
    props = drawing.get("properties", {})
    sheets = []
    issues = []
    for sheet in drawing["sheets"]:
        row = {
            k: sheet[k]
            for k in ("name", "index", "width", "height", "scale", "active", "boundingBoxPoints")
            if k in sheet
        }
        row["views"] = []
        row["annotations"] = []
        boxes = []

        def check_box(item, label, sheet=sheet):
            bounds = item.get("boundingBoxPoints") or {}
            try:
                x, y = bounds["min"]["x"], bounds["min"]["y"]
                right, top = bounds["max"]["x"], bounds["max"]["y"]
                outer = sheet["boundingBoxPoints"]
                if (
                    x < outer["min"]["x"]
                    or y < outer["min"]["y"]
                    or right > outer["max"]["x"]
                    or top > outer["max"]["y"]
                ):
                    issues.append(f"{label} extends off sheet")
            except (KeyError, TypeError):
                return None
            return x, y, right, top

        for view in sheet.get("views", []):
            label = f"{sheet.get('name')}/{view.get('name')}"
            if (view.get("errorState") or {}).get("value"):
                issues.append(f"{label} reports a view error")
            box = check_box(view, label)
            if box:
                for other, (x, y, r, t) in boxes:
                    if max(x, box[0]) < min(r, box[2]) and max(y, box[1]) < min(t, box[3]):
                        issues.append(f"Check overlapping view bounds for {label} and {other}")
                boxes.append((label, box))
            row["views"].append(
                {
                    k: view[k]
                    for k in (
                        "name",
                        "viewType",
                        "viewId",
                        "logicalId",
                        "orientation",
                        "scale",
                        "position",
                        "boundingBoxPoints",
                        "reference",
                        "errorState",
                    )
                    if k in view
                }
            )
        for annotation in sheet.get("annotations", []):
            entry = next((v for v in annotation.values() if isinstance(v, dict)), {})
            label = f"{sheet.get('name')}/{entry.get('logicalId', annotation.get('type'))}"
            check_box(entry, label)
            if entry.get("isDangling"):
                issues.append(f"{label} has a dangling reference")
            row["annotations"].append(
                {
                    "type": annotation.get("type"),
                    **{
                        k: entry[k]
                        for k in (
                            "logicalId",
                            "contents",
                            "frames",
                            "parentAnnotation",
                            "leaderPosition",
                            "targetPosition",
                            "isDatumTarget",
                            "arrowType",
                            "displayedValue",
                            "unit",
                            "measurement",
                            "textPosition",
                            "position",
                            "boundingBoxPoints",
                            "isDangling",
                            "edge1",
                            "edge2",
                            "point1",
                            "point2",
                            "centerPoint",
                            "chordPoint",
                        )
                        if k in entry
                    },
                }
            )
        sheets.append(row)
    return {
        "standard": props.get("standard"),
        "dimension_units": props.get("units"),
        "sheets": sheets,
        "issues": issues,
    }


def _save(app, stem, suffix, data):
    # Avoid overwriting earlier revisions or following an existing filename symlink.
    root = app.settings.export_dir
    try:
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=root, prefix=_safe_stem(stem)[:100] + "-", suffix="." + suffix, delete=False
        ) as f:
            f.write(data)
            return f.name
    except OSError as exc:
        raise OnshapeError(500, "Could not save the local drawing export.") from exc


def register(mcp, app, tool):
    @tool(title="Add drawing views", writes=True)
    async def add_drawing_views(
        document_id: DocumentId,
        element_id: ElementId,
        views: Annotated[list[View], Field(min_length=1, max_length=32)],
        workspace_id: WorkspaceId = None,
    ) -> dict[str, Any]:
        """Add views to a drawing tab in one modification. Use paper coordinates in sheet
        units and scale [numerator, denominator]. Inspect first for parent view IDs.
        Move existing views in a separate batch with kind=Move, logical_id and position."""
        return await _modify(app, document_id, workspace_id, element_id, views, True)

    @tool(title="Dimension drawing", writes=True)
    async def dimension_drawing(
        document_id: DocumentId,
        element_id: ElementId,
        dimensions: Annotated[list[Dimension], Field(min_length=1, max_length=100)],
        workspace_id: WorkspaceId = None,
    ) -> dict[str, Any]:
        """Place associative dimensions on drawing geometry. Use paper coordinates for
        text, model meters for reference coordinates. Radial takes center then chord.
        Diametric takes opposite chord points.
        Supply logical_id instead of references to edit placement or units. Separate edit
        batches from new dimensions. New dimensions use configured mm or inches by default."""
        default_unit = {"mm": "Millimeter", "in": "Inches"}.get(app.units.length_unit)
        for dim in dimensions:
            if not dim.logical_id and dim.unit is None:
                dim.unit = default_unit
        return await _modify(app, document_id, workspace_id, element_id, dimensions)

    @tool(title="Annotate drawing", writes=True)
    async def annotate_drawing(
        document_id: DocumentId,
        element_id: ElementId,
        annotations: Annotated[list[Annotation], Field(min_length=1, max_length=100)],
        workspace_id: WorkspaceId = None,
    ) -> dict[str, Any]:
        """Place notes, callouts and native hole callouts in one drawing modification.
        Position and text height use sheet units. Use model meters for leader coordinates."""
        return await _modify(app, document_id, workspace_id, element_id, annotations)

    @tool(title="Add requested GD&T to a drawing", writes=True)
    async def add_drawing_gdt(
        document_id: DocumentId,
        element_id: ElementId,
        user_requested: Annotated[
            bool,
            Field(
                strict=True,
                description="True only when the user explicitly requests GD&T.",
            ),
        ],
        datums: Annotated[list[DatumSymbol], Field(max_length=100)] | None = None,
        controls: Annotated[list[GeometricTolerance], Field(max_length=100)] | None = None,
        workspace_id: WorkspaceId = None,
    ) -> dict[str, Any]:
        """Opt-in only. Add native datum symbols and feature control frames to a drawing.
        Ordinary dimensions and manufacturing drawings never imply GD&T. Confirm the standard,
        units, geometry, tolerances, modifiers and datum order from user specifications.
        Use sheet positions and model references in meters. Inspect JSON and PDF afterward."""
        if not user_requested:
            raise InputError("GD&T requires an explicit user request.")
        items = [*(datums or []), *(controls or [])]
        if not items:
            raise InputError("Provide datum symbols or feature control frames.")
        return await _modify(app, document_id, workspace_id, element_id, items)

    @tool(title="Create native drawing", writes=True)
    async def create_drawing(
        document_id: DocumentId,
        name: Annotated[str, Field(min_length=1, max_length=100)],
        source_element_id: ElementId,
        part_id: str | None = None,
        views: Literal["one", "four", "suggested", "zero"] = "four",
        template: Template | Literal["blank"] | None = None,
        workspace_id: WorkspaceId = None,
    ) -> dict[str, Any]:
        """Create an editable drawing of a part, whole Part Studio or assembly in the same
        workspace. Set part_id for one part. Onshape arranges and scales four standard views
        by default. Use zero for manual layout. Omit template to select the saved document
        or personal template, then ANSI A landscape in the active units. Override with
        three template IDs. Pass "blank" only when explicitly requested."""
        if template is None:
            template = _default_template(app.units.length_unit)
        body = {"drawingName": name, "elementId": source_element_id, "views": views}
        if part_id:
            body["partId"] = part_id
        if isinstance(template, Template):
            body.update(
                templateDocumentId=template.document_id,
                templateWorkspaceId=template.workspace_id,
                templateElementId=template.element_id,
            )
        path = await _path(app, document_id, workspace_id)
        result = await app.client.post(path + "/create", body)
        return {
            "element_id": result.get("id"),
            "template": template.model_dump() if isinstance(template, Template) else template,
            "name": result.get("name", name),
            "workspace_id": path.rsplit("/", 1)[-1],
        }

    @tool(title="Inspect an Onshape drawing", read_only=True)
    async def inspect_drawing(
        document_id: DocumentId, element_id: ElementId, workspace_id: WorkspaceId = None
    ) -> dict[str, Any]:
        """Read sheet bounds, views, annotation positions and references via a JSON export.
        Check dangling references, view errors, possible overlaps and sheet overflow.
        Review the PDF for text collisions. The path contains the complete native JSON."""
        path = await _path(app, document_id, workspace_id, element_id)
        data = await _translate(app, document_id, path, "DRAWING_JSON")
        return {
            **_review(data),
            "path": _save(app, element_id, "json", data),
            "bytes": len(data),
        }

    @tool(title="Export drawing", read_only=True)
    async def export_drawing(
        document_id: DocumentId,
        element_id: ElementId,
        format: Literal["PDF", "DWG", "DXF"] = "PDF",
        filename: str | None = None,
        workspace_id: WorkspaceId = None,
    ) -> dict[str, Any]:
        """Download a drawing to the local exports folder. Multi-file results remain zipped."""
        path = await _path(app, document_id, workspace_id, element_id)
        data = await _translate(app, document_id, path, format)
        suffix = "zip" if data.startswith(b"PK") else format.lower()
        file = _save(app, filename or element_id, suffix, data)
        return {"path": file, "format": format, "bytes": len(data)}

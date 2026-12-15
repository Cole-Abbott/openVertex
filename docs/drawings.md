# Native Onshape drawings

Ask your agent to create an editable drawing from a specific part, Part Studio or assembly. For example, “Create a four-view study of the base plate in this workspace. Dimension the overall width, height and thickness in millimeters. Check the drawing and export a PDF.”

Drawing tabs are outside the scope of a restricted Part Studio grant. Use full desktop access and the appropriate Onshape permissions. The six tools are also available through the standalone server, subject to its read-only setting. Existing grants never change automatically.

## Create and inspect

Call `create_drawing` with the document and workspace IDs, a descriptive `name` and the model's `source_element_id`. Provide `part_id` for a single part. Omitting it includes the entire source tab. Onshape arranges and scales the standard views automatically. Choose `one`, `four`, `suggested` or `zero`. By default the desktop server selects the document’s saved template, then the personal template. Without a saved choice it uses [Onshape’s ANSI A landscape template](https://cad.onshape.com/documents/cbe6e776694549b5ba1a3e88/w/24d08acf10234dbc8d3ab585) in millimeters or inches to match the active units. The standalone server also uses this fallback. No template lookup request is needed.

For a one-time override supply the template tab’s `document_id`, `workspace_id` and `element_id` in `template`. Only pass `template="blank"` on explicit request. View count is independent of template choice. Verify the resulting title block and view placement before dimensioning.

Use the returned drawing `element_id` for every subsequent drawing operation. Inspect the actual geometry in the current workspace before drafting. A rollback can leave a drawing showing only some of the features listed in the model.

Call `inspect_drawing` once to get sheet bounds, views, references, annotation positions and any flagged issues. The result includes a local path to the complete drawing JSON. Source edges can be resolved with `get_body_details` on the source tab. Use fresh IDs after changes.

## Coordinates and units

- Paper positions are [x, y] in the sheet's own coordinate system. Check width, height, bounding boxes and existing view centers. Use the same coordinate system for note heights.
- Geometry reference coordinates are [x, y, z] in model meters. Convert source coordinates from configured CAD units before passing them as references.
- Display units belong to dimensions. A sheet can have an 8.5 by 11 paper area and default to meters for dimension text. New dimensions use the configured mm or inch preference. Set `unit` explicitly to `Millimeter` or `Inches` to override. Verify displayed values and units in the JSON and rendered PDF.

## Add or move views

Pass an array as `views` to `add_drawing_views`. Replace example IDs and positions with values for the current drawing.

```json
[
  {"kind":"TopLevel","source_element_id":"SOURCE","part_id":"PART","orientation":"left","position":[3.6,1.88],"scale":[2,1],"options":{"showViewLabel":true,"showScaleLabel":true}},
  {"kind":"Projected","parent_view_id":"EXISTING_VIEW","position":[6,5]}
]
```

Derived views require an existing parent. Section views take native `sectionType` and `attachmentPoints` in `options`, detail views take a `profile`, and auxiliary views take a `referenceEntity`. Follow the [Onshape drawing examples](https://onshape-public.github.io/docs/api-adv/drawings/) for these nested fields. Move existing views in a separate batch with `kind="Move"`, `logical_id` and `position`.

## Dimension and annotate

Pass an array as `dimensions` to `dimension_drawing`. The agent selects geometry and text placement. Onshape measures the geometry.

```json
[{
  "kind":"LineToLine",
  "first":{"view_id":"VIEW","deterministic_id":"EDGE_A"},
  "second":{"view_id":"VIEW","deterministic_id":"EDGE_B"},
  "position":[6.035,3.12],
  "unit":"Millimeter"
}]
```

PointToPoint, Radial and Diametric use point references with a view ID, geometry handle, model coordinate and appropriate snap mode. For Radial use center and chord points. For Diametric use opposite chord points. To edit an existing dimension's position or units, use the same kind and its `logical_id` in place of both references. Keep edits separate from new dimensions.

Use `annotate_drawing` with an `annotations` array. A Note or Callout takes text, position and optional height or leader. A HoleCallout takes a leader reference and text position. Let Onshape derive hole specifications. Do not infer manufacturing tolerances or process requirements.

## Verify and export

Batch related items in a single call. Each modification returns a job ID, status and individual results. A completed job can contain failures. Check `success` and individual results before continuing. For pending or uncertain writes, check `GET /drawings/modify/status/{id}` via the raw API before considering a retry. Avoid repeated polling.

Run `inspect_drawing` after edits. Bounding box checks can flag overlaps or off-sheet content. Visually review an `export_drawing` PDF for clearances, title blocks, readability and missing dimensions. DWG and DXF are also supported. Exports use a fresh local filename and preserve ZIP containers. Each inspection or export starts a translation, checks its status and downloads the result, so reuse the returned files. Track actual attempts with `usage_report`.

The live plate study exercised four automatic views, one scaled base view, moving a view, notes, associative line-to-line dimensions, unit edits, inspection and all three export formats. Custom templates, derived views, other dimension types and callouts still need live validation. This workflow requires drafting review before manufacturing.

## GD&T on explicit request

GD&T is off by default. Asking for a fully dimensioned drawing, a particular standard or a manufacturing drawing does not opt in. Preserve existing symbols. Only use `add_drawing_gdt` for explicitly requested datum symbols or geometric controls. The agent must set `user_requested=true` for that call. There is no persistent enable switch.

Before writing, confirm the applicable standard and units, the controlled geometry, any datum features in order, and the tolerance values and modifiers from the user's specification. Ask about missing information. Do not invent a tolerance or infer it from dimensions or manufacturing process.

- `datums` places native datum symbols. Each requires a label, paper position and a target point reference with a view ID, geometry handle and model coordinates in meters.
- `controls` places native feature control frames. Each requires a paper position, one or more frames, and either a geometry leader or the logical ID of a parent annotation.
- Each frame takes a characteristic and a decimal tolerance string in drawing units. Preserve trailing zeros. Use `diameter` and `modifier` (MMC or LMC) only when specified. Supply ordered `datums` entries with a label and optional boundary modifier (MMB or LMB).
- Available characteristics include position, flatness, straightness, circularity, cylindricity, parallelism, perpendicularity, angularity, line and surface profiles, and circular and total runout. The tool covers a subset of GD&T. It does not certify compliance with a drafting standard.

Check the results of each operation. Reinspect the drawing for dangling attachments, compare the exported frames to the supplied specification and review the rendered PDF before handoff. This feature targets drawing annotations only. It does not add semantic 3D model tolerances. Native GD&T rendering and attachment behavior still need a live drawing test. See [Onshape drawing annotations](https://onshape-public.github.io/docs/api-adv/drawings/) for the underlying API.

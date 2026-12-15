# Editable sketches and task usage

## A plate with two through slots

Plan the whole cross section before creating the base. Pass these shapes together in one `create_sketch` call with millimeters selected. Give the sketch a descriptive name such as **Mounting plate and adjustment slots**.

```json
[
  {"type":"rectangle", "corner1":[0,0], "width":40, "height":24},
  {"type":"slot", "start":[8,6], "width":4, "travel":8},
  {"type":"slot", "start":[30,8], "width":4, "travel":8, "axis":"y"}
]
```

Extrude the returned sketch once with `operation="new"` and a descriptive `part_name`. The perimeter encloses both slots, so the inner loops remain open. Check the resulting part and dimensions. Use separate features for blind pockets, native Hole operations and other independent details.

The first cap center stays fixed. Travel runs toward positive X or Y and measures the distance between cap centers. The example slots have an overall length of 12 mm. Both width and travel accept length variables like `#slotWidth`. Each slot contains two lines and two tangent semicircles that can be edited in Onshape.

## Tangent corners

Use a closed `profile` for complex outlines. Enter the original sharp corners in order without repeating the first point. Give each corner a radius or use zero to keep it sharp. Omit the radii array to keep all corners sharp.

```json
{"type":"profile","points":[[0,0],[30,0],[30,10],[12,10],[12,20],[0,20]],"radii":[0,2,0,2,0,0]}
```

Orthogonal outlines use horizontal and vertical relations, one anchor, and driving lengths. Angled outlines use fixed layout vertices. Rounded profiles keep the original perimeter as construction geometry so radius edits preserve the layout. A radius can reference a length variable. Keep enough straight length between adjacent fillets.

## Verification and request counts

1. Call `usage_report(action="start")` once per modeling task. The default action shows the current counts. One task can run at a time in each server process.
2. By default `create_sketch` reads the Onshape solver once after creation. For a batch in the desktop app, pass `verify=false` to defer those reads until `studio_audit`.
3. Run `studio_audit` at handoff. It reads the tab, parts and feature tree, then fetches all sketch statuses in one additional request if sketches exist. Check regeneration separately. Only `WELL_DEFINED` sets `solver_verified` to true. Investigate other solver states. An absent or failed check leaves the sketch unverified. Inspect the existing feature before attempting another write.
4. Call `usage_report(action="finish")` and report `task.attempts` and the breakdown in `task.by_tool`. These local reports use zero Onshape requests. Counts include failed attempts, retries and automatic checkpoint requests made by tools. OAuth token exchanges and locally blocked calls are excluded. Counts may differ from Onshape billing.

The task breakdown stays in memory until the next task starts or the server exits. Starting a task leaves the grant budget and cumulative ledger untouched.

"""Read authoritative sketch solve states in a single request per Part Studio."""

from .errors import JamcpError


async def verify_sketches(client, base, rows):
    for row in rows:
        row.update(solver_status="UNKNOWN", solver_verified=False)
    if not any(row.get("feature_id") for row in rows):
        return
    try:
        data = await client.get("/partstudios" + base + "/sketches")
    except (JamcpError, OSError, ValueError):
        # The write may have succeeded even if the verification read was denied.
        for row in rows:
            row["solver_warning"] = "Solver read unavailable. Check the sketch before continuing."
        return
    sketches = data.get("sketches") if isinstance(data, dict) else None
    statuses = {
        item["featureId"]: item["sketchSolveStatus"]
        for item in (sketches if isinstance(sketches, list) else [])
        if isinstance(item, dict)
        and isinstance(item.get("featureId"), str)
        and isinstance(item.get("sketchSolveStatus"), str)
    }
    for row in rows:
        status = statuses.get(row.get("feature_id"), "UNKNOWN")
        row.update(solver_status=status, solver_verified=status == "WELL_DEFINED")

"""Local full or single-studio approval. No model-facing grant methods."""

import asyncio
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from . import names
from .errors import ConfigError, InputError

READ = frozenset(
    [
        "get_settings",
        "usage_report",
        "studio_audit",
        "list_features",
        "list_parts",
        "get_body_details",
        "get_part_properties",
        "native_catalog",
        "feature_entities",
        "prepare_hole",
        "prepare_native",
        "list_variables",
        "capture_screenshot",
    ]
)
EDIT = frozenset(
    [
        "create_sketch",
        "extrude",
        "shell",
        "fillet",
        "chamfer",
        "circular_pattern",
        "linear_pattern",
        "mirror",
        "revolve",
        "boolean",
        "rename",
        "update_feature",
        "set_variable",
        "apply_native",
    ]
)
DENIED = "Denied by the local Part Studio grant. Review the active grant in the desktop CLI."


@dataclass(frozen=True)
class Target:
    document_id: str
    workspace_id: str
    element_id: str

    @classmethod
    def parse(cls, url):
        u = urlsplit(url)
        match = re.fullmatch(
            r"/documents/([0-9a-f]{24})/w/([0-9a-f]{24})/e/([0-9a-f]{24})/?", u.path
        )
        if u.scheme != "https" or u.netloc != "cad.onshape.com" or not match:
            raise InputError("Paste a cad.onshape.com workspace Part Studio URL.")
        return cls(*match.groups())

    @property
    def base(self):
        return f"/d/{self.document_id}/w/{self.workspace_id}/e/{self.element_id}"


class Ledger:
    """Reserve before sending, even if the response is lost. SQLite serializes competing clients."""

    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS grants (
                id TEXT PRIMARY KEY, target TEXT, editable INTEGER, cap INTEGER,
                used INTEGER, expires INTEGER, active INTEGER, created INTEGER)""")

    def revoke(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE grants SET active=0 WHERE active=1")

    def grant(self, target, editable, cap, hours):
        if not 1 <= cap <= 2500 or not 1 <= hours <= 168:
            raise InputError("Choose 1–2500 calls and 1–168 hours.")
        self._issue(vars(target), editable, cap, int(time.time()) + hours * 3600)

    def grant_full(self):
        self._issue("full", True, None, None)

    def _issue(self, target, editable, cap, expires):
        now = int(time.time())
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE grants SET active=0 WHERE active=1")
            db.execute(
                "INSERT INTO grants VALUES (?,?,?,?,0,?,1,?)",
                (
                    secrets.token_hex(16),
                    json.dumps(target),
                    int(editable),
                    cap,
                    expires,
                    now,
                ),
            )

    def status(self):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                """SELECT * FROM grants WHERE active=1 AND
                (expires>? OR (target=? AND expires IS NULL AND cap IS NULL AND editable=1))""",
                (time.time(), json.dumps("full")),
            ).fetchone()
            total = db.execute("SELECT coalesce(sum(used),0) FROM grants").fetchone()[0]
        if not row:
            return {"active": False, "local_attempts": total}
        target = json.loads(row[1])
        full = target == "full"
        return dict(
            full=full,
            active=True,
            id=row[0],
            target=None if full else target,
            editable=bool(row[2]),
            cap=row[3],
            used=row[4],
            remaining=None if full else row[3] - row[4],
            expires_utc_epoch=row[5],
            local_attempts=total,
        )

    def reserve(self, key):
        with closing(sqlite3.connect(self.path)) as db, db:
            changed = db.execute(
                """UPDATE grants SET used=used+1
                WHERE id=? AND active=1 AND ((expires>? AND used<cap)
                OR (target=? AND expires IS NULL AND cap IS NULL AND editable=1))""",
                (key, time.time(), json.dumps("full")),
            )
            if changed.rowcount != 1:
                raise ConfigError(
                    "Grant revoked, expired or budget spent. Inspect before retrying."
                )


class Pilot(httpx.AsyncBaseTransport):
    def __init__(self, ledger, inner=None):
        self.ledger = ledger
        grant = ledger.status()
        if not grant["active"]:
            raise ConfigError("No active local approval. Choose access in openVertex first.")
        self.key = grant["id"]
        self.full = grant["full"]
        self.target = None if self.full else Target(**grant["target"])
        self.editable = grant["editable"]
        self.allowed = READ | EDIT if self.editable else READ
        self.inner = inner or httpx.AsyncHTTPTransport()
        self.lock = asyncio.Lock()
        self.version = None
        self.checkpoint_attempted = False

    def current(self):
        grant = self.ledger.status()
        if grant.pop("id", None) != self.key:
            raise ConfigError("Grant changed or expired. Restart this server.")
        return grant

    def permits(self, method, path):
        b = self.target.base
        ps = "/partstudios" + b
        parts = "/parts" + b
        if method == "GET":
            return (
                path
                in {
                    ps + s
                    for s in (
                        "/features",
                        "/featurespecs",
                        "/bodydetails",
                        "/massproperties",
                        "/shadedviews",
                        "/boundingboxes",
                    )
                }
                or path == parts
                or path == "/documents" + b.split("/e/")[0] + "/elements"
                or path == "/elements" + b + "/configuration"
                or bool(
                    re.fullmatch(
                        parts + r"/partid/[A-Za-z0-9_+-]+/"
                        r"(massproperties|boundingboxes|shadedviews|bodydetails)",
                        path,
                    )
                )
            )
        if method != "POST":
            return False
        if path == ps + "/featurescript":
            return True
        if not self.editable:
            return False
        if path == f"/documents/d/{self.target.document_id}/versions":
            return self.checkpoint_attempted and not self.version
        return bool(
            self.version
            and (
                re.fullmatch(ps + r"/features(?:/updates|/featureid/[A-Za-z0-9_+-]+)?", path)
                or re.fullmatch("/metadata" + b + r"(?:/p/[A-Za-z0-9_+-]+)?", path)
            )
        )

    async def handle_async_request(self, request):
        url = request.url
        if url.scheme != "https" or url.port not in (443, None) or url.userinfo:
            raise ConfigError(DENIED)
        if (
            url.host == "oauth.onshape.com"
            and url.path == "/oauth/token"
            and request.method == "POST"
        ):
            self.current()
        elif self.full:
            # Onshape may redirect file downloads to unsigned object storage.
            if not url.host.endswith(".onshape.com") and (
                request.method != "GET" or "Authorization" in request.headers or request.content
            ):
                raise ConfigError(DENIED)
            self.ledger.reserve(self.key)
        else:
            match = re.fullmatch(r"/api/v[0-9]+(/.*)", url.path)
            if (
                url.host != "cad.onshape.com"
                or not match
                or not self.permits(request.method, match[1])
            ):
                raise ConfigError(DENIED)
            self.ledger.reserve(self.key)
        response = await self.inner.handle_async_request(request)
        if response.is_redirect and not self.full:
            await response.aclose()
            raise ConfigError("Unexpected redirect. Recheck the approved target.")
        return response

    async def aclose(self):
        await self.inner.aclose()

    async def before(self, app, tool, args):
        grant = self.current()
        if self.full:
            return
        if tool not in self.allowed:
            raise ConfigError(DENIED)
        if tool not in {"get_settings", "usage_report", "apply_native", "studio_audit"}:
            for key, value in vars(self.target).items():
                if args.get(key) != value:
                    raise InputError("Pass explicit approved document, workspace and element IDs.")
        if tool in {"prepare_native", "prepare_hole"} and (
            args.get("raw_parameters")
            or args["feature_type"]
            not in {
                "cPlane",
                "rib",
                "sheetMetalStart",
                "sheetMetalFlange",
                "shell",
                "hole",
                "fillet",
                "chamfer",
                "extrude",
                "sweep",
                "loft",
                "fitSpline",
                "thicken",
                "cPoint",
            }
        ):
            raise InputError("Pilot accepts selected native types and typed parameters only.")
        if tool not in EDIT:
            return
        if (
            tool == "extrude"
            and args.get("operation", "new") == "new"
            and (
                not (args.get("part_name") or "").strip()
                or names.is_default_part_name(args["part_name"])
            )
        ):
            raise InputError("Give the new part a descriptive part_name.")
        if tool == "rename":
            t = self.target
            part = args.get("part_id")
            rows = await app.parts(**vars(t)) if part else await elements(app, t)
            current = next(
                (
                    row.get("name")
                    for row in rows
                    if row.get("partId" if part else "id") == (part or t.element_id)
                ),
                None,
            )
            default = names.is_default_part_name if part else names.is_default_tab_name
            if not default(current) or not args["name"].strip() or default(args["name"]):
                raise InputError(
                    "Only rename placeholders to descriptive names. Existing name preserved."
                )
        if not self.version:
            if self.checkpoint_attempted or grant["remaining"] < 3:
                raise ConfigError(
                    "Cannot safely checkpoint. Check remaining calls and version history."
                )
            t = self.target
            if await app.element_type(**vars(t)) != "PARTSTUDIO":
                raise InputError("Expected a Part Studio.")
            self.checkpoint_attempted = True
            result = await app.client.post(
                f"/documents/d/{t.document_id}/versions",
                {
                    "documentId": t.document_id,
                    "workspaceId": t.workspace_id,
                    "name": "Before CAD edits "
                    + time.strftime("%Y-%m-%d %H-%M-%S", time.gmtime())
                    + " "
                    + secrets.token_hex(3),
                },
            )
            if not result.get("id"):
                raise ConfigError("Checkpoint unconfirmed. No modeling write sent.")
            self.version = result["id"]


async def elements(app, t):
    return await app.client.get(
        f"/documents/d/{t.document_id}/w/{t.workspace_id}/elements", {"elementId": t.element_id}
    )


def register(tool, app, pilot):
    @tool(title="Local grant and usage", read_only=True)
    async def usage_report() -> dict[str, object]:
        """Show access mode, local attempts, optional limits and checkpoint. No API call.
        Counts successful and failed REST attempts from this pilot only, not Onshape billing."""
        return {**pilot.current(), "checkpoint": pilot.version}

    @tool(title="Check Part Studio handoff", read_only=True)
    async def studio_audit(
        document_id: str | None = None,
        workspace_id: str | None = None,
        element_id: str | None = None,
    ) -> dict[str, object]:
        """Return parts and feature tree with naming, regeneration and sketch checks in three
        reads. Pass all three IDs in full mode. Skip separate list_parts and list_features.
        Heuristic only. Confirm solver state in Onshape before claiming full definition."""
        t = pilot.target
        if pilot.full or any(v is not None for v in (document_id, workspace_id, element_id)):
            chosen = Target.parse(
                f"https://cad.onshape.com/documents/{document_id}/w/{workspace_id}/e/{element_id}"
            )
            if not pilot.full and chosen != t:
                raise InputError(DENIED)
            t = chosen
        tab = next((x for x in await elements(app, t) if x.get("id") == t.element_id), {})
        if tab.get("elementType") != "PARTSTUDIO":
            raise InputError("Expected a Part Studio.")
        parts = await app.parts(**vars(t))
        tree = await app.client.get("/partstudios" + t.base + "/features")
        from .tools.inspection import feature_summary, part_summary

        app.remember_elements(t.document_id, t.workspace_id, [tab])
        return {
            **audit(tab, parts, tree),
            **feature_summary(tree),
            **part_summary(parts),
            "revision": tree.get("sourceMicroversion"),
            "variables": [
                {
                    k: v[k]
                    for k in ("name", "kind", "expression", "feature_id", "status", "configured_by")
                }
                for v in app.tree_variables(tree)
            ],
        }


def audit(tab, parts, tree):
    sketches = []
    for f in tree.get("features", []):
        if f.get("featureType") != "newSketch":
            continue
        cs = f.get("constraints", [])
        refs = {
            p.get("value")
            for c in cs
            for p in c.get("parameters", [])
            if str(p.get("parameterId", "")).startswith("local") and isinstance(p.get("value"), str)
        }
        loose = [
            x["entityId"]
            for x in f.get("entities", [])
            if x.get("entityId")
            and not any(r == x["entityId"] or r.startswith(x["entityId"] + ".") for r in refs)
        ]
        directional_only = []
        for entity in f.get("entities", []):
            if not entity.get("geometry", {}).get("btType", "").startswith("BTCurveGeometryLine"):
                continue
            ids = {entity.get(k) for k in ("entityId", "startPointId", "endPointId")} - {None}
            kinds = {
                constraint.get("constraintType")
                for constraint in cs
                for param in constraint.get("parameters", [])
                if str(param.get("parameterId", "")).startswith("local")
                and isinstance(param.get("value"), str)
                and param["value"] in ids
            }
            if kinds and kinds <= {"HORIZONTAL", "VERTICAL", "PARALLEL", "PERPENDICULAR"}:
                directional_only.append(entity.get("entityId"))
        sketches.append(
            {
                "name": f.get("name"),
                "no_local_constraints": loose,
                "only_directional_relations": directional_only,
                "constraint_count": len(cs),
                "solver_verified": False,
            }
        )
    return {
        "studio": tab.get("name"),
        "needs_tab_name": not tab.get("name") or names.is_default_tab_name(tab.get("name")),
        "unnamed_parts": [
            x.get("partId")
            for x in parts
            if not x.get("name") or names.is_default_part_name(x["name"])
        ],
        "states": {
            k: v.get("featureStatus")
            for k, v in tree.get("featureStates", {}).items()
            if v.get("featureStatus") != "OK"
        },
        "sketches": sketches,
    }

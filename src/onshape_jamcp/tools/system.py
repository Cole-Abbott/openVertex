"""Server/diagnostic tools."""

from typing import Any

from mcp.server.mcpserver import MCPServer

from ..app import App
from ..errors import OnshapeError
from ..preferences import ACTIVE, DEFAULTS
from ..updates import notification
from .common import Registrar


def register(mcp: MCPServer, app: App, tool: Registrar) -> None:
    @tool(title="Get server settings", read_only=True)
    async def get_settings(document_id: str | None = None) -> dict[str, Any]:
        """Read local settings and effective CAD preferences and desktop release notices.
        No Onshape request. Supply the
        document ID before modeling to include project overrides. Numeric tool lengths use
        length_unit. Convert one-off user dimensions before passing numbers."""
        settings = app.settings.public_dict()
        profile = ACTIVE.get() or {**DEFAULTS, "units": app.units.length_unit}
        return {
            **settings,
            "updates": await notification(app.pilot),
            "length_unit": app.units.length_unit,
            "units": app.units.name,
            "cad_preferences": profile,
        }

    @tool(title="Check Onshape connection", read_only=True)
    async def whoami() -> dict[str, Any]:
        """Check that the configured credentials (API keys or OAuth sign-in) really work, by asking
        Onshape which account they belong to: returns connected, user_id, name and the base_url in
        use. Use it first in a session or whenever another tool answers 401, and to tell a wrong
        key from a wrong document ID. Read-only, one request, nothing is changed. Onshape answers
        200 with an empty body to credentials it does not recognise, so this call treats that
        "anonymous" reply as a failure and explains how to fix the keys. It does not show which
        permissions (read / write / delete) the key has - a 403 from a modeling tool means the key
        lacks the write scope. For this server's own settings use `get_settings`."""
        info = await app.client.get("/users/sessioninfo")
        if not info.get("id"):
            # Onshape answers 200 with an empty body to requests it could not authenticate, so
            # a successful HTTP status alone does not prove the credentials work.
            raise OnshapeError(
                401,
                "Onshape answered but did not recognise the credentials (anonymous session)",
                hint=app.settings.auth_help,
            )
        return {
            "connected": True,
            "user_id": info.get("id"),
            "name": info.get("name"),
            "base_url": app.settings.base_url,
        }

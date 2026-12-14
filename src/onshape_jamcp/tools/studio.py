"""Feature Studio authoring, document checkpoints and explicit STEP upload."""

import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..app import App
from ..client import q
from ..errors import InputError
from .common import DocumentId, ElementId, Registrar


def studio_path(d, w, e=None):
    return f"/featurestudios/d/{q(d)}/w/{q(w)}" + (f"/e/{q(e)}" if e else "")


def register(mcp: MCPServer, app: App, tool: Registrar) -> None:
    @tool(title="Create Feature Studio", writes=True)
    async def create_feature_studio(
        document_id: DocumentId, workspace_id: str, name: str
    ) -> dict[str, Any]:
        """Create a new editable Feature Studio tab for a reusable custom tool."""
        return await app.client.post(studio_path(document_id, workspace_id), {"name": name})

    @tool(title="Read Feature Studio source", read_only=True)
    async def read_feature_studio(
        document_id: DocumentId, workspace_id: str, element_id: ElementId
    ) -> dict[str, Any]:
        """Read the current source, language version metadata and sourceMicroversion before
        editing."""
        return await app.client.get(studio_path(document_id, workspace_id, element_id))

    @tool(title="Update Feature Studio source", writes=True, destructive=True)
    async def update_feature_studio(
        document_id: DocumentId,
        workspace_id: str,
        element_id: ElementId,
        contents: str,
        source_microversion: str,
    ) -> dict[str, Any]:
        """Replace full source at a previously read revision. Checkpoint existing work first.
        Follow with inspect_feature_studio and a real instance test before reuse."""
        if not contents.strip() or not source_microversion.strip():
            raise InputError("Nonempty source and previous revision required.")
        data = await app.client.post(
            studio_path(document_id, workspace_id, element_id),
            {
                "btType": "BTFeatureStudioContents-2239",
                "contents": contents,
                "sourceMicroversion": source_microversion,
                "rejectMicroversionSkew": True,
            },
        )
        return {
            "post_completed": True,
            "revision": data.get("sourceMicroversion"),
            "source_matches_response": data.get("contents") == contents,
            "notices": data.get("notices", []),
        }

    @tool(title="Inspect exported Feature Studio definitions", read_only=True)
    async def inspect_feature_studio(
        document_id: DocumentId, workspace_id: str, element_id: ElementId
    ) -> dict[str, Any]:
        """Inspect exported definitions and notices. A definition alone cannot prove a feature
        regenerates. Test add_custom_feature in a scratch Part Studio."""
        data = await app.client.get(
            studio_path(document_id, workspace_id, element_id) + "/featurespecs"
        )
        return {
            "exports": [s.get("featureType") for s in data.get("featureSpecs", [])],
            "notices": data.get("notices", []),
            "errors": data.get("errors", []),
        }

    @tool(title="Checkpoint document workspace", writes=True)
    async def checkpoint_version(
        document_id: DocumentId, workspace_id: str, name: str, description: str = ""
    ) -> dict[str, Any]:
        """Make a named document version of the specified workspace for recovery or cross-document
        custom feature references. Includes all tabs."""
        return await app.client.post(
            f"/documents/d/{q(document_id)}/versions",
            {
                "documentId": document_id,
                "workspaceId": workspace_id,
                "name": name,
                "description": description,
            },
        )

    @tool(title="Import staged STEP file", writes=True)
    async def import_step(
        document_id: DocumentId, workspace_id: str, filename: str
    ) -> dict[str, Any]:
        """Upload an explicitly selected STEP file from ONSHAPE_IMPORT_DIR into the given
        workspace and request translation. Returns job metadata. No overwrite."""
        root = os.environ.get("ONSHAPE_IMPORT_DIR")
        if (
            not root
            or Path(filename).name != filename
            or Path(filename).suffix.lower() not in (".step", ".stp")
        ):
            raise InputError("Use only a .step or .stp basename in ONSHAPE_IMPORT_DIR.")
        path = Path(root) / filename
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 100 * 1024 * 1024:
            raise InputError("Expected a regular staged file up to 100 MiB.")
        data = path.read_bytes()
        if not data.lstrip().startswith(b"ISO-10303-21;"):
            raise InputError("Missing STEP Part 21 header.")
        return await app.client.upload_step(
            f"/blobelements/d/{q(document_id)}/w/{q(workspace_id)}", filename, data
        )

    @tool(title="Check STEP translation", read_only=True)
    async def translation_status(translation_id: str) -> dict[str, Any]:
        """Read translation state once. Inspect resultElementIds and verify resulting dimensions
        when DONE."""
        return await app.client.get(f"/translations/{q(translation_id)}")

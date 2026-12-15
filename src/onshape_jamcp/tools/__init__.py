"""MCP tool definitions, grouped by theme. Each module exposes ``register(mcp, app, tool)``."""

from mcp.server.mcpserver import MCPServer

from ..app import App
from ..usage import register_usage
from . import (
    assembly,
    configurations,
    custom,
    documents,
    drawings,
    inspection,
    modeling,
    naming,
    native,
    output,
    patterns,
    raw,
    shaping,
    studio,
    system,
    variables,
)
from .common import make_registrar


def register_all(mcp: MCPServer, app: App) -> None:
    tool = make_registrar(mcp, app)
    register_usage(tool, app)
    if app.pilot:
        from ..pilot import register

        register(tool, app, app.pilot)
    for module in (
        system,
        documents,
        drawings,
        inspection,
        variables,
        configurations,
        assembly,
        modeling,
        patterns,
        shaping,
        naming,
        native,
        studio,
        custom,
        output,
        raw,
    ):
        module.register(mcp, app, tool)

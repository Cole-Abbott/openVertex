# Connecting local assistants

Use the client selector in openVertex to register one client at a time. Every registration points to the same local Python executable and uses the same grant. No keys belong in client configuration.

| Client | Setup helper argument | Registration |
|---|---|---|
| Codex | `codex` | Codex CLI, user configuration |
| Claude Code | `claude` | [Claude Code CLI](https://code.claude.com/docs/en/mcp), user scope |
| Cursor | `cursor` | [MCP settings](https://cursor.com/docs/context/mcp), user-level `~/.cursor/mcp.json` |
| Google Antigravity | `antigravity` | [Local MCP configuration](https://antigravity.google/docs/mcp/) in `~/.gemini/config/mcp_config.json` |
| Other stdio clients | `config` action | Agent-assisted manual import, experimental |

For an additional client, ask the agent to reuse the existing checkout and grant, select the new client in the window, then register and verify. Restart the connection if needed. End-to-end verification means the client itself can call usage_report. An isolated local check does not confirm client approval.

## Google Antigravity

Choose **Antigravity** for the local app, IDE or CLI. They share the user-level configuration, so this can make openVertex available across workspaces. The agent installs the [CAD skill](https://antigravity.google/docs/skills/) in `~/.gemini/config/skills/openvertex-cad/`. Remote sessions cannot reach the local server.

After registration, refresh **MCP Servers** in Antigravity or open `/mcp` in the CLI. Check that **onshape-pilot** is enabled. Ask Antigravity to call only `usage_report` to verify the connection without spending Onshape quota. The setup helper checks the local server separately. If the client hides a tool, review its tool filters and workspace overrides with the user. Preserve intentional restrictions.

## For agents

For compatible clients that use an mcpServers JSON map, run `sh scripts/agent-setup config` (Windows PowerShell uses `.\scripts\agent-setup.cmd config`) after preparing the environment. Merge only the named entry through the client's supported interface with user approval. The command prints the absolute executable and arguments for this checkout. It contains no secrets. For VS Code use the client's [stdio server configuration](https://code.visualstudio.com/docs/agent-customization/mcp-servers) with a servers map instead. Configure user-level settings to avoid committing a local path. Do not register the unrestricted upstream command. If in doubt, leave the existing config intact.

For removal, verify that the stored command and arguments match this checkout. Remove only onshape-pilot via the selected client's settings or CLI. Preserve unrelated entries. Disconnecting one client leaves all other clients and the shared grant active.

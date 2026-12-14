# openVertex

Use Codex on your Mac to inspect and edit native Onshape features. Give the assistant a Part Studio link, set a request budget, and keep editing the resulting model in Onshape.

**v0.1.0 · macOS beta · MIT** — openVertex uses a private Onshape OAuth app. It is independent of Onshape and OpenAI. Start with a disposable document.

## Try it

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and the [Codex CLI](https://developers.openai.com/codex/cli/). Clone the repo into a folder you plan to keep. Review the launcher before running it.

```sh
git clone https://github.com/Cole-Abbott/openVertex.git
cd openVertex
./openVertex.command
```

1. In the setup window, select **Connect Onshape**. Register a Connected Desktop App in [Onshape Developer settings](https://cad.onshape.com/user/developer) using `http://localhost:18339/callback` as the redirect URL. Use Read for inspection and add Write for modeling. Leave Delete off.
2. Enter your OAuth client ID and secret in the local form and authorize in your browser. Keep credentials out of chat, Git and issue reports.
3. Choose one Part Studio. The default grant is read-only for two hours and 25 REST attempts. Review the proposed permissions before enabling edits.
4. Register **onshape-pilot** and restart the MCP connection in Codex. Disable other unrestricted Onshape servers when trying the pilot.

Try this first.

> Use only onshape-pilot. Show my remaining budget, inspect the approved Part Studio and flag unnamed parts and unconstrained sketch entities. Make no changes.

## What you can do

- Inspect parts, feature history, geometry, measurements and shaded views.
- Build editable sketches, extrusions, shells, fillets, chamfers, patterns and mirrors.
- Discover native feature definitions and preview selected operations, including Hole, Rib, offset planes and sheet metal. A preview validates the proposed request locally. Check geometry after applying it.
- Track REST attempts across restarts and revoke the grant locally. A scoped editing session creates a named version of **the whole workspace** before its first write. Recovery is manual.

The scoped server exposes 13 tools in read-only mode and 27 with editing enabled. It excludes arbitrary REST calls, user-supplied FeatureScript execution and file transfers. Use the desktop launchers described here. The underlying JAMCP modules include broader capabilities outside this profile.

## Limits and privacy

Private OAuth requests count toward [Onshape's API allocation](https://onshape-public.github.io/docs/auth/limits/). Each REST attempt counts toward the local cap, including retries. Budget exhaustion can interrupt a multi-step edit. Inspect the feature tree before retrying. Verify sketch constraints in Onshape, since the local audit cannot prove full definition.

The studio grant is enforced locally by this server. The OAuth token can have broader access. CAD information and rendered images may be processed by your AI provider. Review [permissions and data handling](docs/data.md) before working with confidential designs.

[Setup and revocation](docs/pilot.md) · [Tool reference](docs/tools.md) · [MIT license](LICENSE)

## Development

```sh
uv sync --frozen --managed-python --python 3.12
uv run --frozen python -m pytest -q
uv run --frozen python scripts/gen_tools_doc.py --check
```

Tests use simulated Onshape responses and local loopback callbacks. Live checks have covered OAuth, scope enforcement, version creation and renaming. Some modeling operations were tested separately through the underlying API-key integration. Coverage varies by feature.

## Credits

Derived from [YBalan/onshape-jamcp 1.1.4](https://github.com/YBalan/onshape-jamcp/tree/60b3a508e499bbc935f23adac972c7a84edc7f09). The original MIT license and [upstream changelog](docs/upstream-changelog.md) are included. openVertex adds a macOS setup window, scoped desktop access, request budgeting, native feature previews and modeling checks.

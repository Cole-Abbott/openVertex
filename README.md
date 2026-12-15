# openVertex

Already installed? Ask your agent **“Update openVertex.”** For older betas, [copy the one-time update prompt](https://openvertex.coleabbott.xyz/#update). During use, beta 4 checks GitHub daily and lets the agent report available releases. Installation requires your approval. [Update options and recovery](https://github.com/Cole-Abbott/openVertex/blob/main/docs/updates.md)

Use Codex, Claude Code, Cursor or Antigravity on macOS, Linux or Windows to inspect and edit native Onshape features. Give the assistant a document link or name and keep editing the resulting model in Onshape.

**v0.2.0-beta.4 · macOS, Linux and Windows · MIT** — openVertex uses a private Onshape OAuth app. It is independent of Onshape and OpenAI. Start with a disposable document.

[Native drawing guide](docs/drawings.md) · [Beta walkthrough](docs/beta.md) · [Client support](docs/clients.md) · [Give feedback](https://github.com/Cole-Abbott/openVertex/issues/new/choose) · [Report security issues privately](SECURITY.md)

## Set up with your agent

[Choose your client and copy the setup prompt](https://openvertex.coleabbott.xyz/#setup) or paste this into your local agent.

> Help me set up openVertex for Onshape. Follow https://github.com/Cole-Abbott/openVertex/blob/main/AGENTS.md and handle the installation for me.

[Agent instructions](AGENTS.md) · [Step-by-step setup for agents](docs/agent-setup.md) · [Manual setup](docs/pilot.md)

**Windows** support is experimental. Use a native Windows desktop session with a browser and Windows Credential Manager. The agent handles setup without WSL.

**Linux** requires a graphical session with X11 or XWayland, a browser and an unlocked Secret Service keyring such as GNOME Keyring. See [agent setup](docs/agent-setup.md).

Your local agent handles the download, dependencies and connection check. **You never need to type a Terminal command.** You create or select a private OAuth app, enter the credentials in the openVertex window, approve access and confirm client registration. Keep credentials out of chat.

**Full access is the default for new setups.** Select **Allow full access** once. All 58 tools are available across documents within your OAuth and Onshape permissions until revoked. There is no local timer, request cap or automatic version checkpoint. This includes raw API calls, file transfers and potentially destructive edits. Existing grants stay unchanged until you choose a new one.

Choose **Restrict access** if you want a single Part Studio, read-only access or an enforced budget and expiry. You can change or revoke access in the openVertex window.

Try a free local check first.

> Use onshape-pilot to show my access mode and local request count. Make no Onshape requests.

## Make it model your way

The setup agent installs the [openVertex CAD skill](src/onshape_jamcp/skills/openvertex-cad/SKILL.md) and offers a short [preferences walkthrough](docs/preferences.md). Choose recommended defaults, customize them or skip. You can later say “Remember that I use FDM and metric hardware” or “Use inches only for this document”. Preferences stay on this computer across updates and do not change access permissions.

## What you can do

- Inspect parts, feature history, geometry, measurements and shaded views.
- Build editable sketches, extrusions, shells, fillets, chamfers, patterns and mirrors.
- Discover native feature definitions and preview selected operations, including Hole, Rib, offset planes and sheet metal. A preview validates the proposed request locally. Check geometry after applying it.
- Find and create documents, work across tabs, configure parts, insert assembly instances and add mates.
- Author FeatureScript in Feature Studios, use custom features, transfer STEP files and call the Onshape REST API.
- Track requests across restarts and revoke access locally. Use checkpoint_version when you want a recovery point.

## Spend fewer requests

- Share a workspace tab link when you know the target. The agent can use its IDs directly.
- Combine the perimeter and through slots in one sketch and extrusion. See [editable profiles and task usage](docs/modeling.md).
- Use studio_audit for a combined part list and feature tree in three reads, plus one solver read for all sketches when present. Check for WELL_DEFINED before handoff.
- Repeated identical variable expressions skip redundant writes. Group variable changes with set_variable and feature edits with update_feature. Check usage_report locally before and after a task.

## Limits and privacy

Private OAuth requests count toward [Onshape's API allocation](https://onshape-public.github.io/docs/auth/limits/). The local counter tracks attempts including retries. It does not measure your annual balance. Restricted mode offers 13 read-only or 27 editing tools and creates a workspace version before the first edit per process. Budget exhaustion can interrupt a multi-step edit. Inspect the feature tree before retrying.

Optional scope restrictions are enforced locally by this server. The OAuth token can have broader access. CAD information and rendered images may be processed by your AI provider. Review [permissions and data handling](docs/data.md) before working with confidential designs.

[Setup and revocation](docs/pilot.md) · [Tool reference](docs/tools.md) · [MIT license](LICENSE)

## Development

```sh
uv sync --frozen --managed-python --python 3.12
uv run --frozen python -m pytest -q
uv run --frozen python scripts/gen_tools_doc.py --check
```

Tests use simulated Onshape responses and local loopback callbacks. Live checks have covered OAuth, scope enforcement, version creation and renaming. Some modeling operations were tested separately through the underlying API-key integration. Coverage varies by feature.

## Credits

Derived from [YBalan/onshape-jamcp 1.1.4](https://github.com/YBalan/onshape-jamcp/tree/60b3a508e499bbc935f23adac972c7a84edc7f09). The original MIT license and [upstream changelog](docs/upstream-changelog.md) are included. openVertex adds a desktop setup window, scoped desktop access, request budgeting, native feature previews and modeling checks.

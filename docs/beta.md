# Try openVertex on macOS, Linux or Windows

Already installed? Ask your agent **“Update openVertex.”** For older betas, [copy the one-time update prompt](https://openvertex.coleabbott.xyz/#update). During use, beta 4 checks GitHub daily and lets the agent report available releases. Installation requires your approval. [Update options and recovery](https://github.com/Cole-Abbott/openVertex/blob/main/docs/updates.md)

The GitHub beta is free, open source and independent of Onshape. It uses your private Onshape OAuth application. You need Developer settings in your account and a local agent that can run tools on macOS, Linux or Windows. Your Onshape and AI provider plans still apply.

## Install without typing commands

1. [Choose Codex, Claude Code, Cursor or Antigravity](https://openvertex.coleabbott.xyz/#setup). Paste the setup prompt into your chosen local agent. If it cannot find the project, share [the agent instructions](https://github.com/Cole-Abbott/openVertex/blob/main/AGENTS.md). Your agent handles the download, environment and local check.
2. In the openVertex window, confirm the client at the top. Open **Connect Onshape** and follow the field guide. Use your own account and private Connected Desktop App. For inspection only, check document Read. Add document Write for modeling. Keep the other permissions off unless needed. Enter both credentials only in the local window.
3. **Allow full access** enables all 58 tools across documents permitted by your account and app until you revoke it. This includes raw API requests and potentially destructive actions, with no automatic version or local cap. For a limited trial, **Restrict access** to one disposable Part Studio. The suggested 25 attempts and two hours apply only in restricted mode.
4. Confirm **Register onshape-pilot**. Approve the server in the client if prompted. Ask your agent to verify it locally. In a new chat, ask the client to run only usage_report. It should show the grant without reading a design.

The setup helper adds a user-level connection. Every connected client shares the same sign-in and limits. Codex uses its CLI. Claude Code uses its CLI with user scope. Cursor and Google Antigravity use their respective global MCP JSON files. Antigravity CLI recognized the server in an isolated test profile. In-app verification is still needed. If your chosen client does not support local tools, use another local agent to install it. [Other stdio clients](clients.md) may require manual configuration.

## A first test

Start with a disposable workspace. Free-plan documents can be public, so use a generic example. Keep client approvals enabled. Use a blank Part Studio and give your agent its workspace tab link privately. Skip live tests if you do not want to use your API allowance.

**Inspect** — Ask the following. A studio audit normally makes three REST requests for an empty studio or four when it includes sketches.

> Use only onshape-pilot. Run studio_audit once on this Part Studio. Show the feature tree, part names, variable expressions and any issues. Make no changes. Report local attempts before and after.

**Model** — Optional, requires editing. This takes several requests. Set a budget that works for you or stop after inspection.

> In this empty Part Studio, make an 80 × 56 × 8 mm mounting plate. Fully constrain the centered sketch, name the part and name the default tab. Use four native 8 mm through holes, each 9 mm from its two nearest edges. Keep the features editable. Check the result and report any uncertainty.

**Revise** — Ask to change the thickness to 10 mm without rebuilding the tree. Check in Onshape that the dimensions, four holes, part name and sketch constraints are correct. Check that every sketch in the audit reports WELL_DEFINED. Ask for the task request count and breakdown by tool.

**Slotted plate** — In another empty Part Studio, try the [two-slot example](modeling.md). Expect one sketch and one extrusion. Check that the slots stay open when you edit the thickness and that the sketch reports WELL_DEFINED.

## Troubleshooting and removal

**Duplicate application name** — Change only **Name**. If your setup window shows just `openVertex`, append a hyphen and the last eight characters of your generated Primary format. Keep the Primary format and redirect URL unchanged and retry. Existing working apps need no changes.

- **Sign-in fails** — Use the same app’s current secret and client ID, including trailing equals signs. Match the redirect URL exactly. Keep only one sign-in window active. Never post credentials or screenshots of them.
- **Connected locally but rejected by Onshape** — Local verification checks server startup and tools. For a revoked grant use **Change sign-in**. For permission errors review the app’s document permissions. A new sign-in requires a new local grant.
- **Missing tools** — Confirm the selected client, review the access mode and reconnect the MCP server after a change. Confirm that another project-level server does not shadow onshape-pilot. Keep older installations intact until you choose which to use.
- **Request limit or uncertain edit** — Stop. Check the document and version history before retrying. Local attempts include retries and failures. Check your official allowance in Onshape Developer settings.
- **Stop using the beta** — Use **Revoke access** to stop new local calls or **Sign out locally** to also remove saved credentials. Revoke the app separately in Onshape under My account → Applications. Ask your agent to remove only the matching registration after checking its executable path. Remove the checkout after disconnecting all clients. [Review remaining files](data.md).

## Tell us what happened

[Share feedback](https://github.com/Cole-Abbott/openVertex/issues/new?template=beta.yml) or [report a bug](https://github.com/Cole-Abbott/openVertex/issues/new?template=bug.yml). Include the step where you needed help and the local request count if known. Reports are public. Keep confidential information out. [Security reports are private](https://github.com/Cole-Abbott/openVertex/security/advisories/new).

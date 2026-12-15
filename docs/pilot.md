# openVertex for macOS, Linux and Windows

This desktop beta runs a local MCP server over stdio. It is separate from the full personal API-key integration. There is no public listing or quota exemption. Your private OAuth application owner pays for counted calls out of their allocation.

## Guided setup

On Linux or Windows, use [agent setup](agent-setup.md) in a graphical session. On macOS, open [openVertex.command](../openVertex.command) from a stable folder. The launcher opens a setup window and uses uv to install the locked packages on first use. Install uv and your chosen client first. Codex and Claude Code require their respective CLI. Select your client at the top of the window. This source distribution is unsigned. Review it before running.

1. Select **Connect Onshape**. Use **Open Developer settings** → **OAuth applications** → **Create new OAuth application**. Copy the [form values](agent-setup.md#new-app-or-existing-app) from the openVertex window, including the generated Primary format. Select **Next · Enter keys** before clicking **Create application** in Onshape. Paste the one-time secret immediately. Copy the client ID from **Keys and secret**. If you already have both, use **I already have keys**. Select **Sign in with Onshape**, approve in the browser and wait for **Sign-in saved** in openVertex. Never send keys in chat.
2. Select **Allow full access** for the default profile. Review and confirm once. The agent can use all 51 tools on documents allowed by your account and app, including destructive actions, raw REST calls and file transfers. Full access persists until revoked with no local cap, timer or automatic version. For narrower access, select **Restrict access**, paste one workspace Part Studio URL, choose read-only or editing, and confirm the request cap and duration. A new sign-in requires fresh approval.
3. Select **Register onshape-pilot** and confirm in the selected client. If the window already says Registered, skip this step. Restart the MCP connection after any grant change. Ask the assistant to check usage_report. Disable any other unrestricted Onshape server when testing the pilot.

Returning users can switch profiles or select **Revoke access** directly. Existing grants retain their original limits. Expiry never grants full access. Opening or refreshing the window checks local state only. It does not validate token freshness with Onshape. Use **Sign out locally** to remove saved credentials for all clients.

## Legacy Codex manager

1. With a reviewed source checkout, open [Manage Onshape Pilot.command](../Manage%20Onshape%20Pilot.command). It uses the existing virtual environment or installs locked dependencies with uv. Codex CLI is needed for menu items 7 and 8. Keep the installation path stable.
2. Use your own **private** OAuth application in [Onshape developer settings](https://cad.onshape.com/user/developer). Register the exact callback `http://localhost:18339/callback`. Use Read and Write for modeling. Enable Delete only if desired. Do not distribute client credentials. [OAuth flow](https://onshape-public.github.io/docs/auth/oauth/)
3. Choose 1 and sign in via the browser. Reopen the manager and choose F for full access. For restricted access choose 2 for a disposable Part Studio. Paste its workspace URL. Version and microversion links are rejected. Restricted approval initially expires after two hours or 25 REST attempts. A new grant replaces the previous one.
4. Choose 7 to register **onshape-pilot** in Codex. Disable any unrestricted Onshape connection when testing the pilot. Restart the MCP connection after changing grants. The pilot cannot restrict a different server, shell access or an independent local program.
5. Ask Codex to use only onshape-pilot and call usage_report. Check mode and any active limits. In full mode supply all three workspace tab IDs to studio_audit. Run studio_audit to inspect names and possible sketch issues. Usage reports use no Onshape requests. An audit uses three reads plus one shared solver read when sketches exist. See [modeling and usage](modeling.md).
6. For restricted writes, use 3 and confirm EDIT. Each server process creates a permanent named version covering **all tabs in the workspace** before the first modeling write. Restarting the server can create another version on the next edit. An unconfirmed checkpoint blocks edits. Recovery is manual in Onshape Versions and History.
7. Choose 4 to view attempts, 5 to revoke the local grant, 6 to remove local OAuth credentials or 8 to unregister the pilot. For remote revocation, remove the app from Onshape's authorized applications. Revocation cannot cancel an in-flight operation.

## Full access

Use checkpoint_version when a recovery point is needed. Stage STEP imports in the `imports` directory of the [local data folder](data.md) or the configured ONSHAPE_IMPORT_DIR. Look for exports under `views/exports` in the same application support folder. Use usage_report for local attempt counts. Onshape quota and OAuth permissions still apply.

## Restricted access

Provide the exact approved IDs for each tool. A new extrusion needs part_name. Rename targets with user-defined names are rejected by a placeholder check. A user-chosen name that looks exactly like a default is indistinguishable. Review names after multi-body operations. Axis-aligned lines use a fixed start, direction and length. Diagonal standalone lines use fixed endpoints. A point is fixed by default. Prefer dimensioned driving references when designing. Check solver_status for each sketch in studio_audit. Only WELL_DEFINED verifies a sketch.

Use native_catalog for current IDs. For a sheet-metal blank, prepare_native accepts regionSketch with an existing sketch feature ID and process THICKEN. Use prepare_hole for native drilling. Review the target, inputs and revision before apply_native. API passthrough, arbitrary scripts, raw parameter objects, deletion endpoints, STEP transfers and cross-document tools are excluded from this profile. Editing still allows changes that remove material or merge bodies.

The ledger counts attempted REST requests, including retries, failed and interrupted attempts. It excludes OAuth calls and all traffic outside this profile. It persists across restarts. Replacing a grant gives it a new budget. Check Onshape for authoritative annual usage. The cap can interrupt a multi-request action after a write. Inspect the tree and version history before resuming.

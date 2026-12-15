# Permissions and data handling

## Permission rationale

Read access supports inspecting accessible documents, geometry, metadata, feature definitions and rendered views. Write access supports native feature creation, parameter edits, naming and a recovery version for the workspace. Full mode exposes all tools including raw REST requests, arbitrary FeatureScript, staged file uploads and exports. The agent can act across documents within the permissions of your account and OAuth app. Include Delete only if you want deletion. Full mode has no automatic checkpoint, local request cap or expiry. Restrict access for a single Part Studio with a local budget, expiry and optional editing. Local restrictions apply only to this server.

## Local storage and AI processing

The desktop pilot connects to Onshape directly. The OAuth client credentials are stored in the macOS login Keychain, the Linux desktop keyring via Secret Service or Windows Credential Manager (local to this computer). OAuth access and refresh tokens use a local file protected by the user profile permissions on Windows and mode 0600 on macOS and Linux. The data folder is `~/Library/Application Support/Onshape CAD Pilot` on macOS, `%LOCALAPPDATA%\openVertex` on Windows and `$XDG_DATA_HOME/openvertex` on Linux (default `~/.local/share/openvertex`). The app stores the token file, screenshots, staged imports, exports and a SQLite ledger with target IDs, grant times, modes and counts. Local logout removes the credential pair and token file. It retains the ledger and local CAD files. To erase remaining data, stop the pilot and remove its local data folder after reviewing anything needed for retention.

The MCP client can receive document identifiers, geometry, feature values, names, tool results and images. These may be processed remotely by the selected AI provider. The pilot has no model training pipeline. AI processing, retention and training depend on the user's client, provider and plan. Confirm permission before using confidential designs.

## GitHub beta

The project website serves static files from Vercel. The example model and tool search run in your browser. The site has no analytics script, account form or OAuth endpoint. Vercel handles ordinary web requests. The setup button copies a text prompt only when clicked. The local server has no automatic feedback or telemetry upload to the project. GitHub Issues are public. Submit security concerns through [private reporting](../SECURITY.md).

Codex, Claude Code, Cursor and Antigravity share local credentials and grant state. **Sign out locally** removes the token file and stored credential pair and revokes the local grant. It leaves client registrations, chat histories, exports, imports, screenshots and the local usage ledger in place. Disconnect clients before removing their entries. Review files in the data folder before deleting anything. Revoke remote permission separately in Onshape under My account → Applications. Use each assistant’s own privacy controls to manage its history. The application cannot recall data already transmitted to a provider.


## CAD preferences

[Personal and per-document preferences](preferences.md) persist outside the checkout. The selected client can receive effective preferences through get_settings, including versioned tool links in full mode. All local clients share the profiles. Signing out retains them. The bundled skill contains no personal profile or credentials.

## Release checks

During desktop use, settings and usage tools check the public GitHub releases feed at most once per 24 hours by default. GitHub receives the network request, including the IP address and updater user agent. No Onshape credentials, document data, usage counts, client identity or installed version are submitted. Ask the agent to [disable automatic checks](updates.md). Explicit updates contact GitHub and uv package sources. Update settings, cached metadata and previous install folders are kept in a hidden sibling directory named .NAME-openvertex-updates. Backups can contain prior source, local files, Git history and environments. Review these separately when removing openVertex.

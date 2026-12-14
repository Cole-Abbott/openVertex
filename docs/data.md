# Permissions and data handling

## Permission rationale

Read access supports inspecting accessible documents, geometry, metadata, feature definitions and rendered views. Write access supports native feature creation, parameter edits, naming and a recovery version for the workspace. Full mode exposes all tools including raw REST requests, arbitrary FeatureScript, staged file uploads and exports. The agent can act across documents within the permissions of your account and OAuth app. Include Delete only if you want deletion. Full mode has no automatic checkpoint, local request cap or expiry. Restrict access for a single Part Studio with a local budget, expiry and optional editing. Local restrictions apply only to this server.

## Local storage and AI processing

The desktop pilot connects to Onshape directly. The OAuth client credentials are stored in the macOS login Keychain. OAuth access and refresh tokens use a local user-only file. Under ~/Library/Application Support/Onshape CAD Pilot the app stores the token file, screenshots, staged imports, exports and a SQLite ledger with target IDs, grant times, modes and counts. Local logout removes the credential pair and token file. It retains the ledger and local CAD files. To erase remaining data, stop the pilot and remove its local data folder after reviewing anything needed for retention.

The MCP client can receive document identifiers, geometry, feature values, names, tool results and images. These may be processed remotely by the selected AI provider. The pilot has no model training pipeline. AI processing, retention and training depend on the user's client, provider and plan. Confirm permission before using confidential designs.

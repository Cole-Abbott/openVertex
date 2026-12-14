# Permissions and data handling

## Permission rationale

Read access supports inspecting the selected Part Studio, geometry, metadata, feature definitions and rendered views. Write access supports native feature creation, parameter edits, naming and a recovery version for the workspace. The pilot limits requests locally. The underlying OAuth grant can be broader. Do not request delete, sharing, billing or enterprise administration privileges.

## Local storage and AI processing

The desktop pilot connects to Onshape directly. The OAuth client credentials are stored in the macOS login Keychain. OAuth access and refresh tokens use a local user-only file. Under ~/Library/Application Support/Onshape CAD Pilot the app stores the token file, screenshots and a SQLite ledger with target IDs, grant times, modes and counts. Local logout removes the credential pair and token file. It retains the ledger and screenshots. To erase remaining data, stop the pilot and remove its local data folder after reviewing anything needed for retention.

The MCP client can receive document identifiers, geometry, feature values, names, tool results and images. These may be processed remotely by the selected AI provider. The pilot has no model training pipeline. AI processing, retention and training depend on the user's client, provider and plan. Confirm permission before using confidential designs.

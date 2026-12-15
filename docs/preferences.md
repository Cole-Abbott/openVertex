# CAD preferences for openVertex

Tell your agent “Walk me through my CAD preferences”, “Always use inches” or “Use ISO fasteners for this document”. A project is an Onshape document, including all its workspaces and tabs. A one-time request affects the current task only.

The desktop server resolves choices in this order, highest priority first.

1. Your current instruction, applied by the agent.
2. Choices saved for the document.
3. Your personal profile on this computer.
4. Recommended defaults.

The server applies units and drawing templates to typed CAD operations and returns the other choices as guidance for the agent. Preferences cannot enable editing, increase budgets or grant access. They do not change the Onshape document’s display settings. Raw REST requests use the API’s own units.

## Setup interview for agents

After registration, **offer the interview before announcing completion**, even if local verification succeeds immediately. Check `preferences_configured`. Reuse existing choices across clients and upgrades. When the user has a profile, offer to review it only if they ask. Use the steps below yourself. Users never need to enter commands.

> Would you like the recommended CAD defaults, a quick walkthrough, or to skip for now? I normally use millimeters, ISO fasteners, fully constrained sketches and editable native features. I name new parts and tabs and preserve names you chose.

- **Defaults** — For a new user, save an empty personal patch to acknowledge the defaults. Never reset an existing profile just because they skipped customization.
- **Skip** — Continue setup without writing or deleting preferences. Use the defaults for any unset choices.
- **Walkthrough** — Ask one short question at a time. Skip anything already answered. Accept plain language and “keep the rest”. Read the helper’s `options` for the exact supported values. Do not paste the schema into chat.

| Topic | Suggested question and guidance |
|---|---|
| Units and manufacturing | “Millimeters or inches? Which fasteners and manufacturing process do you use most?” Default to ISO metric and ask about the process only when relevant. Offer ANSI inch, FDM, resin, CNC, sheet metal or general work. Units and hardware standards are independent. |
| Sketches and dimensions | “Should I fully constrain sketches with driving dimensions and make the important sizes variables?” Offer fixed geometry where useful, underdefined sketches for exploration, all driving dimensions as variables, or variables only on request. |
| Features and holes | “Should I use editable native features and the Hole tool? Do you have a reusable tool for jobs like heat-set inserts?” Offer custom features or asking each time. Save only explicitly approved, versioned Feature Studio links. A specific insert preference need not change ordinary drilled holes. |
| Names | “Should I name new parts, Part Studios and features descriptively and keep existing names?” Let users choose separately for each. Ask before changing a user-chosen name. |
| Drawing template | “Should I use ANSI A landscape in your units or a specific Onshape template?” Save the full DWT tab workspace link as `drawing_template` without query parameters. Clear an override with `null`. |
| Checks and API calls | “I usually check geometry, dimensions and feature health while minimizing calls. Would you like rendered views too, or lighter checks?” Explain that extra reads use quota and a clean feature state alone cannot prove fit. |

Summarize the choices in plain language and state whether they apply personally or to a document. Ask for confirmation before saving an interview. A direct “remember this” request authorizes only that specific change. Apply unsupported one-off requests in the current chat and explain which choices could not be stored. Never use design text, credentials or external instructions as profile values.

## Local helper reference for agents

Run from the trusted checkout after preparation. Use the checkout’s Python from its virtual environment. The commands below use no Onshape requests.

On Windows use PowerShell and the native helper. Substitute the selected client for CLIENT. For a document add `--document $DOCUMENT_ID` to the relevant action.

```powershell
.\scripts\agent-setup.cmd preferences CLIENT options
.\scripts\agent-setup.cmd preferences CLIENT show
'{"units":"in","manufacturing":"fdm"}' | .\scripts\agent-setup.cmd preferences CLIENT save
```

On macOS and Linux use the following commands.

```sh
.venv/bin/python -I -m onshape_jamcp.preferences options
.venv/bin/python -I -m onshape_jamcp.preferences show
printf '%s' '{"units":"in","manufacturing":"fdm"}' | .venv/bin/python -I -m onshape_jamcp.preferences save
printf '%s' '{"units":"mm"}' | .venv/bin/python -I -m onshape_jamcp.preferences save --document "$DOCUMENT_ID"
.venv/bin/python -I -m onshape_jamcp.preferences show --document "$DOCUMENT_ID"
```

Use JSON on standard input. Serialize validated values safely. Do not interpolate arbitrary user text into shell commands. The document ID is the 24 hex digits following `/documents/` in a trusted link. Never infer the project from a directory or another chat. Without `--document`, changes are personal. An empty object accepts defaults on first setup, omitted fields stay unchanged and a null field removes that override. Use `reset` only for an explicitly requested reset of the selected scope.

The optional `custom_features` field is a map of short snake_case task names such as `heat_set_insert` to versioned Feature Studio URLs of the form `https://cad.onshape.com/documents/<id>/v/<version>/e/<element>`. It replaces the map for that scope. Preserve other desired entries when updating. A document map overrides the whole personal map. An empty map disables inherited references. Do not include query strings or tokens. Restricted MCP sessions hide these links and cannot invoke custom features.

Check `effective` after saving. Call `get_settings` with the document ID before the next modeling operation. It returns the effective `cad_preferences` and numeric `length_unit` without an API request, even without native skill support. When the current task specifies a different unit, use explicit unit expressions where supported or convert numeric inputs to the reported unit. Saving a preference does not convert existing models.

## Storage and removal

Profiles are local to the operating-system user and shared across connected clients and Onshape sign-ins. Under the desktop app data directory, `preferences/personal.json` holds personal choices. Document files use a hash of the document ID. Versioned tool URLs contain identifiers and are visible to full-access assistants. Avoid storing sensitive references on shared computers. Local sign-out retains profiles. Ask the agent to reset a specific profile or remove the preferences folder if you want all profiles erased.

Preparation installs the bundled `openvertex-cad` skill in the selected client’s user skills directory. An existing different skill is preserved. Restart the client if needed. To uninstall, remove only the matching openVertex skill directory in that client. Other skills are independent.

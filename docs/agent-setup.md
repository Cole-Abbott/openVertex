# Help me set up openVertex for Onshape

This guide is for the agent doing the installation. **Run the commands yourself.** Guide the user one screen at a time, preserve progress across turns and report any blocker in plain language. Never ask them to open Terminal. No Onshape API calls are needed.

## Select the client first

Use the client requested by the user or the one running the chat. If unclear, ask which to connect. Use `codex`, `claude` (Claude Code), `cursor` or `antigravity` (Google Antigravity) in place of CLIENT in every command below. Use the same argument on later turns. Never install Codex for a different client. [Client-specific notes](clients.md) cover manual stdio configuration. All clients share one local grant. Explain this before adding another client.

## 1. Establish the install location

Use a local macOS, Linux or Windows session with shell, desktop and browser access. For a remote-only agent, explain that setup must be completed by a local agent, and give the user the repository link to open on their computer. Respect machine permissions and installer approvals.

The canonical repository is https://github.com/Cole-Abbott/openVertex. Review the source and setup scripts before executing. Reuse an existing trusted checkout at a permanent path. Check for an existing onshape-pilot registration first in the selected client. For Codex on Windows, use `(codex.cmd mcp get onshape-pilot --json | ConvertFrom-Json).transport.command` with the installed CLI name (use `codex.exe` for native installs). On macOS or Linux, filter the Codex output before displaying it, for example with `codex mcp get onshape-pilot --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["transport"]["command"])'`. For Claude Code, Cursor and Antigravity rely on the helper’s registration status. Never display the full settings or environment. If it belongs to another trusted installation, use that installation. Never overwrite a conflicting registration, change access, or reset an existing budget automatically.

For an existing update request, use the [update guide](updates.md). For a new installation, choose the unused destination below. Ensure uv is available first (see section 2). Run the [verified bootstrap](updates.md#verified-bootstrap) with **install**, the absolute destination as ROOT and the selected CLIENT. Confirm the installed version before continuing from the new directory. Use a local drive outside synced folders.

### Native Windows desktop

Use PowerShell in the same Windows user session as the selected client. Keep the checkout on a local drive outside synced folders. These commands are for the agent.

```powershell
$dest = Join-Path $env:LOCALAPPDATA 'openVertex-source'
if (Test-Path -LiteralPath $dest) { throw 'Inspect the existing checkout first.' }
# Perform the verified install above with ROOT set to $dest before continuing.
Set-Location -LiteralPath $dest
.\scripts\agent-setup.cmd check CLIENT
```

Throughout this guide replace `sh scripts/agent-setup` with `.\scripts\agent-setup.cmd`, retaining each action and client argument. Use native Windows uv and client executables. If uv is missing, use the official Windows installer with the user's software-install permissions. Keep Credential Manager available in this desktop session. For foreground setup, set `$env:OPENVERTEX_CLIENT = 'CLIENT'` with the selected client and run `.\.venv\Scripts\python.exe -I -m onshape_jamcp.setup_ui`. Do not change PowerShell execution policy.

### macOS and Linux

```sh
case "$(uname -s)" in
  Darwin) dest="$HOME/Library/Application Support/openVertex/source" ;;
  Linux) dest="$HOME/.local/opt/openVertex/source" ;;
  *) exit 2 ;;
esac
mkdir -p "$(dirname "$dest")"
# Perform the verified install above with ROOT set to "$dest" before continuing.
cd "$dest"
sh scripts/agent-setup check CLIENT
```

Use the repo root as the working directory for every following step. Reuse a registered installation even if the current chat opened a different clone. If the registered copy predates the helper, explain the conflict before upgrading or changing its registration.

## 2. Prepare the local environment

On Linux, use the same desktop account and session for setup and the MCP client. Check for X11 or XWayland, Tk runtime libraries, a default browser, and an unlocked Secret Service provider such as GNOME Keyring on the session D-Bus. If missing, help the user enable these through their system settings or software manager. Never substitute a plaintext keyring. A headless SSH session alone cannot open setup. Keep any custom `XDG_DATA_HOME` consistent across clients. If the setup window fails to open, check `.venv/bin/python -I -c "import tkinter"` in the prepared environment. A missing `libtk8.6.so` requires the Tk runtime from the distribution’s package manager.

Run `sh scripts/agent-setup check CLIENT`. First check common install locations if PATH is incomplete. Install only missing dependencies with the user's software-install permissions. For Cursor or Antigravity use uv and the installed local client. Antigravity desktop and IDE users do not need the agy CLI. See [Antigravity setup](clients.md#google-antigravity) for verification. For Claude Code, locate the installed claude CLI or use [the official installer](https://code.claude.com/docs/en/setup). For Codex with Homebrew, use `brew install uv` and `brew install --cask codex` as needed. Without Homebrew, follow [Astral's official uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/) and, for Codex only, [OpenAI's Codex CLI installation instructions](https://developers.openai.com/codex/cli/). For Codex if npm is available, `npm install --prefix "$HOME/.local" --global @openai/codex` supports a user-local install. Avoid sudo and unreviewed install scripts. If the OS asks for approval, have the user handle only the system prompt.

Run `sh scripts/agent-setup prepare CLIENT` to install the locked runtime in the checkout and check local state. Use `sh scripts/agent-setup status CLIENT` on later turns. These commands do not make Onshape requests. Do not open the credentials file or query the credential store directly. Use only the helper's redacted fields.

- **verify** — Skip sign-in and grants. Proceed to step 4.
- **resolve_registration** — Fix missing dependencies, resolve disabled connections in the selected client with the user, or locate the existing checkout. Never remove a registration to work around a conflict.
- **sign_in**, **choose_access**, **register** — Run `sh scripts/agent-setup open CLIENT` once. Confirm the user sees the window. If the host closes detached processes, launch `OPENVERTEX_CLIENT=CLIENT .venv/bin/python -I -m onshape_jamcp.setup_ui` in a persistent foreground tool session with GUI permission. The agent runs this too.

## 3. Guide the user through the private steps

Stay out of the credentials UI. Do not read or capture screenshots of secrets, callback URLs, clipboard contents, tokens or browser authorization codes. Do not ask for any of these in chat.

### New app or existing app

When `next` is `sign_in`, **include the actual field values in your first chat message after opening the window**. Give the user the instructions below in their own language. Send the table together so they can finish the form without asking what to type. Read the public values from `application_fields` in the output of `open`. Replace both Name and Primary format with the exact generated values. If running in the foreground, direct the user to the Copy buttons for both fields. Never substitute an example ID or suggest changing an existing app's Primary format.

> Click **Connect Onshape**. For an existing private app with both keys, check the Type and Redirect URLs, then choose **I already have keys**. For a new app, click **Open Developer settings** → **OAuth applications** → **Create new OAuth application**. Fill in the form as follows.
>
> | Onshape field | What to enter |
> |---|---|
> | Name | `<use the full generated Name from application_fields, including its suffix>` |
> | Primary format | `<use the generated value from application_fields>` · Unique and permanent |
> | Summary | Connect my local AI assistant to inspect and model in Onshape. |
> | Redirect URLs | `http://localhost:18339/callback` · Add this exact entry |
> | Type | Connected Desktop App |
> | OAuth URL | Leave blank for local setup |
> | Supports collaboration | Leave unchecked |
> | Permissions | Check document Read and Write for modeling. For inspection only, select document Read alone. Leave profile, deletion of documents and workspaces, purchases and sharing unchecked unless specifically needed. |
>
> Before clicking **Create application**, click **Next · Enter keys** in openVertex. Paste the one-time **OAuth secret key** into the masked field before closing Onshape’s dialog. Then open **Keys and secret** in the same app and copy the OAuth client identifier into **OAuth client ID**. Keep both values out of chat.

If an older helper suggests the bare name `openVertex`, append a hyphen and the last eight characters of the generated Primary format to the Name before presenting it. If Onshape reports a duplicate name, suggest a fresh random eight-character suffix and retry with only Name changed. Keep Primary format and Redirect URLs unchanged. Existing working apps need no changes.

If the user needs help with a field, ask for the label only. [Onshape's Developer settings reference](https://cad.onshape.com/help/Content/Plans/my_account_developer.htm) explains these options. Do not ask for a screenshot of the keys.

### Credentials and browser approval

Ask the user to click **Sign in with Onshape**, approve in the browser, and return to the openVertex window. The browser confirms code receipt only. Wait for **Sign-in saved**. If sign-in fails with 401, check that both values came from the same app, including trailing equals signs. Never regenerate a secret automatically. If the callback fails, check the exact Redirect URLs entry and the desktop type.

### Choose access and register

- **choose_access** — Recommend **Allow full access** for new modeling setups. No URL or limit fields are needed. Explain that this enables all tools within the account and OAuth app’s permissions across documents, including raw API requests, transfers and authorized deletion. Access lasts until revoked with no automatic checkpoint, timer or local cap. Onshape quota applies. Let the user confirm.
- **Restrict access** — Only when requested, guide them to copy a workspace Part Studio tab URL from their browser into **Part Studio URL**. Leave **Allow edits** off for inspection. Enabling it creates a workspace version before the first write per process. Suggest **25** for Maximum requests and **2** for Duration in hours unless the user specifies another budget. Retries count. Choose **Review access** and confirm. Preserve existing restrictions and ask before renewing expired or exhausted grants.
- **register** — Tell them to click **Register onshape-pilot** and confirm once. This is openVertex’s connection name in the selected client. Skip this when already registered. Other servers remain independent. Ask them to return to chat for local verification.

When the user replies, run status and resume at the first unfinished step. If a saved sign-in is invalid, guide the user to **Change sign-in**. A successful account change revokes the previous grant.

## 4. Personalize CAD behavior

The prepare action installs the bundled openvertex-cad skill in the selected client. If `skill` is `conflict` or `unavailable`, explain that it was not installed and leave other skills untouched. The MCP preferences still work. If the client needs a reload, use the [bundled guide](../src/onshape_jamcp/skills/openvertex-cad/SKILL.md) in this chat.

Follow the [preference interview](preferences.md) before finishing setup, including when registration was already complete. When `preferences_configured` is false, offer defaults, a guided walkthrough or skip. Never assume a choice from silence. If the user skips, finish technical verification without saving a profile.

## 5. Verify without spending quota

Run `sh scripts/agent-setup verify CLIENT`. It opens a fresh desktop stdio session, checks the tool inventory and calls only the local usage_report and get_settings. A verified result shows local_mcp, mode and remaining requests. Report these. A null remaining count means no local cap. Never claim unlimited Onshape API usage. If verification fails, check status again. If status still says verify, reopen the window to check for missing credential store access or a missing sign-in. A local check cannot prove the token still works against Onshape. Never report a live check unless one actually ran.

If the chat already exposes onshape-pilot, also check its usage_report. For a stale or missing connection, guide the user to reconnect in their client’s MCP settings or reopen the app. Do not terminate their session yourself. If the user wants a live check, explain its quota cost and use the approved studio only. Never bypass an existing restriction by switching servers.

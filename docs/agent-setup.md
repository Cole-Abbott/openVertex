# Help me set up openVertex for Onshape

This guide is for the agent doing the installation. **Run the commands yourself.** Give the user one short UI instruction at a time, preserve progress across turns and report any blocker in plain language. Never ask them to open Terminal. No Onshape API calls are needed.

## 1. Establish the install location

Use a local macOS session with shell, desktop and browser access. For a remote-only agent, explain that setup must be completed by a local agent, and give the user the repository link to open on their Mac. Respect machine permissions and installer approvals.

The canonical repository is https://github.com/Cole-Abbott/openVertex. Review the source and setup scripts before executing. Reuse an existing trusted checkout at a permanent path. Check for an existing onshape-pilot registration first if Codex is installed. Filter the output before displaying it, for example with `codex mcp get onshape-pilot --json | plutil -extract transport.command raw -o - -`. Never display the full settings or environment. If it belongs to another trusted installation, use that installation. Never overwrite a conflicting registration, change access, or reset an existing budget automatically.

For a new installation, use a persistent user-owned location. Do not replace an existing folder. If Git is missing, download the official GitHub source ZIP, verify its origin and extract it using macOS tools instead of requiring command line developer tools.

```sh
dest="$HOME/Library/Application Support/openVertex/source"
mkdir -p "$(dirname "$dest")"
git clone https://github.com/Cole-Abbott/openVertex.git "$dest"
cd "$dest"
zsh scripts/agent-setup check
```

Use the repo root as the working directory for every following step. Reuse a registered installation even if the current chat opened a different clone. If the registered copy predates the helper, explain the conflict before upgrading or changing its registration.

## 2. Prepare the local environment

Run `zsh scripts/agent-setup check`. First check common install locations if PATH is incomplete. Install only missing dependencies with the user's software-install permissions. With Homebrew, use `brew install uv` and `brew install --cask codex` as needed. Without Homebrew, follow [Astral's official uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/) and [OpenAI's Codex CLI installation instructions](https://developers.openai.com/codex/cli/). If npm is available, `npm install --prefix "$HOME/.local" --global @openai/codex` supports a user-local install. Avoid sudo and unreviewed install scripts. If the OS asks for approval, have the user handle only the system prompt.

Run `zsh scripts/agent-setup prepare` to install the locked runtime in the checkout and check local state. Use `zsh scripts/agent-setup status` on later turns. These commands do not make Onshape requests. Do not open the credentials file or query Keychain directly. Use only the helper's redacted fields.

- **verify** — Skip sign-in and grants. Proceed to step 4.
- **resolve_registration** — Fix missing dependencies, resolve disabled connections through Codex settings with the user, or locate the existing checkout. Never remove a registration to work around a conflict.
- **sign_in**, **choose_access**, **register** — Run `zsh scripts/agent-setup open` once. Confirm the user sees the window. If the host closes detached processes, launch `.venv/bin/python -I -m onshape_jamcp.setup_ui` in a persistent foreground tool session with GUI permission. The agent runs this too.

## 3. Guide the user through the private steps

Stay out of the credentials UI. Do not read or capture screenshots of secrets, callback URLs, clipboard contents, tokens or browser authorization codes. Do not ask for any of these in chat.

1. **Sign in** — Ask the user to click **Connect Onshape**. If needed, use **Open Developer settings** → **OAuth applications** → **Create new OAuth application**. Suggest the name openVertex and a unique permanent primary format such as com.yourname.cadmcp. Pick Connected Desktop App, use **Copy redirect URL** to enter http://localhost:18339/callback, and leave OAuth URL blank. Use Read and Write for modeling. Explain that deletion requires the appropriate OAuth permission and include Delete only if desired. The user enters the client ID and one-time secret directly into openVertex, signs in and approves in the browser. Wait for **Sign-in saved** in the Mac window. If authorization fails, check that both values came from the same OAuth app. Never regenerate a secret automatically.
2. **Agent access** — For new setups, guide the user to **Allow full access** and let them confirm. This enables all tools across all documents allowed by their account and app, including raw API access, file transfers and deletion where authorized. Access persists until revoked, with no local cap, timer or automatic version. Onshape quota still applies. No Part Studio URL is needed. For users requesting limits, select **Restrict access** instead. They choose one workspace Part Studio, read-only or edit, a request cap and duration. Restricted edits create a workspace version before the first write per process. Preserve existing restrictions. If an existing restricted grant runs out or expires, ask whether to renew it before changing access.
3. **Register onshape-pilot** — Ask the user to confirm registration in the window if prompted. Skip this when already registered. Existing unrestricted servers are independent. Recommend disabling them for scoped use.

When the user replies, run status and resume at the first unfinished step. If a saved sign-in is invalid, guide the user to **Change sign-in**. A successful account change revokes the previous grant.

## 4. Verify without spending quota

Run `zsh scripts/agent-setup verify`. It opens a fresh desktop stdio session, checks the tool inventory and calls only the local usage_report. A verified result shows local_mcp, mode and remaining requests. Report these. A null remaining count means no local cap. Never claim unlimited Onshape API usage. If verification fails, check status again. If status still says verify, reopen the window to check for missing Keychain access or a missing sign-in. A local check cannot prove the token still works against Onshape. Never report a live check unless one actually ran.

If the chat already exposes onshape-pilot, also check its usage_report. For a stale or missing connection, guide the user to reconnect in Codex settings or reopen Codex. Do not terminate their session yourself. If the user wants a live check, explain its quota cost and use the approved studio only. Never bypass an existing restriction by switching servers.

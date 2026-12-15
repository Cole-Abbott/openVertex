# Update openVertex

Ask your local agent **“Update openVertex.”** On beta 1–3, if it cannot find the updater, [copy the update prompt](https://openvertex.coleabbott.xyz/#update) or send this once.

> Update openVertex using https://github.com/Cole-Abbott/openVertex/blob/main/docs/updates.md and keep my existing settings and access.

During normal use, the desktop server checks GitHub when the agent reads settings or usage, at most once per 24 hours by default. It returns a notice for the agent to mention. There is no background service. A client may omit the notice. Only a user request or approval authorizes installation. The agent handles every command.

## Agent workflow for all desktop clients

1. Use the user's local session and their existing client (`codex`, `claude`, `cursor` or `antigravity`). A direct update request is approval. If only asked to check, use `check` without approval. Never run an update during CAD work.
2. Identify the registered `onshape-pilot` Python executable using the [setup guide](agent-setup.md) and [client notes](clients.md). Extract only its command path, without resolving the Python symlink. ROOT is the absolute directory containing `.venv/bin/python` or `.venv\Scripts\python.exe`. Common locations are `~/Library/Application Support/openVertex/source`, `~/.local/opt/openVertex/source` and `%LOCALAPPDATA%\openVertex-source`. Confirm the actual registration matches. Never print environment variables, settings files or secrets. If ambiguous, resolve the conflict before continuing.
3. Use only a dedicated, unmodified official openVertex install. Inspect for local work, custom source files and embedded data before switching, especially for ZIP installs. Stop on a development checkout, local commits, linked folders or unrelated files. Keep credentials, grant, budget, preferences and registrations intact. Never use git reset or reinstall over an existing directory. A clean legacy clone will be retained with its Git history in the backup.
4. Finish pending tasks and disconnect running openVertex servers across clients before switching, especially on Windows. Work from a new empty temporary directory outside ROOT, without activating its environment. Locate uv on PATH (also check the user's .local/bin), or follow [setup prerequisites](agent-setup.md#2-prepare-the-local-environment). Use the following bootstrap even when the old install has no update scripts.

## Verified bootstrap

Run this single line in that empty directory using a POSIX shell or PowerShell. It downloads the pinned public installer and verifies its SHA-256 before saving it. Stop on any error or nonzero exit. Never bypass verification.

```sh
uv run --no-project --managed-python --python 3.12 python -I -c "import hashlib,urllib.request as u; b=u.urlopen('https://raw.githubusercontent.com/Cole-Abbott/openVertex/v0.2.0-beta.4/src/onshape_jamcp/updates.py',timeout=30).read(); hashlib.sha256(b).hexdigest()=='f307a5614d6a4a9f7e4e73fbe93fec83a89c7fdf4f75d7068df672624fa18e8e' or exit(1); open('openvertex-update.py','xb').write(b)"
```

Replace ROOT and CLIENT throughout. For approved upgrades run the following command. For a **first installation only**, substitute `install` for `update`, choose a nonexistent permanent ROOT and return to the setup guide after success.

```sh
uv run --no-project --managed-python --python 3.12 python -I openvertex-update.py update --root "ROOT" --client CLIENT --approved
```

The installer selects the highest supported published version on the channel from the most recent 100 GitHub releases. Beta includes stable releases. Stable excludes prereleases. It never downgrades. It checks the SHA-256 of openVertex.zip against GitHub's release metadata, validates the package version, builds from uv.lock, tests an isolated local MCP server and switches folders. This trusts the publisher and GitHub. It does not independently authenticate a publisher signature.

## Verify and report

Report installed version and any skill conflicts. Only recognized bundled skills are replaced. Leave custom skills intact. A current installation or no eligible release requires no action. An isolated MCP verification checks tools without a user grant. An active grant with a token file also gets a local server check at the registered path. Never renew or widen a grant. After an upgrade reconnect or restart the client, use usage_report or get_settings and confirm updates.installed before claiming the new session is running. No CAD request is necessary.

For a manual check, use the same invocation with `check --root "ROOT"`. To change preferences on request, use `configure --root "ROOT" --channel stable` or `--channel beta`, and/or `--notifications off` or `--notifications on`. Disabling notices stops automatic GitHub checks. Explicit checks still work.

## Recovery

A failed staged check leaves the installation in place. A failed check after switching triggers restoration of the original directory. If interrupted or files are locked, stop servers and inspect the sibling `.NAME-openvertex-updates` directory (NAME is the final component of ROOT). Preserve all backups. For an explicitly requested rollback identify the matching previous directory via previous.json, confirm its version and that it belongs to this install, move the current installation aside and restore the backup to its original absolute path. If interrupted before previous.json was written, confirm the correct previous folder independently. Never guess or discard a folder. Reconnect and verify locally. Skills and update preferences live outside the backup. Review them separately.

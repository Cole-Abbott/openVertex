# openVertex agent setup

When someone asks to set up openVertex for Onshape, follow [the agent setup guide](https://github.com/Cole-Abbott/openVertex/blob/main/docs/agent-setup.md) or read `docs/agent-setup.md` locally. Perform the installation and checks yourself. The user should only need to interact with macOS, Onshape and the openVertex setup window. Never ask the user to run shell commands or paste secrets into chat.

For new setups guide the user to confirm full access unless they ask for restrictions. Keep existing Codex registrations, grants and budgets intact unless the user explicitly requests a change. Setup ends with a local MCP check. Do not call a CAD endpoint or edit a document to prove setup worked.

For code changes, run the relevant tests and verify both full and restricted grants. Never promote an expired or revoked grant to full access.

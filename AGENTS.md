# openVertex agent setup

For **“Update openVertex”**, follow [the current update guide](https://github.com/Cole-Abbott/openVertex/blob/main/docs/updates.md) yourself, including migration for older betas. Preserve sign-in, access and preferences. Never ask the user to run commands.

When someone asks to set up openVertex for Onshape, follow [the agent setup guide](https://github.com/Cole-Abbott/openVertex/blob/main/docs/agent-setup.md) or read `docs/agent-setup.md` locally. Perform the installation and checks yourself. The user should only need to interact with their desktop, Onshape and the openVertex setup window. Never ask the user to run shell commands or paste secrets into chat.

When setup asks for sign-in, send the field table from section 3 of the guide with the actual generated Name and Primary format from `application_fields`. Explain the permission checkboxes and where to paste the one-time secret before the user creates the app.

Pass the chosen client (codex, claude, cursor or antigravity) to every helper action. Use the selected client’s own registration and keep other connections intact. For new setups guide the user to confirm full access unless they ask for restrictions. Keep existing client registrations, grants and budgets intact unless the user explicitly requests a change. Setup ends with a local MCP check. Do not call a CAD endpoint or edit a document to prove setup worked.

Before finishing setup, follow [the CAD preference interview](docs/preferences.md). Offer recommended defaults, a guided walkthrough or skip when `preferences_configured` is false. Save only accepted choices and verify the effective profile. Never require a user to run the helper. For later requests to remember CAD preferences, use that same guide.

For code changes, run the relevant tests and verify both full and restricted grants. Never promote an expired or revoked grant to full access.

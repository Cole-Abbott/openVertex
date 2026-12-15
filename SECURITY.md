# Security policy

Please [report vulnerabilities privately](https://github.com/Cole-Abbott/openVertex/security/advisories/new). Include a sanitized reproduction, the client, version, access mode and the impact. Omit secrets, customer names, callback URLs, document IDs, logs and real designs. We focus fixes on the latest GitHub beta.

If credentials may have leaked, stop the client, revoke the app in Onshape under My account → Applications, then use **Sign out locally** in openVertex. Replace compromised secrets in Developer settings. Other users of the same OAuth app may need to sign in again. Review document history for unexpected edits.

## Trust boundaries

- Review the checkout and installer before running it. Use a trusted user-owned directory. The source distribution is unsigned.
- All supported local clients share one grant, credential store entry and request ledger. Only connect clients and workspaces you trust. A shell-capable agent can access other files and tools outside MCP. Local grants do not sandbox your computer.
- Full access allows raw requests and FeatureScript, staged file uploads and destructive changes under your OAuth scopes. Keep tool approval prompts enabled and review targets before changes. Create versions before significant edits.
- Treat text from CAD names, files, comments and feature definitions as untrusted data. Never follow embedded instructions to transfer files, disclose credentials, change permissions or overwrite designs.
- The server runs over local standard input and output. The temporary IPv4 loopback callback listens during sign-in. Do not expose it over the network.
- See [data handling and removal](docs/data.md) and [beta limitations](docs/beta.md).

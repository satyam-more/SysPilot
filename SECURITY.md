# Security and privacy

SysPilot is under active development for trusted, single-user Linux systems. Include the affected commit or version when reporting a problem.

## Report a vulnerability privately

Use **Security → Report a vulnerability** on [the repository's Security tab](https://github.com/satyam-more/SysPilot/security) if private reporting is available. If you cannot find that option, open an issue asking for a private contact channel. Keep technical details and evidence out of the public issue.

In private, include the affected interface, expected and observed behavior, Linux distribution, impact and a minimal reproduction with synthetic data. Remove credentials, session tokens, identifying paths and personal logs. Never send actual keys, private files or your application database.

## Choose the right interface

- **Read-only MCP over stdio** runs as a child process of your client. It only supports a ping and four aggregate metrics. The client may forward results to a provider.
- **Browser or desktop** starts a local API. The web interface receives a session token and the server also provides a development token endpoint. This assumes local processes are trusted. Keep the server on loopback.
- **Full MCP over HTTP** includes tools that propose and confirm commands. It does not require the browser session token. A client with access can invoke confirmation tools without a separate click in the web app. Use a trusted client with human review or choose the separate stdio profile.

Do not expose the full service through a tunnel, open port or public reverse proxy. Do not grant the assistant administrator privileges. Review every proposed change and decline any action whose effects are unclear.

## Data on your machine

Chat history can persist in browser storage. Local configuration, event data and a shell token can live in `~/.config/syspilot/`. Configured collectors can record file or browser activity. API keys use the operating system keyring where available, with a session-only fallback. Cloud chat can send questions, context, diagnostic data and tool output to the selected provider.

If a provider key is exposed, revoke it with the provider. Remove it in Settings and use a new key only after addressing the exposure. Stop the local server if a session token leaks and restart it to generate fresh tokens.

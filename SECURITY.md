# Security and privacy

SysPilot is under active development for trusted, single-user Linux systems. Include the affected commit or version when reporting a problem.

## Report a vulnerability privately

Use **Security → Report a vulnerability** on [the repository's Security tab](https://github.com/satyam-more/SysPilot/security) if private reporting is available. If you cannot find that option, open an issue asking for a private contact channel. Keep technical details and evidence out of the public issue.

In private, include the affected interface, expected and observed behavior, Linux distribution, impact and a minimal reproduction with synthetic data. Remove credentials, session tokens, identifying paths and personal logs. Never send actual keys, private files or your application database.

## Choose the right interface

- **Read-only MCP over stdio** runs as a child process of your client. It only supports a ping and four aggregate metrics. The client may forward results to a provider.
- **Browser or desktop** starts a local API. The web interface receives a session token and only explicit SYSPILOT_DEV=1 enables the development token endpoint. This assumes local processes are trusted. Keep the server on loopback.
- **HTTP MCP and system actions are disabled** in the current development tree. No shell or write proposal can be staged or applied. Every legacy ID is invalid, including after cancellation or restart. This boundary does not disable settings, memory or collectors, and some diagnostic functions still invoke fixed utilities.

Do not expose the full service through a tunnel, open port or public reverse proxy. Do not grant the assistant administrator privileges.

The HTTP guard requires a numeric loopback TCP peer and an approved Host. Keep Uvicorn proxy header rewriting disabled (`--no-proxy-headers`). Forwarded and X-Forwarded-For headers are rejected. The browser and desktop use direct connections. The development Vite proxy runs only on loopback and preserves Host. A local tunnel or proxy that hides the original peer can look like a local client. Never forward the application or Vite port, even with these checks.

## Data on your machine

Chat history can persist in browser storage. Local configuration, event data and a shell token can live in `~/.config/syspilot/`. Configured collectors can record file or browser activity. API keys use the operating system keyring where available, with a session-only fallback. Cloud chat can send questions, context, diagnostic data and tool output to the selected provider.

If a provider key is exposed, revoke it with the provider. Remove it in Settings and use a new key only after addressing the exposure. Stop the local server if a session token leaks and restart it to generate fresh tokens.

## Pausing activity recording in the development app

Use a single backend process and one worker. The authenticated privacy API provides `POST /api/privacy/pause`, `GET /api/privacy/status` and `POST /api/privacy/resume`. Mutations require the matching browser Origin and session token. Status also requires the token.

Pause stops admitting new recording work, waits for the current transaction or poll, creates the local `privacy_active` marker and stops registered watchers. Wait for a successful pause response before relying on it. Operations that began earlier can finish before that response. A normal restart restores a persisted pause. An unreadable marker blocks recording. A 503 means the transition could not be verified. Recording stays blocked in the current process. Check storage and collector shutdown and retry pause before restarting. If writing the marker failed, a new process may see no marker and start recording. Removing the marker externally, a storage failure or a power loss can defeat persistence.

While paused, browser discovery returns no profiles and adding a watched directory or changing enabled browsers requires resuming. Resume starts configured collectors only. A manual collector stop lasts for the current process until an explicit start or configuration reload. Browser queries use a fresh cutoff on collector start, restart and resume. Visits at or before that cutoff are skipped, including missed visits while the application was closed. This depends on accurate browser and system timestamps. A later revisit can update a page's title and timestamp. Inaccessible histories can leave gaps.

The barrier coordinates threads inside one backend. It cannot synchronize other processes or check when an external shell event was originally generated if it arrives after resume. It does not delete earlier records, stop the browser from keeping its own history, disable system chat, or retract data already sent to a model. A request already in flight can still complete and incur provider charges.

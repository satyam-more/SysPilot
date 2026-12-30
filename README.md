# SysPilot Linux snapshot · v0.1.0-alpha.1

**This preview supports only read-only MCP over stdio.** Get CPU, memory and root disk usage percentages and uptime in hours without an AI key or a listening port. Use a trusted client on your own Linux machine. A client can forward results to a provider.

## Install and verify

Extract the release archive into a new directory. From its root on Linux with Python 3.12 and venv, run as a regular user:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-snapshot.txt
.venv/bin/python scripts/check_mcp.py --snapshot
```

Expect a successful ping and exactly two tools. Set your MCP client's working directory to the extracted folder and its command to the absolute path of `.venv/bin/python` there. Pass `-m` and `backend.mcp_server.snapshot` as separate arguments. Call `get_system_health` for readings. The other tool is `ping`.

To uninstall, disconnect the client, remove its configuration entry and discard the dedicated extraction directory and virtual environment.

**Full HTTP MCP is unsupported in this preview.** The full repository includes a web server whose clients can confirm actions without a separate browser click. Leave it off. Desktop, chat, collectors and system actions are also outside this preview. See [Security](SECURITY.md).

## Team and license

Satyam More · Omkar Bodhgire · Srushti Mali

Released under the [MIT License](LICENSE).

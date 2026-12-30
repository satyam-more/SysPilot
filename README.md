# SysPilot Linux snapshot · v0.1.0-alpha.3

**This preview supports a read-only terminal command and read-only MCP over stdio.** Get CPU, memory and root disk usage percentages and uptime in hours without an AI key or a listening port. Use a trusted client on your own Linux machine. A client can forward results to a provider.

## Install and verify

Extract the release archive into a new directory. From its root on Linux with Python 3.12 and venv, run as a regular user:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-snapshot.txt
.venv/bin/python -m backend.snapshot_cli
```

The command prints one snapshot and exits. For scripts, run `.venv/bin/python -m backend.snapshot_cli --json --warn-at 90`. Exit 1 means a usage reading reached the threshold. Warnings go to standard error. See the [CLI guide](docs/snapshot-cli/README.md) for all exit codes.

## Optional local diagnostics

Run one check at a time from the same directory. These commands are local only and do not register additional MCP tools.

```bash
.venv/bin/python -m backend.diagnostic_cli ram
.venv/bin/python -m backend.diagnostic_cli cpu
.venv/bin/python -m backend.diagnostic_cli gpu
.venv/bin/python -m backend.diagnostic_cli kernel
```

- **ram** lists up to five visible process IDs by positive resident memory (MiB). Shared memory can appear in multiple processes.
- **cpu** samples twice about half a second apart and lists up to five visible process IDs with positive CPU usage. A process using multiple cores may exceed 100%. Idle, disappearing or inaccessible processes may yield no usable sample.
- **gpu** uses `/usr/bin/lspci -k` to show recognized kernel drivers for up to four PCI display controllers. Unsupported drivers may appear as unknown. This does not check driver versions or other hardware.
- **kernel** counts nonempty lines among the last 15 lines of warning and error output from `/usr/bin/dmesg`. It prints no log text. A count of 15 may mean more lines exist. Zero does not establish system health.

The advanced command returns 0 on success, 2 for invalid arguments or unavailable readings, and 130 if interrupted during sampling. Missing utilities, restricted kernel logs, unrecognized graphics drivers, slow tools or utility output over 4 MiB can make a reading unavailable. Leave permissions unchanged. No administrator access is required or requested.

Compare a PID with your local system monitor at the same time. IDs can be reused. These rankings omit names, arguments and users. Review output before sharing. High usage does not establish malware, and this preview never terminates processes.

## Optional MCP setup

```bash
.venv/bin/python scripts/check_mcp.py --snapshot
```

Expect a successful ping and exactly two tools. Set your MCP client's working directory to the extracted folder and its command to the absolute path of `.venv/bin/python` there. Pass `-m` and `backend.mcp_server.snapshot` as separate arguments. Call `get_system_health` for readings. The other tool is `ping`.

To uninstall, disconnect the client, remove its configuration entry and discard the dedicated extraction directory and virtual environment.

The two aggregate tools are unchanged. A configured client may forward readings to a provider. Hosted AI chat in the separate development app requires a configured provider, model and API key. Provider charges may apply.

**Full HTTP MCP is unsupported in this preview.** The full repository includes a web server whose clients can confirm actions without a separate browser click. Leave it off. Desktop, chat, collectors and system actions are also outside this preview. See [Security](SECURITY.md).

## Candidate verification

This preview builds on alpha.2 (`72a32603f6f18ae041413c7a5825bb16028bc1ec`). Process ranking and graphics and kernel parsing come from `backend/mcp_server/diagnostics.py` at `93b404da19f087861d90d48cdbda7f74c79745cf`. The release adapter replaces shell pipelines with fixed utility calls, omits VRAM probing and filters output. QA used synthetic processes and utility results on Debian 13 with Python 3.12. Live hardware and provider behavior remain unverified.

## Team and license

Satyam More · Omkar Bodhgire · Srushti Mali

Released under the [MIT License](LICENSE).

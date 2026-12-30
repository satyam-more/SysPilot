# Read one Linux health snapshot in the terminal

Use this command to get the four aggregate readings available in the [read-only snapshot](../../backend/mcp_server/snapshot.py) without configuring an MCP client. The command samples your computer once and exits. It needs no AI key, web server, desktop window or administrator privileges.

From the repository root, set up Python 3.12 and the snapshot dependencies. Skip this step if you already have the snapshot environment.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-snapshot.txt
```

## Quick check

```bash
.venv/bin/python -m backend.snapshot_cli
```

The output shows CPU usage sampled over half a second, memory usage, space used on the root filesystem and uptime in hours. A short spike alone cannot tell you why a computer feels slow.

## Use the result in a script

```bash
.venv/bin/python -m backend.snapshot_cli --json --warn-at 90
```

With `--json`, standard output contains a single object. Example with synthetic data follows.

```json
{"cpu_percent":15.5,"memory_percent":90,"root_disk_percent":95,"uptime_hours":200.5}
```

The optional threshold is a whole percentage from 1 to 100. If any usage reading reaches it, the command identifies the affected resources on standard error. Uptime never triggers a warning.

| Exit code | Meaning |
| --- | --- |
| 0 | Complete reading with no threshold reached or no threshold requested |
| 1 | At least one usage reading met or exceeded the threshold |
| 2 | Invalid options or incomplete readings |
| 130 | Interrupted while sampling |

The command prints only aggregate readings. It does not start the full server, open a port, save a report or send results to a model. If you redirect output to a file or share it, review the contents first.

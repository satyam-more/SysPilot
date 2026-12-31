# SysPilot

**[Download the Linux CLI · v0.1.0-alpha.10](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.10).** If the release assets are not yet available, use the [alpha.9 CLI](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.9) and its [versioned installation instructions](https://github.com/satyam-more/SysPilot/blob/v0.1.0-alpha.9/docs/local-diagnostics.md).

Run any of **100 read-only diagnostics** locally, one at a time. No AI model, API key or server is required. For example, you can rank processes by RAM use or check how much time tasks spend waiting for CPU.

[Try the simulated web demo](https://syspilot-demo.pages.dev). It shows synthetic readings, recorded alpha.3 examples and scripted explanations. It has no access to your device and makes no live AI requests.

## Install alpha.10

Download `SysPilot-local-0.1.0-alpha.10.tar.gz` from the [alpha.10 release assets](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.10) into a new empty directory. Use Linux with Python 3.12 and venv. Run this block there as a regular user. A failed check stops the chain.

```bash
echo '7f643fa7b8229b1cb12828ed06492bec43b85d08c83736087675e3963f6f11e9  SysPilot-local-0.1.0-alpha.10.tar.gz' | sha256sum --check --strict - &&
tar -xzf SysPilot-local-0.1.0-alpha.10.tar.gz &&
cd SysPilot-local-0.1.0-alpha.10 &&
python3.12 -m venv .venv &&
.venv/bin/python -m pip install -r requirements-local.txt &&
.venv/bin/python -m backend.local_diagnostics list
```

The list contains 100 tool names. Pip may contact a package index to install psutil. The diagnostics run locally. To see the five highest RAM users in the visible sample, run this from the same extracted directory.

```bash
.venv/bin/python -m backend.local_diagnostics run list_running_processes --limit 5 --sort-by memory
```

The report ranks processes by resident memory in MiB and hides names by default. Append `--show-names` only if you want local labels. Keep that output private. High RAM use alone does not establish malware.

See the [CLI options and limits](docs/local-diagnostics.md). Some tools require particular kernel features, devices or local utilities. Unavailable readings do not establish system health. An earlier alpha.8 offline install on one x86-64 Linux environment verified CPU usage and uptime. CPU pressure was unavailable there. Hardware-specific checks and other distributions remain unverified.

### Three optional alpha.10 terminal commands

These run separately from the 100 diagnostics. Neither is an AI action. Use a trusted foreground Linux terminal as an ordinary user.

- **[Preview a process stop](docs/process-preview.md)** from the extracted directory with `python3.12 -ISB scripts/process_preview.py --preview-stop 731`. Replace 731 with your selected PID. This describes risks and never sends a signal. It requires pidfd support and can refuse targets.
- **[Save a load report](docs/save-report.md)** from an existing private directory you own (0700) with trusted ancestors that forbid group and other writes. Run `python3.12 -ISB /path/to/SysPilot-local-0.1.0-alpha.10/scripts/save_report.py --save-load-here` using the real absolute script path. Review the destination and exact load and CPU affinity summary. Type CANCEL or enter the displayed SAVE phrase within 30 seconds to create a persistent 0600 file in a new 0700 directory. The filesystem must support unnamed temporary files, procfs linking and directory sync. Check the destination if completion is uncertain.
- **[Manage a short load sample](docs/managed-sampler.md)** from the extracted directory with `python3.12 -ISB scripts/managed_sampler.py --sample-load`. Linux pidfd support is required. The sampler takes up to 20 readings about one second apart. Enter the displayed STOP phrase within 15 seconds to finish early. Denial, cancellation or timeout lets the sample finish normally. Only this run’s child accepts the request. You cannot supply a PID or another executable.

See [alpha.10 verification and limits](docs/alpha10-qa.md). The [browser GUI](docs/browser-local-checks.md) remains development-only. The download excludes the GUI, hosted chat, MCP and automated repairs.

**Need MCP?** The separate [alpha.7 snapshot release](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.7) provides the optional [two-tool stdio profile](#connect-an-mcp-client). Alpha.8 contains the local CLI only. Hosted chat belongs to the development app and requires a configured provider, model and API key. Provider charges may apply.

## 100-diagnostic milestone in development

The development system agent shares the CLI’s 100 diagnostics. Its registry also contains two disabled action placeholders and a fix guide, excluded from that count. The table tracks the 64 standalone checks added across thirteen batches.

| Batch | Scope | Reviewed commits |
|---|---|---|
| 1 | [Performance pressure and task counts](docs/performance.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/7/commits) |
| 2 | [Hardware and drivers](docs/hardware.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/9/commits) |
| 3 | [Network configuration and counters](docs/network.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/10/commits) |
| 4 | [Storage and RAID indicators](docs/storage.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/12/commits) |
| 5 | [Defensive security policy indicators](docs/policy.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/14/commits) |
| 6 | [System reliability indicators](docs/reliability.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/16/commits) |
| 7 | [Memory accounting and paging](docs/memory.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/19/commits) |
| 8 | [CPU scheduling](docs/scheduling.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/21/commits) |
| 9 | [Cgroup v2 limits](docs/cgroup.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/23/commits) |
| 10 | [Passive network queue counters](docs/queues.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/25/commits) |
| 11 | [Power policy indicators](docs/power.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/27/commits) |
| 12 | [Filesystem accounting](docs/fs_accounting.md) | [Five commits](https://github.com/satyam-more/SysPilot/pull/29/commits) |
| 13 | [Kernel recovery indicators](docs/recovery.md) | [Four commits](https://github.com/satyam-more/SysPilot/pull/31/commits) |

All thirteen new modules exceed 80% measured executable-line and conditional-bytecode branch-outcome coverage; 1,490 fixture-only regression tests and 1,361 targeted guarded tests passed. The measurements apply to these thirteen modules, not the entire application. See [white-box QA report](docs/diagnostic-qa.md) for exact percentages, test methodology and limitations. Live hardware/provider behavior remains unverified. The full system agent is not part of the minimal release. The read-only snapshot MCP remains two tools. Keep actual policy/process outputs private; configured clients may forward results to a provider.

## Development browser app

The minimal archive excludes the browser, desktop, chat, collectors and full HTTP MCP server. The browser snapshot also works without a key. Hosted AI chat requires a configured provider, model and API key. Provider charges may apply. Review [security and privacy](SECURITY.md) before starting the development server.

[Run locally](#run-locally) · [Connect an MCP client](#connect-an-mcp-client) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

![SysPilot showing a live Linux system snapshot, refresh button and suggested questions](docs/images/system-snapshot.png)

*Captured in the running browser app on an isolated Linux machine. Your readings will differ.*

## Run locally

Use a Linux computer with Git, Python 3.12 with venv, Node.js and npm. The browser build was tested with Python 3.12 and Node.js 24. It runs without Qt.

```bash
git clone https://github.com/satyam-more/SysPilot.git
cd SysPilot
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-web.txt
npm ci --prefix frontend
npm run build --prefix frontend
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

1. Open [127.0.0.1:8000](http://127.0.0.1:8000) on the same computer.
2. Choose **New chat → Check this computer**. SysPilot samples the machine running the backend.
3. Choose **Refresh** for another reading. If the check fails, the last successful reading stays visible while you retry.

Press **Ctrl+C** in the terminal to stop the server. If you see a JSON message instead of the interface, build the frontend and restart the server.

> **Use a trusted, single-user machine.** Keep the server on loopback. Local processes can read the browser session token from the built app. Do not expose it through a public tunnel or a shared network.

### Optional desktop window

After building the frontend, stop the browser server. In the same virtual environment on a Linux desktop with a graphical session, run the Qt shell.

```bash
python -m pip install -r requirements.txt
python desktop.py
```

For a desktop menu entry, add `~/.local/bin` to your desktop session's `PATH` and run these commands from the repository root. The launcher follows the symlink back to your checkout.

```bash
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
ln -s "$PWD/launch.sh" "$HOME/.local/bin/syspilot"
install -m 0644 SysPilot.desktop "$HOME/.local/share/applications/"
```

## Ask about a problem

For a question like **“What's slowing down my computer?”**, open **Settings**, select Groq or OpenAI, choose a model and enter your own key. Saving activates API mode. Select **Test Connection** to check whether the provider lists your model. Provider fees may apply.

![SysPilot Settings showing the provider and model selectors and an empty API key field](docs/images/provider-settings.png)

The assistant can use diagnostic tools to inspect processes, memory, storage, networking and available sensors. Some readings depend on the hardware and installed Linux utilities. The backend also supports explicitly selected offline mode with local Ollama and `qwen2.5:3b`. A failed request never switches providers.

- **System chat** sends your question, recent user messages, tool definitions and measurement availability to the selected model. Results are formatted locally. The separate memory assistant can send permitted activity excerpts. The snapshot button works independently of chat.
- **System chat is read-only.** Chat can use 100 diagnostics, including a [CPU mitigation summary](docs/system-harness.md#cpu-mitigation-summary) in development. Recursive file scanning, command execution and file writes are disabled.
- **Local storage** includes conversation history in browser storage and configuration, a SQLite database and a shell token under `~/.config/syspilot/`. Keys use the OS keyring when available and can fall back to process memory. See [Security](SECURITY.md) before sharing logs or connecting other software.

## Connect an MCP client

### Read-only snapshot over stdio

Use the [alpha.7 snapshot archive](https://github.com/satyam-more/SysPilot/releases/download/v0.1.0-alpha.7/SysPilot-snapshot-0.1.0-alpha.7.tar.gz) and its [setup instructions](https://github.com/satyam-more/SysPilot/blob/v0.1.0-alpha.7/README.md#optional-mcp-setup), or use the full repository checkout below. The alpha.8, alpha.9 and alpha.10 CLI archives exclude the MCP server. This separate process exposes just `ping` and `get_system_health`. It returns CPU, memory and root disk usage percentages and uptime in hours. It opens no listening port and has no command, approval, file or chat tools.

For the full checkout, after cloning the repository and activating a virtual environment, run the following from the repository root. This path works without Node.js, Qt or the web server.

```bash
python -m pip install -r requirements-snapshot.txt
python scripts/check_mcp.py --snapshot
```

The check should report two tools and a successful ping. To connect a client that supports stdio, replace both example paths with absolute paths to your checkout.

```json
{
  "mcpServers": {
    "syspilot": {
      "command": "/path/to/SysPilot/.venv/bin/python",
      "args": ["-m", "backend.mcp_server.snapshot"],
      "cwd": "/path/to/SysPilot"
    }
  }
}
```

Clients use different configuration formats. If your client has no working directory option, use the absolute path to `backend/mcp_server/snapshot.py` as the only argument instead. The client decides where it sends the readings it receives.

### Development boundaries

HTTP MCP and the standalone HTTP launcher are disabled. Use the two-tool stdio profile above. All old proposals are permanently invalid. Authenticated POST requests to `/api/sys/cancel` acknowledge revocation idempotently. Confirmation cannot execute anything. Settings, activity collection and memory still have their own local storage effects.

For Vite only, prefix the backend launch command above with `SYSPILOT_DEV=1`, then run `npm run dev` from `frontend/` and open `http://127.0.0.1:5173`. The proxy preserves Host. The backend accepts that origin and serves `/api/dev-token` only in explicit development mode. Restart without that flag for the built UI or desktop. Those use same-origin HTML token injection. Desktop registers its dynamic loopback port. Never expose either server to a network.

## How the pieces fit

| Component | Responsibility |
| --- | --- |
| [React and TypeScript](frontend/src/pages) | Renders the snapshot, conversation history, settings and approval prompts |
| [FastAPI](backend/api/routes/sysagent.py) | Handles the session-protected snapshot, chat and revocation routes |
| [Diagnostics](backend/mcp_server/diagnostics.py) | Reads Linux system metrics with psutil and system utilities |
| [System agent](backend/mcp_server/sysagent.py) | Uses the selected provider for planning and renders diagnostic evidence locally |
| [MCP server](backend/mcp_server/snapshot.py) | Provides two read-only tools over stdio |

## Help shape future releases

SysPilot is in early development. The [contributor guide](CONTRIBUTING.md) covers the Python suite, browser checks and first contributions.

- **Improve approval controls.** Keep execution disabled pending a separately reviewed human approval design.
- **Check Linux compatibility.** Test the Qt window, missing sensors and low disk space on more distributions. Share reproducible steps with sensitive details removed.
- **Improve release checks.** Automate the clean install, build and tests, then publish versioned installation instructions and release notes.

Voice integration with Alexa+ is a longer-term goal. The browser app and local MCP server are the starting points today.

## Team and license

Satyam More · Omkar Bodhgire · Srushti Mali

Released under the [MIT License](LICENSE).

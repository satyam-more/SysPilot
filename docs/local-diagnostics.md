# SysPilot local diagnostics · v0.1.0-alpha.8

The [published Linux CLI prerelease](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.8) exposes 100 individual read-only diagnostics. It runs without a model, API key, server or tracking setup. It is a separate profile from the published alpha.7 snapshot, which keeps its existing CLI and two-tool stdio interface. Alpha.8 includes only the local diagnostics CLI. It excludes MCP, chat, actions and browser activity collection.

## Setup and examples

Use a trusted single-user Linux system with Python 3.12 and venv. In the extracted directory or repository root, run as a regular user.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python -m backend.local_diagnostics list
.venv/bin/python -m backend.local_diagnostics run get_system_health
.venv/bin/python -m backend.local_diagnostics run get_cpu_mitigation_status
.venv/bin/python -m backend.local_diagnostics run list_running_processes --limit 5 --sort-by memory
.venv/bin/python -m backend.local_diagnostics run get_top_cpu_processes --limit 5 --show-names
.venv/bin/python -m backend.local_diagnostics run get_process_by_name --name editor
.venv/bin/python -m backend.local_diagnostics run get_gpu
```

The only Python dependency is psutil. Pip may access a package index during installation. For an offline install with a compatible local wheel, add `--no-index --find-links /path/to/wheels` to the pip command. Listing tools needs only Python. No installation service or background task is added. To uninstall the extracted profile, discard its directory and the virtual environment created inside it.

## Options

Use one exact name from `list` per invocation. Supply options after the name, at most once each.

| Tool | Options |
| --- | --- |
| list_running_processes | --limit 1–50, --sort-by memory or cpu, --show-names |
| get_top_cpu_processes | --limit 1–30, --show-names |
| get_memory_details | --show-names |
| analyze_safe_to_close | --limit 1–50, --show-names |
| get_process_by_name | required --name QUERY, optional --show-names |
| Remaining 95 | none |

The case-insensitive name substring accepts 1–64 ASCII letters, digits, underscores, periods, pluses and hyphens. Start with a letter, digit or underscore. Never put secrets in a query. Shell history and process listings can retain command-line arguments. Reports show at most eight ranked process rows, even when a larger sample was requested. Names are hidden unless explicitly requested. A restricted character set and pattern checks reduce accidental disclosure but a process can choose a misleading or sensitive label. Keep output private. Resource use and a name cannot establish malware or whether closing a program is safe. First CPU samples may read zero.

Exit 0 means the report has displayable evidence, 1 means unavailable or invalid evidence, and 2 means invalid CLI input. A single report is limited to 4,096 UTF-8 bytes including its final newline. This is a human-readable interface. A successful measurement does not certify health.

## Collection limits

Only the selected diagnostic runs. It may sample processes, local mounts, device attributes, listening sockets, cached package information, recent log entries, startup entries and system services depending on the tool. Network checks use local state and counters without active remote probes. No recursive file search, caller-selected paths, arbitrary commands, privilege escalation, telemetry, model request, web listener or browser-history polling is provided. Keep the host and its installed utilities trusted. A network-mounted home or other remote-backed local storage can still involve operating-system I/O.

Optional local utilities include systemctl, journalctl, systemd-analyze, upower, lspci, lsusb, sensors, lsblk, rfkill, nmcli, apt and dmesg. Utility stdout is capped at 1 MiB with a four-second read deadline per invocation. Kernel and filesystem calls have no guaranteed completion time. Missing permissions, hardware, utilities, local service buses and unsupported formats may cause unavailable or partial results. Do not elevate privileges. Mount sampling filters filesystem types and considers at most 256 partitions. Device and startup inventories are samples. Disk sizes do not imply SMART health. CPU mitigation totals cover ten kernel entries and do not prove overall security.

The published archive passed a clean offline installation in one x86-64 Linux environment with Python 3.12.16 and a local psutil 7.2.2 wheel. The CLI listed 100 tools and returned CPU usage and uptime. CPU pressure was unavailable, so only its error handling was verified there. Synthetic tests cover all 100 reports. Hardware-specific checks and compatibility across distributions remain unverified.

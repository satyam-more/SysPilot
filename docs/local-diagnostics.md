# SysPilot local diagnostics · v0.1.0-alpha.10

This Linux package keeps the 100 read-only diagnostics from alpha.8. Three optional terminal scripts run separately. Only the confirmed load export can save a report. These scripts are outside the diagnostic registry and unavailable to AI. No GUI, model, API key, tracking, HTTP or MCP server, shell executor or system repair is included.

## Verify and extract

Use a new empty directory containing only the trusted release archive and its corresponding SHA256SUMS. Compare the first digest with the independently trusted release digest before extraction. The first line covers the archive. The remaining lines cover its files. Checksums alone cannot authenticate the publisher.

```sh
head -n 1 SHA256SUMS | sha256sum --check --strict - &&
tar -xzf SysPilot-local-0.1.0-alpha.10.tar.gz &&
sha256sum --check --strict SHA256SUMS &&
cd SysPilot-local-0.1.0-alpha.10
```

Stop if any check fails.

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

## Optional foreground commands

Use a regular account in a trusted foreground terminal. These commands use only Python's standard library. From the extracted root, replace 731 with a current PID you selected yourself.

```sh
python3.12 -ISB scripts/process_preview.py --preview-stop 731
```

[Process preview](process-preview.md) describes a hypothetical stop. It never signals, offers approval or certifies safety. A matching Linux procfs and pidfd support are required. Some targets are intentionally refused.

For [load export](save-report.md), choose an existing owner-only directory (0700) on a trusted local filesystem. Its ancestors must have trusted ownership and no group or other write access. From that directory use the actual absolute path of the extracted script.

```sh
python3.12 -ISB /path/to/SysPilot-local-0.1.0-alpha.10/scripts/save_report.py --save-load-here
```

Check the displayed destination and exact bytes. Type CANCEL to decline or the fresh SAVE phrase within 30 seconds to create one 0600 load.txt inside a new 0700 directory. This saves only aggregate load and CPU affinity count. Linux O_TMPFILE, procfs linking and directory sync must work. On uncertain completion, inspect the destination before retrying. Saved reports persist independently of the installation.

### New in alpha.10 · Manage a short load sample

From the extracted directory, start a [managed sampler](managed-sampler.md).

```sh
python3.12 -ISB scripts/managed_sampler.py --sample-load
```

The child samples one-minute system load once per second for up to 20 readings.
Type the displayed STOP phrase within 15 seconds to finish early. Denying,
cancelling or letting the prompt expire leaves the sampler to finish normally.
Only this run’s child can accept the private stop request. It requires Linux
pidfd support and a foreground terminal. No other PID or program can be supplied.
If the final status is unverified, do not assume the sampler stopped.

## Diagnostic options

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

The earlier alpha.8 archive passed a clean offline installation in one x86-64 Linux environment with Python 3.12.16 and a local psutil 7.2.2 wheel. The CLI listed 100 tools and returned CPU usage and uptime. CPU pressure was unavailable, so only its error handling was verified there. Synthetic tests cover all 100 reports. Hardware-specific checks and compatibility across distributions remain unverified.

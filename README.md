# SysPilot Linux snapshot · v0.1.0-alpha.7

**This preview supports a read-only terminal command and read-only MCP over stdio.** Get CPU, memory and root disk usage percentages and uptime in hours without an AI key or a listening port. Use a trusted client on your own Linux machine. A client can forward results to a provider.

**Cumulative public prerelease:** this package consolidates the individually reviewed development candidates formerly labeled alpha.7 through alpha.17, without changing the diagnostic code. The public version sequence follows alpha.6. The full development system-agent registry has 100 diagnostics; this minimal archive contains 64 additional standalone read-only checks and the unchanged two-tool snapshot MCP, not the full agent.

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
- **gpu** uses `/usr/bin/lspci -k` to show recognized kernel drivers for up to four PCI display controllers. An unknown label means a driver is missing or unrecognized. If no driver is recognized the command reports unavailable. This does not check driver versions or other hardware.
- **kernel** counts up to the last 15 nonempty lines of warning and error output from `/usr/bin/dmesg`. It prints no log text. A count of 15 may mean more lines exist. Zero does not establish system health.

The advanced command returns 0 on success, 2 for invalid arguments or unavailable readings, and 130 if interrupted during sampling. Missing utilities, restricted kernel logs, unrecognized graphics drivers, slow tools or utility output over 4 MiB can make a reading unavailable. The GPU and kernel checks accept up to 4 MiB of utility output. They read at most one more byte to detect overflow and discard partial results. Reading and waiting for the utility share a four-second deadline. Startup, cleanup and parsing can add time. This limits captured bytes, not total memory use. Kernel access may be restricted to administrators. Leave permissions unchanged. No administrator access is required or requested.

RAM and CPU skip unusable process records before ranking. If no positive valid readings remain, the check reports unavailable. Compare a PID with your local system monitor at the same time. IDs can be reused. By default the rankings omit process names. No command lines, paths or account fields are requested for display. Review output before sharing. High usage does not establish malware, and this preview never terminates processes.

### Show process names locally

```bash
.venv/bin/python -m backend.diagnostic_cli ram --show-names
.venv/bin/python -m backend.diagnostic_cli cpu --show-names
```

Only RAM and CPU accept this flag, before or after the check name. It adds a local label of up to 32 ASCII letters, digits, dots, underscores, plus signs or hyphens, starting with a letter or digit. Other labels appear as hidden. Missing names appear as unknown. Process labels can be misleading or personally identifying even after filtering. Keep named output private. The MCP profile has no access to this option.

## Five performance checks (batch 1 of 13)

Run these local, read-only commands from this directory as a regular Linux user:

```bash
.venv/bin/python -m backend.mcp_server.performance get_cpu_pressure
.venv/bin/python -m backend.mcp_server.performance get_memory_pressure
.venv/bin/python -m backend.mcp_server.performance get_io_pressure
.venv/bin/python -m backend.mcp_server.performance get_cgroup_throttling
.venv/bin/python -m backend.mcp_server.performance get_process_wait_states
```

They return JSON aggregate readings from fixed Linux kernel files, with no raw lines or process identifiers. PSI requires kernel support; cgroup v2 root counters may be unavailable and can differ from your caller's cgroup. These tools neither diagnose malware nor confirm an OOM kill. See [performance guide](docs/performance.md) for exit codes, data scope, privacy and limitations. These five checks are CLI-only in the minimal archive; the separate development agent exposes them, but the two-tool MCP snapshot is unchanged.

## Five hardware and driver checks (batch 2 of 13)

```bash
.venv/bin/python -m backend.mcp_server.hardware get_pci_binding
.venv/bin/python -m backend.mcp_server.hardware get_module_states
.venv/bin/python -m backend.mcp_server.hardware get_usb_errors
.venv/bin/python -m backend.mcp_server.hardware get_firmware_warnings
.venv/bin/python -m backend.mcp_server.hardware get_drm_activation
```

These local-only checks return aggregate counts, not device identities or raw kernel logs. USB and firmware checks sample up to 256 oldest available kernel records and may return unavailable under normal user permissions. Do not elevate privileges. The sample can omit later messages, and text matches are heuristic. Read the [hardware guide](docs/hardware.md) for the remaining limitations. The full development system agent exposes these tools but is not included in this release.

## Five network checks (batch 3 of 13)

```bash
.venv/bin/python -m backend.mcp_server.network get_link_states
.venv/bin/python -m backend.mcp_server.network get_packet_faults
.venv/bin/python -m backend.mcp_server.network get_ipv4_defaults
.venv/bin/python -m backend.mcp_server.network get_resolver_config
.venv/bin/python -m backend.mcp_server.network get_tcp_retransmissions
```

These local-only checks return aggregate link states, errors and drops, IPv4 default-route counts, resolver configuration counts and TCP retransmission/failed connection counts. They make no external requests and return no raw interface names, IP addresses or DNS names. They cannot prove connectivity or firewall status. See [network guide](docs/network.md) for scope and limits.

## Five storage checks (batch 4 of 13)

```bash
.venv/bin/python -m backend.mcp_server.storage get_root_inodes
.venv/bin/python -m backend.mcp_server.storage get_readonly_mounts
.venv/bin/python -m backend.mcp_server.storage get_md_redundancy
.venv/bin/python -m backend.mcp_server.storage get_filesystem_errors
.venv/bin/python -m backend.mcp_server.storage get_block_io_timing
```

These checks return aggregate inode use, read-only mount counts, Linux MD RAID slot-map redundancy, possible filesystem warning/error counts and cumulative mean I/O timing. They are not SMART tests and cannot establish disk health. Kernel warning access may be restricted; leave permissions unchanged. See [storage guide](docs/storage.md) for limits. No raw file names, paths, device IDs, or error messages are printed.

## Five defensive security policy checks (batch 5 of 13)

```bash
.venv/bin/python -m backend.mcp_server.policy get_aslr_policy
.venv/bin/python -m backend.mcp_server.policy get_lockdown_policy
.venv/bin/python -m backend.mcp_server.policy get_selinux_policy
.venv/bin/python -m backend.mcp_server.policy get_yama_policy
.venv/bin/python -m backend.mcp_server.policy get_unprivileged_bpf_policy
```

These read-only policy indicators read fixed configuration settings and report only recognized modes. They do not change any settings, load programs or establish overall system safety or malware status. Missing data never implies a disabled policy. Keep security settings private; no provider is involved in the local CLI. See [policy guide](docs/policy.md) for scope and exit codes.

## Five system reliability checks (batch 6 of 13)

```bash
.venv/bin/python -m backend.mcp_server.reliability get_file_handle_use
.venv/bin/python -m backend.mcp_server.reliability get_oom_kills
.venv/bin/python -m backend.mcp_server.reliability get_time_sync_marker
.venv/bin/python -m backend.mcp_server.reliability get_suspend_outcomes
.venv/bin/python -m backend.mcp_server.reliability get_pcm_endpoints
```

These read-only local tools count system file handles, OOM kills, the presence of a systemd time-sync marker, suspend outcomes and ALSA PCM endpoints. They return aggregate indicators without raw identities or audio recording/playback. A synchronization marker does not establish current clock accuracy; PCM endpoints do not establish working audio. See [reliability guide](docs/reliability.md).

## Five memory accounting checks (batch 7 of 13)

```bash
.venv/bin/python -m backend.mcp_server.memory get_memory_commit
.venv/bin/python -m backend.mcp_server.memory get_swap_activity
.venv/bin/python -m backend.mcp_server.memory get_slab_usage
.venv/bin/python -m backend.mcp_server.memory get_hugepage_pool
.venv/bin/python -m backend.mcp_server.memory get_writeback_backlog
```

These read-only checks report memory commitment, cumulative swap traffic, slab use, the default HugeTLB pool, and pending writeback using fixed procfs counters. They cannot establish a memory leak or diagnose root cause. See [memory accounting guide](docs/memory.md).

## Five CPU scheduling checks (batch 8 of 13)

```bash
.venv/bin/python -m backend.mcp_server.scheduling get_task_churn
.venv/bin/python -m backend.mcp_server.scheduling get_cpu_steal
.venv/bin/python -m backend.mcp_server.scheduling get_runqueue_delay
.venv/bin/python -m backend.mcp_server.scheduling get_realtime_budget
.venv/bin/python -m backend.mcp_server.scheduling get_round_robin_slice
```

These fixed-source read-only checks report cumulative task churn, CPU steal ticks, scheduler queue delay and timeslices, global real-time scheduling budget, and the configured round-robin slice. A cumulative total is not a live rate or proof of a root cause. See [scheduling guide](docs/scheduling.md).

## Five cgroup v2 limits checks (batch 9 of 13)

```bash
.venv/bin/python -m backend.mcp_server.cgroup get_cgroup_cpu_quota
.venv/bin/python -m backend.mcp_server.cgroup get_cgroup_memory_limits
.venv/bin/python -m backend.mcp_server.cgroup get_cgroup_task_limit
.venv/bin/python -m backend.mcp_server.cgroup get_cgroup_cpu_set
.venv/bin/python -m backend.mcp_server.cgroup get_cgroup_io_limits
```

These aggregate checks read the visible cgroup v2 mount root, which can differ from the caller's actual group. They cannot account for ancestor restrictions or establish actual throttling. See [cgroup guide](docs/cgroup.md).

## Five passive network queue checks (batch 10 of 13)

```bash
.venv/bin/python -m backend.mcp_server.queues get_listen_queue
.venv/bin/python -m backend.mcp_server.queues get_udp_buffer_errors
.venv/bin/python -m backend.mcp_server.queues get_ipv4_reassembly
.venv/bin/python -m backend.mcp_server.queues get_tcp_memory_pressure
.venv/bin/python -m backend.mcp_server.queues get_softnet_backlog
```

These passive counters report local TCP listen events, UDP buffer errors, IPv4 reassembly, TCP memory pressure and softnet backlog events. They do not send network traffic, measure current queue depth, or identify applications. See [queue guide](docs/queues.md).

## Five power policy checks (batch 11 of 13)

```bash
.venv/bin/python -m backend.mcp_server.power get_suspend_mode
.venv/bin/python -m backend.mcp_server.power get_hibernation_policy
.venv/bin/python -m backend.mcp_server.power get_pcie_aspm_policy
.venv/bin/python -m backend.mcp_server.power get_usb_autosuspend
.venv/bin/python -m backend.mcp_server.power get_cpu_idle_governor
```

These checks read configured power policies and idle selection, not actual power draw or successful suspend/hibernate behavior. They never modify power state. See [power guide](docs/power.md).

## Five filesystem accounting checks (batch 12 of 13)

```bash
.venv/bin/python -m backend.mcp_server.fs_accounting get_dentry_cache
.venv/bin/python -m backend.mcp_server.fs_accounting get_aio_capacity
.venv/bin/python -m backend.mcp_server.fs_accounting get_inotify_limits
.venv/bin/python -m backend.mcp_server.fs_accounting get_quota_cache
.venv/bin/python -m backend.mcp_server.fs_accounting get_file_refaults
```

These aggregate read-only indicators summarize directory cache, AIO reservations, inotify limits, quota cache and file-backed refault counters. They do not scan files, read actual user quotas or measure device health. See [filesystem accounting guide](docs/fs_accounting.md).

## Four kernel recovery indicators (batch 13 of 13)

```bash
.venv/bin/python -m backend.mcp_server.recovery get_hung_task_timeout
.venv/bin/python -m backend.mcp_server.recovery get_lockup_watchdog
.venv/bin/python -m backend.mcp_server.recovery get_panic_reboot_policy
.venv/bin/python -m backend.mcp_server.recovery get_crash_kernel_status
```

These read-only indicators describe kernel recovery configuration, not successful recovery or crash capture. They never trigger failures, change settings or access crash images. See [kernel recovery guide](docs/recovery.md).

**Sixty-four new diagnostic checks are included across thirteen standalone CLI modules.** The development system-agent registry has 100 diagnostics (103 total including action proposals and fix guide); the minimal archive does not include that full registry. They are local CLI commands in this minimal archive; the full development system-agent registry includes them separately. The two read-only MCP snapshot tools are unchanged.

## Optional MCP setup

```bash
.venv/bin/python scripts/check_mcp.py --snapshot
```

Expect a successful ping and exactly two tools. Set your MCP client's working directory to the extracted folder and its command to the absolute path of `.venv/bin/python` there. Pass `-m` and `backend.mcp_server.snapshot` as separate arguments. Call `get_system_health` for readings. The other tool is `ping`.

To uninstall, disconnect the client, remove its configuration entry and discard the dedicated extraction directory and virtual environment.

The two aggregate tools are unchanged. A configured client may forward readings to a provider. Hosted AI chat in the separate development app requires a configured provider, model and API key. Provider charges may apply.

**Full HTTP MCP is unsupported in this preview.** The full repository includes a web server whose clients can confirm actions without a separate browser click. Leave it off. Desktop, chat, collectors and system actions are also outside this preview. See [Security](SECURITY.md).

## Candidate verification

This cumulative preview is repackaged from the reviewed alpha.17 candidate (`315bffe85d8dbb66bfcb68325cfd29808b8584e6`), which builds on the reviewed alpha.16 candidate (`ad29224b0fd92e4a84e7c15f6ef602a0185d2c2c`) and adds four kernel recovery indicators from [PR #31](https://github.com/satyam-more/SysPilot/pull/31) (`83ae4ef09d0bf63ef78295a7f5e0b454d7aae205`). Independent QA added 53 fixture cases; 1490 fixture-only regression tests and 1361 targeted cases passed. The [white-box QA report](https://github.com/satyam-more/SysPilot/blob/12f326d2c42cca27345d86ad07c731345a496564/docs/diagnostic-qa.md) measures 100% executable-line and 94.12% conditional-bytecode branch-outcome coverage for recovery; all thirteen modules exceeded 80% in both. No live hardware, failure triggers, provider, standalone MCP or full app validation; full development agent excluded from this minimal archive.

## Team and license

Satyam More · Omkar Bodhgire · Srushti Mali

Released under the [MIT License](LICENSE).

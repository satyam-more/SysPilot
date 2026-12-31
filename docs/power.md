# Linux power policies

From a Python 3.10+ checkout run
`python -m backend.mcp_server.power get_suspend_mode`.
Substitute any registry name below. The CLI uses only the standard library.
Agent inputs must be exactly `{}`. Configured agents can forward results
to a provider at a cost. No actions, sleep transitions or device changes.

Each check reads one fixed sysfs attribute (256 bytes plus one overflow
byte). Trusted mounts are assumed. Kernel response times are unbounded.
Container views may reflect the host or omit attributes. Exit 0 returns
status ok plus the fields below. Exit 1 returns status permission_denied,
unavailable or invalid_or_oversized. Unknown modes fail closed.
Invalid usage exits 2. Settings cannot establish actual power savings.

- `get_suspend_mode` returns the `selected` mem_sleep variant and number
  of `options`. The selection applies to mem sleep requests. It does
  not measure past suspend outcomes or prove that sleep will succeed.
- `get_hibernation_policy` returns the `selected` disk action and number
  of listed `options`. A single disabled marker means no usable action.
  Other selections do not verify swap capacity or resume configuration.
- `get_pcie_aspm_policy` returns the global `selected` ASPM policy and
  count of `options`. Actual link states depend on device and firmware.
- `get_usb_autosuspend` returns `disabled_by_default` and `delay_seconds`
  for newly detected USB devices. Negative defaults yield null delay.
  Zero permits immediate autosuspend. Drivers may override the default.
- `get_cpu_idle_governor` reports `governor` from current_governor_ro.
  Recognizes menu, teo, ladder and haltpoll. This governs idle selection,
  separate from CPU frequency scaling. No residency times are measured.

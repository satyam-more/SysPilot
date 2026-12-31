# Linux kernel recovery indicators

From a Python 3.10+ checkout run
`python -m backend.mcp_server.recovery get_hung_task_timeout`.
Substitute any registry name below. The standard-library CLI is local.
System agent calls require exactly `{}` and may forward configuration
to a provider at a cost. No settings are changed and no failure is triggered.

Each fixed kernel attribute is limited to 32 bytes plus one overflow
byte. Trusted mounts are assumed. Containers may expose host settings
or omit them. No kernel response time guarantee. Exit 0 returns status
ok and the listed fields. Exit 1 returns only status permission_denied,
unavailable or invalid_or_oversized. Missing settings never imply false.
Invalid usage exits 2.

- `get_hung_task_timeout` reports `timeout_seconds` and `disabled` from
  hung_task_timeout_secs. Zero turns off this check. This setting does
  not enumerate blocked tasks or show whether a hang has occurred.
- `get_lockup_watchdog` reports `watchdog_switch` and `threshold_seconds`
  from watchdog and watchdog_thresh. A zero threshold disables detection
  even with the switch on. These separate reads cannot verify individual
  CPU coverage, exact detection delays or a hardware reset watchdog.
- `get_panic_reboot_policy` reports `mode` and `delay_seconds` from
  kernel.panic. Negative values mean immediate (0 seconds), zero means
  wait_indefinitely (null), and positive values mean delayed. External
  watchdogs and crash handling can affect actual restart behavior.
- `get_crash_kernel_status` reads kexec_crash_loaded to report `loaded`.
  A loaded image cannot guarantee successful crash capture or storage.
  Missing support returns unavailable. No crash images or logs are read.

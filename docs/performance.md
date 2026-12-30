# Local Linux performance checks

From the extracted Linux preview directory with Python 3.12, run
`python -m backend.mcp_server.performance get_cpu_pressure`.
Replace the final argument with one name below. JSON output uses exit 0 for
success, 1 for unavailable, denied, malformed or oversized data and 2 for
invalid usage. Each tool reads one fixed kernel file (64 KiB plus one
overflow byte). This bounds bytes, not kernel response time. Requires
standard trusted Linux procfs and cgroup mounts. Container views may
reflect the host. Missing data never means zero.

In the separate full development app, the system agent accepts only an empty JSON object for these tools. The minimal release does not include that agent.
A configured agent can forward aggregate results to a provider and may
incur charges. The local CLI uses only the standard library. These checks
do not change the HTTP action approval gate or snapshot MCP tools.

Pressure stall information (PSI) requires kernel support. avg10, avg60
and avg300 are percentages over 10, 60 and 300 seconds. Some means at
least one task stalled. Full means all non-idle tasks stalled.

- `get_cpu_pressure` reports tasks waiting for CPU. System CPU full is undefined.
- `get_memory_pressure` reports memory stalls. It cannot confirm OOM kills.
- `get_io_pressure` reports I/O stalls without identifying a disk or process.
- `get_cgroup_throttling` reports cumulative periods, throttled periods
  and microseconds at the visible cgroup v2 mount root. This can differ
  from the caller's group. Missing CPU controller counters (common at
  the host root) return invalid_or_oversized. Compare samples over time.
- `get_process_wait_states` reports runnable and I/O-blocked tasks from
  /proc/stat. Counts are instantaneous and exclude other wait types.
  Large systems may exceed the size limit. No PID or task name is returned.

None of these metrics establishes a cause or identifies malware.

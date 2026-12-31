# Linux cgroup v2 limits

From a Python 3.10+ checkout run
`python -m backend.mcp_server.cgroup get_cgroup_cpu_quota`
or substitute a registry name below. The local CLI uses the standard library.
Agent inputs must be exactly `{}`. Configured agents may forward aggregates
to a provider and incur charges.

All checks use fixed files at the visible /sys/fs/cgroup mount root.
That root may differ from the caller's group. Many settings are absent
at the host root or when controllers are unavailable. No hierarchy is
traversed. Ancestor limits can still apply. Null means the local setting
reported max. Separate reads can race with changes. Trusted cgroup v2
mounts are assumed. Scalar files are capped at 64 bytes. All byte bounds
allow one additional detection byte. Kernel response time is unbounded.

Exit 0 returns status ok with the listed fields. Exit 1 returns only
permission_denied, unavailable or invalid_or_oversized in status.
Invalid usage exits 2. No snapshot MCP or HTTP action changes.

- `get_cgroup_cpu_quota` returns `quota_us` and `period_us` from cpu.max.
  Their ratio for finite quotas gives CPU equivalents for fair-class
  scheduling. Actual throttling is measured separately by get_cgroup_throttling.
- `get_cgroup_memory_limits` returns `current_bytes`, `high_bytes` and
  `max_bytes` from memory.current, memory.high and memory.max.
  The high reclaim threshold can be exceeded. Usage includes descendants.
- `get_cgroup_task_limit` returns `current_tasks` and `max_tasks`
  from pids.current and pids.max. Tasks include threads. Migration or
  lowering a limit can leave the count above the ceiling.
- `get_cgroup_cpu_set` counts `effective_cpus` from sorted, disjoint
  cpuset.cpus.effective ranges (4 KiB). Per-task affinity can be narrower.
  An empty list returns unavailable. No CPU identifiers are returned.
- `get_cgroup_io_limits` returns `device_rows`, `bandwidth_limited`
  and `iops_limited` from io.max (64 KiB). A device with finite limits
  in either direction counts once per category and may appear in both.
  An empty file means no listed local rows. No device identifiers are returned.

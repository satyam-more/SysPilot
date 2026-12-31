# Linux CPU scheduling diagnostics

From a Python 3.10+ checkout run
`python -m backend.mcp_server.scheduling get_task_churn`
or substitute a registry name below. The standard-library CLI is local.
System agent calls accept exactly `{}` and can forward aggregate results
to a configured provider at a cost. No changes to HTTP actions or snapshot MCP.

Exit 0 returns JSON with status ok and the listed fields. Exit 1 returns
permission_denied, unavailable or invalid_or_oversized in status. Invalid
usage exits 2. Trusted procfs is assumed. Containers can see host-wide
totals. Each bound permits one additional overflow byte. No kernel response
time guarantee. Compare cumulative counters within a boot. A high total
alone cannot identify a cause.

- `get_task_churn` reads /proc/stat (64 KiB) for cumulative
  `context_switches` and `tasks_created`, including threads.
  Divide changes by elapsed seconds to compare rates.
- `get_cpu_steal` reads /proc/stat (64 KiB) for `steal_ticks` and
  `total_ticks` across CPUs. The first eight fields already include
  guest time. Compare changes over the same interval. Zero steal does
  not rule out virtualization. I/O wait accounting can be imprecise.
- `get_runqueue_delay` sums cumulative `queue_wait_ns` and `timeslices`
  across visible CPU rows in /proc/schedstat versions 15–17 (64 KiB).
  Wait is summed across tasks, so it can exceed elapsed time. Disabled
  statistics can yield zeros. Large systems may exceed the read bound.
- `get_realtime_budget` returns `period_us` and `runtime_us` from the
  global sched_rt settings (32 bytes each). Null runtime represents
  the kernel's -1 unlimited setting. Separate reads may race with
  changes. These settings do not show actual throttling.
- `get_round_robin_slice` returns `timeslice_ms` from sched_rr_timeslice_ms
  (32 bytes). This configured quantum applies to SCHED_RR tasks only
  and cannot predict actual response time.

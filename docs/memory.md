# Memory accounting and paging

From the development checkout with Python 3.10+, run
`python -m backend.mcp_server.memory get_memory_commit`.
Substitute any registry name below. The local CLI uses the standard library.
System agent calls take exactly `{}` and may forward aggregates to a
configured provider at a cost. No new snapshot MCP or HTTP action tools.

Exit 0 returns JSON with `status` set to `ok` and the listed integer fields.
Linux meminfo kB values are KiB. Exit 1 returns only `status` with
`permission_denied`, `unavailable` (including missing counters) or
`invalid_or_oversized`. Invalid usage exits 2. Each call reads one fixed
procfs file up to 64 KiB plus one overflow byte. Requires trusted Linux
mounts. Views can reflect host totals in containers. No kernel response
time guarantee. These indicators cannot establish malware or root cause.

- `get_memory_commit` (/proc/meminfo) returns `committed_kib`, `commit_limit_kib`.
  Committed virtual memory can exceed the accounting limit under overcommit. These are not resident usage or guaranteed headroom.
- `get_swap_activity` (/proc/vmstat) returns `pages_in`, `pages_out`.
  Compare two samples within a boot for traffic. These cumulative page counts omit page size and do not report current swap occupancy.
- `get_slab_usage` (/proc/meminfo) returns `reclaimable_kib`, `unreclaimable_kib`.
  Reclaimable slab is not necessarily available immediately. A high reading alone does not establish a leak.
- `get_hugepage_pool` (/proc/meminfo) returns `total_pages`, `free_pages`, `reserved_pages`, `surplus_pages`.
  Counts cover the default HugeTLB page size only. Reservations can overlap free pages. Transparent huge pages are separate.
- `get_writeback_backlog` (/proc/meminfo) returns `dirty_kib`, `writeback_kib`.
  Dirty memory awaits writeout and writeback is in progress. Normal bursts can raise both counters. One sample cannot diagnose a slow disk.

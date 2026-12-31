# Linux filesystem accounting

From a Python 3.10+ checkout run
`python -m backend.mcp_server.fs_accounting get_dentry_cache`.
Substitute any registry name below. The standard-library CLI runs locally.
Agent calls accept exactly `{}`. A configured agent may forward aggregates
to a provider at a cost. No file scans, device access or settings changes.

Exit 0 returns status ok and the listed integer counters. Exit 1 returns
only status permission_denied, unavailable or invalid_or_oversized.
Invalid usage exits 2. Each fixed procfs file is limited to 128 bytes
unless specified, plus one overflow byte. Trusted mounts are assumed.
Containers may see host-wide totals. Separate reads can race with
changes. Kernel response times are unbounded.

- `get_dentry_cache` reads the six fields in fs/dentry-state and reports
  `allocated`, `unused` and `negative` entries. Negative entries cache
  missing names. Older kernels may leave that field unused. These counts
  do not measure free disk space or identify individual files.
- `get_aio_capacity` reports `reserved_events` and `max_events` from
  fs/aio-nr and fs/aio-max-nr. Native Linux AIO context reservations
  differ from active requests and exclude io_uring.
- `get_inotify_limits` reads fs/inotify limits for `watches_per_user`,
  `instances_per_user` and `events_per_instance`. The queue limit applies
  at instance creation. No current watch counts or watched paths are read.
- `get_quota_cache` reads fs/quota counters for `allocated_records` and
  `free_records`. These are kernel quota cache objects. They cannot show
  remaining user space or whether quotas are enforced on any filesystem.
- `get_file_refaults` reads vmstat (64 KiB) for cumulative `file_refaults`
  and `file_activations` of previously evicted file-backed pages. Compare
  samples within a boot. Older combined counters return unavailable.
  These counts alone cannot establish a performance problem.

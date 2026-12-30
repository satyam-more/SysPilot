# Local Linux storage checks

Run `python -m backend.mcp_server.storage get_root_inodes` from the extracted Linux preview directory with Python 3.12 or substitute another tool below. Local CLI uses the standard
library. In the separate full development app, system agent calls require an empty JSON object and can forward
aggregate results to a configured provider at a cost. That agent is not included in this release.

Exit 0 means collection succeeded. Exit 1 reports permission_denied,
unavailable or invalid_or_oversized. Exit 2 indicates invalid usage.
Requires trusted Linux kernel mounts. Containers may see host counters.
File limits allow one extra overflow byte. No kernel response time
guarantee. No disk probes, directory scans, repairs or SMART checks.

- `get_root_inodes` uses one statvfs call on the root filesystem.
  Free inodes may include reserved capacity. Zero or unspecified totals
  return unavailable. Other mounts and user quotas are outside scope.
- `get_readonly_mounts` counts per-mount ro flags in /proc/self/mountinfo
  (256 KiB), including virtual and bind mounts. Read-only may be intended.
  Superblock flags and permissions can further restrict writes.
- `get_md_redundancy` checks Linux software RAID slot maps in /proc/mdstat
  (64 KiB). Missing members can reflect a rebuild. Zero maps means no
  recognized redundancy maps, never proof of disk health. Inactive arrays
  and levels without slot maps may be omitted.
- `get_filesystem_errors` reuses the hardware module's nonblocking
  /dev/kmsg reader (up to 256 oldest available records, 8192 bytes each).
  It counts kernel warnings or worse with ext2/3/4, XFS, Btrfs or F2FS
  error markers. Access is often restricted. Matches may be historical,
  ambiguous or incomplete. Zero matches cannot rule out corruption.
- `get_block_io_timing` divides cumulative read and write milliseconds by
  corresponding completed operations across /proc/diskstats rows (128 KiB).
  Includes partitions and stacked devices, so I/O can be counted more
  than once. Null means no completions. These averages can hide spikes
  and counter resets and do not measure current application latency.

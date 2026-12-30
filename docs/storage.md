# Local Linux storage checks

Run `python -m backend.mcp_server.storage get_root_inodes` in a Python 3.10+
checkout or substitute another tool below. Local CLI uses the standard
library. System agent calls require an empty JSON object and can forward
aggregate results to a configured provider at a cost.

Exit 0 means collection succeeded. Exit 1 reports permission_denied,
unavailable or invalid_or_oversized. Exit 2 indicates invalid usage.
Requires trusted Linux kernel mounts. Containers may see host counters.
File limits allow one extra overflow byte. No kernel response time
guarantee. No disk probes, directory scans, repairs or SMART checks.

- `get_root_inodes` uses one statvfs call on the root filesystem.
  Free inodes may include reserved capacity. Zero or unspecified totals
  return unavailable. Other mounts and user quotas are outside scope.

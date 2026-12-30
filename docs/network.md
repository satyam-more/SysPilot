# Local network diagnostics

From the extracted Linux preview directory with Python 3.12, run
`python -m backend.mcp_server.network get_link_states` or substitute a name below.
Local CLI checks use the standard library and make no network requests.
In the separate full development app, agent tools require an empty JSON object. The minimal archive excludes that agent. Configured agents may forward
aggregate results to a provider and incur charges. No HTTP action or
snapshot MCP changes.

Exit 0 means collection succeeded, including valid zero counts. Exit 1
reports permission_denied, unavailable or invalid_or_oversized. Invalid
usage exits 2. Requires trusted Linux mounts and system configuration.
Containers may see different namespaces. Limits include one additional
byte or directory entry for overflow detection. No response time guarantee.
No check proves connectivity or identifies malware.

- `get_link_states` counts sysfs operstate values including virtual
  interfaces except lo. Up does not establish internet access. At most
  256 entries and 32 bytes per attribute. Nonstandard interface names
  outside ASCII letters, digits, dots, underscores and hyphens fail closed.
- `get_packet_faults` sums receive and transmit errors and drops from
  /proc/net/dev (64 KiB) except lo. Virtual links can double count.
  Compare samples over time and allow for interface resets.
- `get_ipv4_defaults` counts IPv4 default rows and those marked up without
  a reject flag in /proc/net/route (64 KiB). Excludes IPv6 and cannot
  account for policy routing or confirm gateway reachability.
- `get_resolver_config` counts literal nameserver entries, loopbacks and
  unsupported directives in /etc/resolv.conf (16 KiB ASCII). Only direct
  files and fixed systemd-resolved, NetworkManager or resolvconf targets
  under /run are supported. Scoped IPv6 entries count as unsupported.
  A loopback stub may be intentional. This does not test DNS resolution.
- `get_tcp_retransmissions` reads cumulative RetransSegs and AttemptFails
  from /proc/net/snmp (64 KiB). Changes can suggest transport issues.
  Counts alone cannot identify a cause or establish firewall status.

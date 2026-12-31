# Passive Linux network queue diagnostics

Run `python -m backend.mcp_server.queues get_listen_queue` from a Python
3.10+ checkout. Substitute one of the registry names below. The CLI
uses the standard library and sends no traffic. Agent calls require
exactly `{}` and can forward aggregate results to a configured provider
at a cost. No changes to HTTP actions or snapshot MCP.

Each tool reads one fixed procfs file up to 64 KiB plus one overflow
byte. Trusted kernel mounts are assumed. Kernel response time is
unbounded. Exit 0 returns status ok and integer counters. Exit 1
returns only status permission_denied, unavailable (including missing
counters) or invalid_or_oversized. Exit 2 indicates invalid usage.

Compare successive readings from the same namespace and boot. Counters
can wrap or reset. They do not show current queue depth, identify
applications or prove a specific cause. No addresses or names are emitted.

- `get_listen_queue` (/proc/net/netstat) returns `listen_overflows`, `listen_drops`.
  These counters can overlap. Drops can have other causes besides a full accept queue.
- `get_udp_buffer_errors` (/proc/net/snmp) returns `receive_buffer_errors`, `send_buffer_errors`.
  These are socket buffer errors. They do not count interface faults or cover IPv6.
- `get_ipv4_reassembly` (/proc/net/snmp) returns `fragments_received`, `datagrams_reassembled`, `reassembly_failures`.
  Fragments and datagrams have different units. A ratio of failures to fragments is not a packet loss rate.
- `get_tcp_memory_pressure` (/proc/net/netstat) returns `memory_pressure_events`, `receive_queue_drops`.
  A pressure event is not a duration. Queue drops need not coincide with pressure events.
- `get_softnet_backlog` (/proc/net/softnet_stat) sums `processed`,
  `backlog_drops` and `time_squeeze` across CPU rows. Time squeeze
  counts processing budget or time exhaustion events. These per-CPU
  counters can reflect the host and can wrap individually. Very large
  systems may exceed the file size limit.

# Linux reliability indicators

From the extracted Linux preview directory with Python 3.12, run
`python -m backend.mcp_server.reliability get_file_handle_use`
or substitute another tool below. The local CLI uses only the standard
library. The separate development agent (not included in this release) requires an empty JSON object and may forward aggregate results to a configured provider at a cost.

Exit 0 means collection succeeded. Exit 1 means permission_denied,
unavailable or invalid_or_oversized. Exit 2 means invalid usage.
Requires trusted kernel and runtime mounts. Container views may be
incomplete or host-wide. Reads allow one overflow byte beyond the limits
below. Kernel response times are unbounded. Results cannot establish a
cause, prove malware or guarantee service health.

- `get_file_handle_use` reads file-nr (128 bytes). Allocated minus unused
  represents system file handles. The ceiling is system-wide. Individual
  processes can exhaust their descriptor limits independently.
- `get_oom_kills` reads vmstat (64 KiB). The cumulative count may include
  cgroup events. It gives no victim identities or timestamps. Compare
  samples within a boot. Absent counters return unavailable.
- `get_time_sync_marker` checks only the file type of the standard systemd
  timesync synchronized marker. Presence suggests a sync event this boot.
  It cannot verify current accuracy or freshness. A missing marker returns
  unavailable, including systems using other time services.
- `get_suspend_outcomes` reads the success and fail suspend_stats counters
  (32 bytes each). Separate reads may race with a suspend. Failures do
  not identify a device or describe wake quality.
- `get_pcm_endpoints` counts ALSA PCM rows advertising playback or
  capture (64 KiB). Duplex entries contribute to both counts. Device
  labels are discarded. No audio is recorded or played. This does not
  test routing, volume, application access or user audio services.

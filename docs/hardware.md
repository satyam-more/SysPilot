# Linux hardware diagnostics

From the extracted Linux preview directory run `python -m backend.mcp_server.hardware get_pci_binding`
with Python 3.12 or substitute another name below. The local CLI needs
only the standard library. In the separate full development app (not included in this archive), the system agent takes an empty JSON object
per tool and may forward counts to a configured provider at a cost.
No HTTP action or snapshot MCP changes.

Exit 0 reports JSON counts. Exit 1 indicates permission_denied, unavailable
or invalid_or_oversized. Exit 2 indicates invalid usage. Use normal user
permissions. Requires trusted Linux kernel mounts, including standard
sysfs links. Container views can be incomplete or host-wide. Device
changes during a scan may invalidate results. Directory scans process
at most 512 entries with one extra overflow check. File limits allow
one extra detection byte. No kernel response time guarantee.

- `get_pci_binding` checks PCI function uevents (4 KiB each). A missing
  driver can be intentional. Binding does not prove a driver is working.
- `get_module_states` counts states in /proc/modules (256 KiB).
  Built-in drivers are excluded. Loading and unloading may be transient.
- `get_usb_errors` counts kernel warnings or worse with USB and failure
  markers such as enumeration errors or timeouts. Counts are messages,
  not unique devices or incidents. No raw messages are returned.

Kernel log checks read up to 256 records from the oldest available
/dev/kmsg entry, nonblocking, 8192 bytes per read. Access is often
restricted. Empty samples and read failures return unavailable.
limit_reached means the sample may omit later messages. Text matching
can miss events and produce false positives. Zero matches cannot rule
out a problem.

- `get_firmware_warnings` uses the same kernel log sample limits to
  count possible firmware load failures. A later fallback may succeed.
- `get_drm_activation` checks DRM connector status and enabled attributes
  (32 bytes each). Connected but disabled may reflect a user choice.
  Enabled does not establish that an image is visible. Only standard
  numbered card connector names are counted.

These indicators cannot establish malware or hardware failure.

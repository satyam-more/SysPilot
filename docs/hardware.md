# Linux hardware diagnostics

From a checkout run `python -m backend.mcp_server.hardware get_pci_binding`
with Python 3.10+ or substitute another name below. The local CLI needs
only the standard library. The system agent takes an empty JSON object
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

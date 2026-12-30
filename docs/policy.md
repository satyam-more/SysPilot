# Linux security policy indicators

From the extracted Linux preview with Python 3.12, run `python -m backend.mcp_server.policy get_aslr_policy`
or substitute another name below. The local CLI uses only the standard library.
The separate development agent calls take an empty JSON object. That agent is not included in the minimal preview. Policy modes can disclose security settings; keep actual output private. A configured development agent can forward them to a provider and incur charges.

Each call reads one fixed kernel setting on trusted Linux mounts, at most
128 bytes plus one overflow byte. Results contain only a status and, on
success, an enumerated mode. No kernel response time guarantee. Container
views can reflect host settings or omit them. No settings are changed.

Exit 0 means a recognized mode. Exit 1 means permission_denied, unavailable
or invalid_or_oversized. Missing or inaccessible data never implies a disabled
policy. Exit 2 indicates invalid usage. These checks do not establish
overall safety, compliance or malware status.

- `get_aslr_policy` — Reports the system address randomization default. Individual programs may differ. Modes include `disabled`, `partial`, `includes_heap`.
- `get_lockdown_policy` — Requires the standard three-mode securityfs format. This does not verify Secure Boot. Modes include `none`, `integrity`, `confidentiality`.
- `get_selinux_policy` — Covers the global SELinux mode only. Individual domains can differ. Other security modules are outside scope. Modes include `permissive`, `enforcing`.
- `get_yama_policy` — Reports Yama restrictions on debugger attachment. Other permission checks still apply. Modes include `classic`, `restricted`, `admin_only`, `no_attach`.
- `get_unprivileged_bpf_policy` — Reports this setting only. Other controls can restrict access. No BPF program is loaded. Modes include `allowed_by_setting`, `disabled_until_reboot`, `disabled_reversible`.

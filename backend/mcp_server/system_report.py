"""Bounded local display. Never include this report in planner messages."""
import math
import re

from backend.mcp_server.legacy_report import legacy
from backend.mcp_server import cpu_mitigation

# Generic fields are closed. Process labels have their own opt-in validation below.
FIELDS = frozenset("""
cpu memory swap disk summary some full avg10 avg60 avg300 nr_periods nr_throttled throttled_usec
procs_running procs_blocked allocated allocated_records available available_mb backlog_drops
bandwidth_limited bound capture_entries caution connected_disabled connected_enabled cores count
cpu_percent critical ctxt current_bytes current_mhz current_tasks defaults delay_seconds device_rows
devices disabled disabled_by_default disconnected effective_cpus events_per_instance failed
failed_attempts free free_gb free_records governor gpu_usage_percent hard_blocked high_bytes
hottest_c in_use instances_per_user iops_limited issue_count limit limit_reached literal_entries
live loaded loading logical_cores loopback maps_missing_members marker_present max_bytes max_events
max_mhz max_tasks mean_read_ms mean_write_ms memory_mb min_mhz mode negative no_driver_reported
on_ac_power online oom_kills options packets_recv packets_sent pcm_entries per_app_available percent
period_us physical_cores playback_entries plugged_in present process_count processed pswpin pswpout
queue_wait_ns quota_us read_count read_mb read_only received_mb records_scanned reserved_events
retransmitted_segments runtime_us safe selected sent_mb slot_maps soft_blocked steal_ticks success
swap_percent swap_used_mb swapping_heavily threshold_seconds time_squeeze timeout_seconds timeslice_ms
timeslices total total_count total_gb total_mb total_ticks unknown unloading unsupported unused
up_nonreject updates_available uptime_days uptime_hours usage_percent used_gb used_mb used_percent
verdict watchdog_switch watches_per_user workingset_activate_file workingset_refault_file write_count
write_mb ListenDrops ListenOverflows RcvbufErrors ReasmFails ReasmOKs ReasmReqds SndbufErrors
TCPMemoryPressures TCPRcvQDrop matches mounts context_switches tasks_created file_refaults file_activations
listen_overflows listen_drops receive_buffer_errors send_buffer_errors fragments_received datagrams_reassembled
reassembly_failures memory_pressure_events receive_queue_drops committed_kib commit_limit_kib pages_in pages_out
reclaimable_kib unreclaimable_kib total_pages free_pages reserved_pages surplus_pages dirty_kib writeback_kib
up down lowerlayerdown dormant testing notpresent rx_errors rx_drops tx_errors tx_drops
""".split())
LISTS = frozenset("processes recent users matches drives fans gpus connections files issues usb monitors".split())
LABELS = frozenset("""disabled partial includes_heap none integrity confidentiality permissive enforcing
classic restricted admin_only no_attach allowed_by_setting disabled_until_reboot disabled_reversible
immediate delayed wait_indefinitely hot warm normal s2idle shallow deep
menu teo ladder haltpoll platform shutdown reboot suspend test_resume default powersupersave freeze standby mem disk performance powersave schedutil ondemand conservative userspace""".split())


PROCESS_FIELDS = {
    "list_running_processes": "processes",
    "get_top_cpu_processes": "processes",
    "get_memory_details": "top_consumers",
    "get_process_by_name": "matches",
    "analyze_safe_to_close": "processes",
}
DRIVERS = frozenset("amdgpu radeon nvidia nouveau i915 xe ast virtio-pci virtio_gpu vmwgfx qxl vboxvideo mgag200".split())
EMPTY = {
    ("get_cgroup_cpu_quota", "quota_us"): "unlimited CPU time at this level",
    ("get_cgroup_memory_limits", "high_bytes"): "no memory throttling threshold at this level",
    ("get_cgroup_memory_limits", "max_bytes"): "unlimited memory at this level",
    ("get_cgroup_task_limit", "max_tasks"): "unlimited tasks at this level",
    ("get_realtime_budget", "runtime_us"): "unlimited real-time runtime",
    ("get_usb_autosuspend", "delay_seconds"): "automatic suspend disabled by default",
    ("get_panic_reboot_policy", "delay_seconds"): "wait indefinitely before restarting",
    ("get_block_io_timing", "mean_read_ms"): "no completed reads",
    ("get_block_io_timing", "mean_write_ms"): "no completed writes",
}
FAILURES = {
    "permission_denied": "Measurement unavailable because access was denied.",
    "unavailable": "Measurement unavailable on this system.",
    "invalid_or_oversized": "Measurement unavailable because the sample was invalid or too large.",
}
EXPLAIN = {
    "get_network": "Active NetworkManager connections do not guarantee internet access.",
    "get_kernel_errors": "Warning and error lines in the last 15 matching kernel lines. Logs are withheld.",
    "get_package_updates": "Updates listed by the local APT cache. It may be stale.",
    "get_logged_in_users": "Visible login sessions. Account names are withheld.",
    "get_swap_info": "Swap space occupied. Occupancy alone cannot establish current swapping activity.",
    "get_zombie_processes": "Defunct processes observed in the sample.",
    "list_running_processes": "These processes are ranked within the returned sample. RAM measures resident memory.",
    "get_top_cpu_processes": "These processes had the highest sampled CPU use. A first reading can be zero.",
    "get_process_by_name": "These are name matches. A name alone cannot verify the program’s identity.",
    "get_memory_details": "These readings show RAM and swap use, with the largest sampled processes first.",
    "analyze_safe_to_close": "These categories are name-based estimates. Check each program before closing it.",
    "get_cpu_pressure": "These percentages show time tasks waited for CPU over 10, 60 and 300 seconds.",
    "get_memory_pressure": "These percentages show time tasks stalled for memory over 10, 60 and 300 seconds.",
    "get_io_pressure": "These percentages show time tasks stalled for storage I/O over 10, 60 and 300 seconds.",
    "get_cpu_idle_governor": "The idle governor chooses how deeply a CPU sleeps between tasks.",
    "get_cgroup_cpu_quota": "CPU time is shared across tasks each period. Parent limits may still apply.",
    "get_gpu": "The reported graphics driver identifies the binding. Update status is unknown.",
    "get_panic_reboot_policy": "This controls how long Linux waits to restart after a kernel panic.",
    "get_system_health": "These readings describe a single system snapshot.",
}


def _explicit(question):
    if re.search(r"\b(no|not|never|hide|omit|without|exclude|anonymous|anonymize|redact|avoid|dont|don['’]t)\b", question, re.I):
        return False
    return bool(re.search(
        r"\b(?:(?:show|list|include|display|give me) (?:the )?(?:process|app) names?"
        r"|(?:which|what) (?:running )?(?:process(?:es)?|apps?|programs?)"
        r"|name (?:the )?(?:process|app))\b", question, re.I))


def _safe_name(label):
    if type(label) is not str or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_+-]{0,23}", label):
        return "name withheld"
    if re.search(r"secret|password|token|private|api[-_]?key|bearer|^sk[-_]|^gh[pousr]_|^github_pat_|^xox[baprs]-|^AKIA|[0-9]{6}", label, re.I):
        return "name withheld"
    return label


def _number(value):
    return type(value) in (int, float) and 0 <= value < 2**65 and math.isfinite(value)


def _processes(items, question, cpu):
    ranked = []
    for item in items[:50]:
        if type(item) is not dict:
            continue
        ram, load = item.get("memory_mb"), item.get("cpu_percent")
        parts = []
        if _number(ram):
            parts.append(f"{ram} MiB of RAM")
        if _number(load):
            parts.append(f"{load}% CPU")
        if parts:
            metric = load if cpu else ram
            ranked.append((metric if _number(metric) else -1, item.get("name"), ", ".join(parts)))
    if not ranked:
        return []
    ranked.sort(key=lambda r: r[0], reverse=True)
    show = _explicit(question)
    rows = []
    for i, (_, label, usage) in enumerate(ranked[:8], 1):
        title = _safe_name(label) if show else "process"
        rows.append(f"{i}. {title} used {usage}")
    rows.append("High resource use or an unfamiliar name does not prove malware. Verify the program’s origin before acting.")
    return rows


def render(name, result, question, description):
    """Return local text and a separate availability bit for the planner."""
    if type(result) is not dict or "error" in result:
        raise ValueError
    if name == "get_cpu_mitigation_status":
        return cpu_mitigation.describe(result)
    status = result.get("status", "ok")
    if status in FAILURES:
        return description + " " + FAILURES[status], False
    if status != "ok" or result.get("available") is False:
        raise ValueError
    special = legacy(name, result, question, _safe_name)
    if special is not None:
        return special
    if name == "get_gpu" and not result.get("gpus"):
        return "Graphics driver information unavailable.", False
    if name == "get_temperatures_detail" and result.get("temperatures") == {}:
        return "Temperature readings unavailable.", False
    rows = []
    if name in PROCESS_FIELDS:
        items = result.get(PROCESS_FIELDS[name])
        if type(items) is list:
            cpu = name == "get_top_cpu_processes" or result.get("sorted_by") == "cpu"
            rows.extend(_processes(items, question, cpu))
    if name == "get_gpu" and type(result.get("gpus")) is list:
        for i, gpu in enumerate(result["gpus"][:8], 1):
            driver = gpu.get("driver") if type(gpu) is dict else None
            if type(driver) is not str or driver not in DRIVERS:
                driver = "unknown or unrecognized"
            rows.append(f"Graphics adapter {i} driver: {driver}")

    def visit(obj, prefix=""):
        if len(obj) > 64:
            raise ValueError
        for key, val in obj.items():
            if key in ("online", "swapping_heavily") or (key == "recent" and name == "get_kernel_errors"):
                continue
            if key in LISTS and type(val) is list:
                rows.append(f"{prefix}{key} returned: {len(val)}")
            elif key in FIELDS:
                label = prefix + key.replace("_", " ")
                if type(val) is dict and not prefix:
                    visit(val, key + ".")
                elif type(val) is bool:
                    rows.append(f"{label}: {'yes' if val else 'no'}")
                elif _number(val):
                    rows.append(f"{label}: {val}")
                elif type(val) is str and val in LABELS:
                    rows.append(f"{label}: {val.replace('_', ' ')}")
                elif val is None and (name, key) in EMPTY:
                    rows.append(f"{label}: {EMPTY[name, key]}")
    visit(result)
    if not rows:
        return "", False
    heading = EXPLAIN.get(name, description)
    return heading + "\n" + "\n".join("- " + r for r in rows[:24]), True

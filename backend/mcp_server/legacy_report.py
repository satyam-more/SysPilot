"""Local-only views for older collectors with nested or textual fields."""
from datetime import datetime
import math
import re

_DURATION = r"(?:[0-9]{1,3}min )?[0-9]{1,5}(?:\.[0-9]{1,6})?(?:ms|s)"
_PHASE = _DURATION + r" \((?:firmware|loader|kernel|initrd|userspace)\)"
_TOTAL = re.compile(r"Startup finished in " + _PHASE + r"(?: \+ " + _PHASE + r"){0,4} = (" + _DURATION + ")")
_UNIT = re.compile(r"(" + _DURATION + r") ([a-zA-Z0-9][a-zA-Z0-9_-]{0,23})\.service")
UNAVAILABLE = "This measurement is unavailable."


def _num(val, maximum=2**65):
    return type(val) in (float, int) and 0 <= val <= maximum and math.isfinite(val)


def _sample(obj, key, limit=8):
    items = obj.get(key)
    return items[:limit] if type(items) is list else []


def _boot(data, question, sanitize):
    rows = []
    raw = data.get("total")
    if type(raw) is str and len(raw) <= 256:
        total = _TOTAL.fullmatch(raw.strip())
        if total:
            rows.append("Total boot time: " + total[1])
    show = re.search(r"\b(show|list|include|display) (the )?service names\b", question, re.I)
    hide = re.search(r"\b(not|never|hide|omit|without|exclude|no|don['’]?t|redact|avoid)\b", question, re.I)
    for line in _sample(data, "slowest_services"):
        if type(line) is not str or len(line) > 80:
            continue
        match = _UNIT.fullmatch(line.strip())
        if match:
            label = "Service"
            if show and not hide and sanitize(match[2]) == match[2]:
                label = match[2] + ".service"
            rows.append(f"{label} activation: {match[1]}")
    return rows


def _radios(data):
    rows = []
    for key, label in (("bluetooth_on", "Bluetooth"), ("wifi_on", "Wi-Fi")):
        state = data.get(key)
        if type(state) is bool:
            rows.append(f"{label} unblocked: {'yes' if state else 'no'}")
    return rows


def _battery(data):
    if data.get("present") is not True:
        return []
    rows = []
    for key, label, unit in (
        ("percent", "Charge", "%"), ("health_percent", "Health relative to design", "%"),
        ("capacity_wh", "Full capacity", " Wh"), ("design_capacity_wh", "Design capacity", " Wh"),
        ("time_left_hours", "Estimated runtime", " hours"),
    ):
        value = data.get(key)
        if _num(value, 100 if key == "percent" else 10000):
            rows.append(f"{label}: {value}{unit}")
    if type(data.get("plugged_in")) is bool:
        rows.append("Plugged in: " + ("yes" if data["plugged_in"] else "no"))
    if rows and not _num(data.get("health_percent"), 10000):
        rows.append("Battery health unavailable")
    return rows


def _power(data):
    rows = []
    if type(data.get("on_ac_power")) is bool:
        rows.append("AC power: " + ("yes" if data["on_ac_power"] else "no"))
    watts = data.get("power_draw_watts")
    if _num(watts, 10000):
        rows.append(f"Reported battery power: {watts} W")
    elif rows:
        rows.append("Power draw unavailable")
    return rows


def _ports(data):
    ports = sorted({item["port"] for item in _sample(data, "listening_ports", 128)
                    if type(item) is dict and type(item.get("port")) is int and 1 <= item["port"] <= 65535})
    if ports:
        return ["Listening TCP ports (up to 16 shown): " + ", ".join(map(str, ports[:16]))]
    return ["No visible listening TCP ports."] if data.get("listening_ports") == [] else []


def _inventory(data):
    rows = []
    for key in ("systemd_system", "systemd_user", "autostart", "usb", "inputs", "monitors"):
        entries = data.get(key)
        if type(entries) is list and entries:
            rows.append(f"{key.replace('_', ' ')} entries observed: {len(entries)}")
    return rows


def _issues(data):
    sample = _sample(data, "issues", 64)
    categories = [item.get("category") for item in sample if type(item) is dict]
    return [f"{kind} findings: {categories.count(kind)}" for kind in ("service", "log", "memory", "disk")
            if kind in categories]


def _fans(data):
    rows = []
    for raw in _sample(data, "fans"):
        if type(raw) is str and len(raw) <= 160:
            match = re.fullmatch(r"[^:\n]{1,40}:\s*([0-9]{1,6}) RPM(?:\s+.*)?", raw)
            if match:
                rows.append(f"Fan speed: {int(match[1])} RPM")
    return rows


def _drives(data):
    rows = []
    for i, drive in enumerate(_sample(data, "drives"), 1):
        if type(drive) is not dict:
            continue
        pct, free, size = drive.get("percent"), drive.get("free_gb"), drive.get("size")
        if _num(pct, 100) and _num(free):
            rows.append(f"Mount {i}: {pct}% used, {free} GiB free")
        elif type(size) is str and re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?[KMGTPE]", size):
            rows.append(f"Disk {i} reported size: {size}")
    return rows


def _os(data):
    rows = []
    if data.get("architecture") in ("x86_64", "i686", "aarch64", "armv7l", "riscv64", "ppc64le"):
        rows.append("Architecture: " + data["architecture"])
    kernel = data.get("kernel")
    if type(kernel) is str and len(kernel) <= 128:
        match = re.match(r"([0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,4})?)(?:-|$)", kernel)
        if match:
            rows.append("Kernel version: " + match[1])
    return rows


def _bios(data):
    date = data.get("bios_date")
    if type(date) is str and len(date) == 10:
        try:
            return [f"Firmware release year: {datetime.strptime(date, '%m/%d/%Y').year}"]
        except ValueError:
            pass
    return []


def _recent(data):
    actions = [item.get("action") for item in _sample(data, "recent", 12) if type(item) is dict]
    return [f"{key} records: {actions.count(key)}" for key in ("install", "upgrade") if key in actions]


def _gpu_load(data):
    return [f"GPU {i} load: {val}%" for i, val in enumerate(_sample(data, "gpu_usage_percent"), 1)
            if _num(val, 100)]


VIEWS = {
    "get_battery": ("Battery capacity and charge are separate readings.", _battery),
    "get_power_info": ("Battery draw can differ from total wall power.", _power),
    "get_connectivity": ("Radio switches show blocking, not a connection to another device.", _radios),
    "get_open_ports": ("Listening locally does not establish external reachability.", _ports),
    "list_startup_apps": ("Startup entries observed. Some sources may be inaccessible.", _inventory),
    "get_peripherals": ("Visible device groups. Some sources may be inaccessible.", _inventory),
    "check_system_issues": ("Findings from available checks only. Missing checks can hide issues.", _issues),
    "get_fan_speed": ("Reported fan rotation speeds.", _fans),
    "get_mounted_drives": ("Space on visible mounted filesystems.", _drives),
    "get_disk_health": ("SMART health unavailable. Only disk sizes are shown.", _drives),
    "get_os_info": ("Local platform details with identifiers withheld.", _os),
    "get_bios_info": ("Firmware identifiers are withheld.", _bios),
    "get_recent_installs": ("Recent package log sample, up to 12 entries.", _recent),
    "get_gpu_usage": ("Sampled graphics load, without application attribution.", _gpu_load),
}


def legacy(name, data, question, sanitize):
    if name == "get_boot_time_analysis":
        heading = "Services can start in parallel. Their times need not add up to boot time."
        rows = _boot(data, question, sanitize)
    elif name in VIEWS:
        heading, view = VIEWS[name]
        rows = view(data)
    else:
        return None
    if not rows:
        return UNAVAILABLE, False
    return heading + "\n" + "\n".join("- " + row for row in rows), True

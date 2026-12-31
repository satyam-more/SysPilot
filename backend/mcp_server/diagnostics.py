"""
System diagnostics — read-only inspection of the machine's health.

Pure functions that gather real system data via psutil and standard Linux
tools (systemctl, journalctl, sensors). Nothing here modifies the system.
Each returns a JSON-serialisable dict for MCP tools to hand back to the client.
"""

from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path
from itertools import islice
import subprocess
from datetime import datetime, timezone

from backend.mcp_server import checked_read
from backend.mcp_server.cpu_mitigation import get_cpu_mitigation_status as get_cpu_mitigation_status

logger = logging.getLogger(__name__)


class _Metrics:
    """Keep the catalogue and pure kernel readers independent of psutil startup."""
    def __getattr__(self, name):
        import psutil
        return getattr(psutil, name)


psutil = _Metrics()


def _run(key) -> str:
    """Read only known local utilities with bounded capture and a clean environment."""
    value = checked_read.read(key) or ""
    if key == "power":
        return next((line for line in value.splitlines() if "/battery_" in line), "")
    return value


def _small(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(4097)
            return raw.decode("utf-8") if len(raw) <= 4096 else ""
    except (OSError, UnicodeError):
        return ""


def _attributes(group, pattern, attribute):
    try:
        for entry in islice((Path("/sys/class") / group).iterdir(), 256):
            if re.fullmatch(pattern, entry.name):
                yield _small(entry / attribute).strip()
    except OSError:
        return


# ---------------------------------------------------------------------------
# System health
# ---------------------------------------------------------------------------

def get_system_health() -> dict:
    """CPU, memory, disk, swap, uptime, and temperature snapshot."""
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()
    disk = psutil.disk_usage("/")
    disks = _get_disks()

    boot = datetime.fromtimestamp(psutil.boot_time(), tz=timezone.utc)
    uptime_seconds = (datetime.now(timezone.utc) - boot).total_seconds()

    health = {
        "cpu": {
            "percent": psutil.cpu_percent(interval=0.5),
            "cores": psutil.cpu_count(logical=True),
            "load_avg": list(psutil.getloadavg()),
        },
        "memory": {
            "total_mb": round(vm.total / 1024 / 1024),
            "used_mb": round(vm.used / 1024 / 1024),
            "available_mb": round(vm.available / 1024 / 1024),
            "percent": vm.percent,
        },
        "swap": {
            "total_mb": round(sm.total / 1024 / 1024),
            "used_mb": round(sm.used / 1024 / 1024),
            "percent": sm.percent,
        },
        "disk": {
            "total_gb": round(disk.total / 1024 / 1024 / 1024, 1),
            "used_gb": round(disk.used / 1024 / 1024 / 1024, 1),
            "free_gb": round(disk.free / 1024 / 1024 / 1024, 1),
            "percent": disk.percent,
        },
        "disks": disks,
        "uptime_hours": round(uptime_seconds / 3600, 1),
        "temperatures": _get_temperatures(),
    }
    return health


def _get_disks() -> list[dict]:
    """Sample recognized local filesystem types, skipping network mount types."""
    local_types = {"ext2", "ext3", "ext4", "xfs", "btrfs", "vfat", "exfat",
                   "ntfs", "ntfs3", "f2fs", "zfs"}
    disks: list[dict] = []
    seen: set[str] = set()
    for part in islice(psutil.disk_partitions(all=False), 256):
        if part.fstype not in local_types:
            continue
        if part.device in seen:
            continue
        seen.add(part.device)
        try:
            u = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        disks.append({
            "mount": part.mountpoint,
            "device": part.device,
            "fstype": part.fstype,
            "total_gb": round(u.total / 1024 / 1024 / 1024, 1),
            "used_gb": round(u.used / 1024 / 1024 / 1024, 1),
            "free_gb": round(u.free / 1024 / 1024 / 1024, 1),
            "percent": u.percent,
        })
    return disks


def _get_temperatures() -> dict:
    """Best-effort CPU/GPU temperatures via psutil, fallback to empty."""
    temps: dict[str, float] = {}
    try:
        readings = psutil.sensors_temperatures()
        for chip, entries in readings.items():
            for e in entries:
                if e.current:
                    label = e.label or chip
                    temps[label] = round(e.current, 1)
    except (AttributeError, OSError):
        pass
    return temps


# ---------------------------------------------------------------------------
# Running processes
# ---------------------------------------------------------------------------

def list_running_processes(limit: int = 15, sort_by: str = "memory") -> dict:
    """
    Top processes by memory or cpu. sort_by: 'memory' | 'cpu'.
    Returns name, pid, cpu%, memory_mb for each.
    """
    procs = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
        try:
            info = p.info
            mem_mb = round(info["memory_info"].rss / 1024 / 1024, 1) if info.get("memory_info") else 0.0
            procs.append({
                "pid": info["pid"],
                "name": info.get("name") or "unknown",
                "cpu_percent": info.get("cpu_percent") or 0.0,
                "memory_mb": mem_mb,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    key = "memory_mb" if sort_by == "memory" else "cpu_percent"
    procs.sort(key=lambda x: x[key], reverse=True)
    return {"processes": procs[:limit], "total_count": len(procs), "sorted_by": sort_by}


# ---------------------------------------------------------------------------
# Startup / autostart applications
# ---------------------------------------------------------------------------

def list_startup_apps() -> dict:
    """
    Enabled systemd services (system + user) and desktop autostart entries.
    These are the things that run at boot/login and can slow startup.
    """
    result: dict = {"systemd_system": [], "systemd_user": [], "autostart": []}

    # Enabled system services.
    out = _run("services")
    for line in out.splitlines():
        parts = line.split()
        if parts:
            result["systemd_system"].append(parts[0])

    # Enabled user services.
    out = _run("user_services")
    for line in out.splitlines():
        parts = line.split()
        if parts:
            result["systemd_user"].append(parts[0])

    # Desktop autostart entries (XDG).
    autostart_dirs = [
        Path.home() / ".config" / "autostart",
        Path("/etc/xdg/autostart"),
    ]
    for d in autostart_dirs:
        if d.is_dir():
            for f in islice(d.glob("*.desktop"), 256):
                result["autostart"].append(f.name)

    result["counts"] = {
        "systemd_system": len(result["systemd_system"]),
        "systemd_user": len(result["systemd_user"]),
        "autostart": len(result["autostart"]),
    }
    return result


# ---------------------------------------------------------------------------
# System issues
# ---------------------------------------------------------------------------

def check_system_issues() -> dict:
    """
    Detect common problems: failed systemd units, recent high-priority errors
    in the journal, low disk space, and high memory/swap pressure.
    """
    issues: list[dict] = []

    # Failed systemd units.
    out = _run("failed")
    failed_units = [line.split()[0] for line in out.splitlines() if line.strip()]
    for unit in failed_units:
        issues.append({
            "severity": "high",
            "category": "service",
            "summary": f"Failed service: {unit}",
            "detail": unit,
        })

    # Recent error-level journal messages (last boot, priority err+).
    if shutil.which("/usr/bin/journalctl"):
        out = _run("journal")
        err_lines = [ln for ln in out.splitlines() if ln.strip()]
        # Summarise, don't flood — report count + a few samples.
        if err_lines:
            issues.append({
                "severity": "medium",
                "category": "log",
                "summary": f"{len(err_lines)} recent error-level log entries this boot",
                "detail": err_lines[:5],
            })

    # Resource pressure.
    vm = psutil.virtual_memory()
    if vm.percent > 90:
        issues.append({
            "severity": "high",
            "category": "memory",
            "summary": f"Memory usage is very high ({vm.percent}%)",
            "detail": "The system may become slow or start swapping heavily.",
        })

    for d in _get_disks():
        if d["percent"] > 90:
            issues.append({
                "severity": "high",
                "category": "disk",
                "summary": f"{d['mount']} is almost full ({d['percent']}% used)",
                "detail": f"Only {d['free_gb']} GB free on {d['mount']}.",
            })

    sm = psutil.swap_memory()
    if sm.percent > 80:
        issues.append({
            "severity": "medium",
            "category": "memory",
            "summary": f"Swap usage is high ({sm.percent}%)",
            "detail": "Heavy swapping slows the system; consider closing apps.",
        })

    return {
        "issue_count": len(issues),
        "issues": issues,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# Safe-to-close analysis
# ---------------------------------------------------------------------------

# Processes that must never be killed — doing so crashes the session or OS.
_CRITICAL_PROCESSES = {
    "systemd", "init", "kthreadd", "dbus-daemon", "dbus-broker",
    "gnome-shell", "gnome-session-binary", "Xorg", "Xwayland", "wayland",
    "gdm", "gdm-session-worker", "pipewire", "wireplumber", "pulseaudio",
    "NetworkManager", "systemd-logind", "systemd-journald", "polkitd",
    "kwin_wayland", "plasmashell", "mutter", "sddm",
}

# User-facing apps that are generally safe to close (data-loss risk only if
# unsaved work). Anything not critical and not a kernel thread falls here.
_KNOWN_SAFE_APPS = {
    "chrome", "firefox", "code", "kiro", "slack", "discord", "spotify",
    "telegram-desktop", "thunderbird", "libreoffice", "obsidian", "vlc",
}


def analyze_safe_to_close(limit: int = 20) -> dict:
    """
    Classify top running processes by how safe they are to close:
      - 'safe'     : user apps; closing only risks unsaved work
      - 'caution'  : unknown/background; may belong to something you need
      - 'critical' : system/session processes; closing can crash the OS/session
    """
    procs = list_running_processes(limit=limit, sort_by="memory")["processes"]
    classified = []
    for p in procs:
        name = (p["name"] or "").lower()
        if name in _CRITICAL_PROCESSES or name.startswith("systemd"):
            level, reason = "critical", "System/session process — closing may crash your desktop or OS."
        elif name in _KNOWN_SAFE_APPS:
            level, reason = "safe", "User application — safe to close; save your work first."
        elif name.startswith("[") or name in ("kthreadd", "ksoftirqd", "migration"):
            level, reason = "critical", "Kernel thread — cannot and must not be closed."
        else:
            level, reason = "caution", "Background/unknown process — verify what it belongs to before closing."
        classified.append({**p, "safety": level, "reason": reason})

    summary = {
        "safe": sum(1 for c in classified if c["safety"] == "safe"),
        "caution": sum(1 for c in classified if c["safety"] == "caution"),
        "critical": sum(1 for c in classified if c["safety"] == "critical"),
    }
    return {"processes": classified, "summary": summary}


# ---------------------------------------------------------------------------
# Battery
# ---------------------------------------------------------------------------

def get_battery() -> dict:
    """
    Battery status and health. Uses psutil for charge/plugged, and upower
    (read-only) for design vs full capacity so we can estimate wear/health.
    Returns {"present": False} on desktops with no battery.
    """
    result: dict = {"present": False}

    try:
        batt = psutil.sensors_battery()
    except (AttributeError, OSError):
        batt = None

    if batt is not None:
        result.update({
            "present": True,
            "percent": round(batt.percent, 1),
            "plugged_in": batt.power_plugged,
        })
        if batt.secsleft is not None and batt.secsleft >= 0 and not batt.power_plugged:
            result["time_left_hours"] = round(batt.secsleft / 3600, 1)

    # upower for capacity/health (energy-full vs energy-full-design).
    dev = _run("power").strip()
    if dev:
        info = _run(("battery", dev))
        parsed = {}
        for line in info.splitlines():
            if ":" in line:
                k, _, v = line.strip().partition(":")
                parsed[k.strip()] = v.strip()
        result["present"] = True
        if "state" in parsed:
            result["state"] = parsed["state"]
        if "vendor" in parsed:
            result["vendor"] = parsed["vendor"]
        # Health = full capacity / design capacity.
        try:
            full = float(parsed.get("energy-full", "").split()[0])
            design = float(parsed.get("energy-full-design", "0").split()[0])
            if design > 0:
                result["health_percent"] = round(full / design * 100, 1)
                result["capacity_wh"] = round(full, 1)
                result["design_capacity_wh"] = round(design, 1)
        except (ValueError, IndexError):
            pass
        if "capacity" in parsed:
            result["reported_capacity"] = parsed["capacity"]

    return result


# ---------------------------------------------------------------------------
# Connectivity (bluetooth / wifi radios)
# ---------------------------------------------------------------------------

def get_connectivity() -> dict:
    return checked_read.radios()


def get_gpu() -> dict:
    """
    Graphics card(s) info via lspci + the kernel driver in use. Read-only.
    Use for 'check my gpu / graphics card' questions.
    """
    gpus: list[dict] = []
    out = _run("pci")
    block: dict = {}
    for line in out.splitlines():
        low = line.lower()
        if re.match(r"^[0-9a-f:.]+ (vga compatible|3d|display) controller:", low):
            if block:
                gpus.append(block)
            name = line.split(":", 2)[-1].strip() if ":" in line else line.strip()
            block = {"name": name, "driver": None}
        elif line and not line[0].isspace():
            if block:
                gpus.append(block)
            block = {}
        elif block and low.strip().startswith("kernel driver in use:"):
            block["driver"] = line.split(":", 1)[-1].strip()
    if block:
        gpus.append(block)

    # VRAM for AMD GPUs (sysfs). Best-effort; not all GPUs expose it.
    vram = []
    vout = " ".join(_attributes("drm", r"card[0-9]+", "device/mem_info_vram_total"))
    for v in vout.split():
        try:
            vram.append(round(int(v) / 1024 / 1024 / 1024, 1))
        except ValueError:
            pass
    if vram:
        for i, g in enumerate(gpus):
            if i < len(vram):
                g["vram_gb"] = vram[i]
    return {"gpus": gpus, "count": len(gpus)}


# ---------------------------------------------------------------------------
# Extra quick diagnostics
# ---------------------------------------------------------------------------

def get_network() -> dict:
    """Local NetworkManager connection state."""
    result: dict = {"online": False, "connections": [], "ip": None}
    # Active NetworkManager connections.
    out = checked_read.read("connections")
    if out is None:
        return {"status": "unavailable"}
    for line in out.splitlines():
        if line.strip():
            parts = line.split(":")
            if len(parts) < 3:
                return {"status": "invalid_or_oversized"}
            result["connections"].append({"name": parts[0], "type": parts[1]})
    result["online"] = bool(result["connections"])
    return result


def get_cpu_info() -> dict:
    """CPU cores, and current per-core/overall usage."""
    return {
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "usage_percent": psutil.cpu_percent(interval=0.5),
        "per_core_percent": psutil.cpu_percent(interval=0.3, percpu=True),
        "load_avg": list(psutil.getloadavg()),
    }


def get_memory_details() -> dict:
    """Detailed RAM + swap breakdown and top memory consumers."""
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()
    top = list_running_processes(limit=5, sort_by="memory")["processes"]
    return {
        "total_mb": round(vm.total / 1024 / 1024),
        "used_mb": round(vm.used / 1024 / 1024),
        "available_mb": round(vm.available / 1024 / 1024),
        "percent": vm.percent,
        "swap_used_mb": round(sm.used / 1024 / 1024),
        "swap_percent": sm.percent,
        "top_consumers": top,
    }


def get_temperatures_detail() -> dict:
    """All temperature sensor readings with a simple hot/ok verdict."""
    temps = _get_temperatures()
    if not temps:
        return {"status": "unavailable"}
    hottest = max(temps.values())
    verdict = "hot" if hottest >= 85 else ("warm" if hottest >= 70 else "normal")
    return {"temperatures": temps, "hottest_c": hottest, "verdict": verdict}


def get_uptime() -> dict:
    """How long the system has been running since last boot."""
    boot = datetime.fromtimestamp(psutil.boot_time(), tz=timezone.utc)
    secs = (datetime.now(timezone.utc) - boot).total_seconds()
    return {
        "boot_time": boot.isoformat(),
        "uptime_hours": round(secs / 3600, 1),
        "uptime_days": round(secs / 86400, 2),
    }


def get_logged_in_users() -> dict:
    """Currently logged-in users and their sessions."""
    users = []
    for u in psutil.users():
        users.append({
            "name": u.name,
            "terminal": u.terminal,
            "started": datetime.fromtimestamp(u.started, tz=timezone.utc).isoformat(),
        })
    return {"users": users, "count": len(users)}


def get_large_files(path: str = "~", limit: int = 10) -> dict:
    """Recursive scanning is disabled until separately consented."""
    return {"status": "unavailable", "message": "File scanning is disabled."}


def get_peripherals() -> dict:
    """Connected peripherals: USB devices, input devices, and monitors. Read-only."""
    result: dict = {"usb": [], "inputs": [], "monitors": []}
    # USB devices.
    for line in _run("usb").splitlines():
        if "ID " in line:
            name = line.split("ID ", 1)[-1].strip()
            name = name.split(" ", 1)[-1] if " " in name else name
            if name and "root hub" not in name.lower():
                result["usb"].append(name)
    # Input devices (keyboard/mouse) from /proc/bus/input/devices.
    names = _small(Path("/proc/bus/input/devices"))
    for line in names.splitlines():
        if not line.startswith("N: Name="):
            continue
        n = line.split("=", 1)[-1].strip().strip('"')
        low = n.lower()
        if any(k in low for k in ("keyboard", "mouse", "touchpad", "trackpad")):
            result["inputs"].append(n)
    # Connected monitors via DRM.
    result["monitors"] = [True for value in _attributes("drm", r"card[0-9]+-[A-Za-z0-9_-]+", "status")
                          if value == "connected"]
    result["counts"] = {k: len(v) for k, v in result.items() if isinstance(v, list)}
    return result


# ---------------------------------------------------------------------------
# Batch: more read-only diagnostics
# ---------------------------------------------------------------------------

def get_os_info() -> dict:
    """Kernel version and architecture."""
    import platform
    return {"kernel": platform.release(), "architecture": platform.machine()}


def get_disk_io() -> dict:
    """Disk read/write totals since boot."""
    io = psutil.disk_io_counters()
    if not io:
        return {"available": False}
    return {
        "available": True,
        "read_mb": round(io.read_bytes / 1024 / 1024, 1),
        "write_mb": round(io.write_bytes / 1024 / 1024, 1),
        "read_count": io.read_count,
        "write_count": io.write_count,
    }


def get_network_traffic() -> dict:
    """Total network data sent/received since boot."""
    io = psutil.net_io_counters()
    return {
        "sent_mb": round(io.bytes_sent / 1024 / 1024, 1),
        "received_mb": round(io.bytes_recv / 1024 / 1024, 1),
        "packets_sent": io.packets_sent,
        "packets_recv": io.packets_recv,
    }


def get_top_cpu_processes(limit: int = 10) -> dict:
    """Processes using the most CPU right now."""
    return list_running_processes(limit=limit, sort_by="cpu")


def get_package_updates() -> dict:
    return checked_read.updates()


def get_kernel_errors() -> dict:
    return checked_read.warnings()


def get_fan_speed() -> dict:
    """Fan speeds from sensors, if available."""
    out = _run("fans")
    fans = [ln.strip() for ln in out.splitlines() if "fan" in ln.lower()]
    return {"fans": fans, "count": len(fans)}


def get_mounted_drives() -> dict:
    """All mounted drives/partitions with usage (same as disks in health)."""
    return {"drives": _get_disks()}


def get_swap_info() -> dict:
    """Swap (virtual memory) usage and whether the system is swapping heavily."""
    sm = psutil.swap_memory()
    return {
        "total_mb": round(sm.total / 1024 / 1024),
        "used_mb": round(sm.used / 1024 / 1024),
        "percent": sm.percent,
        "swapping_heavily": sm.percent > 50,
    }


def get_process_by_name(name: str) -> dict:
    """Find running processes whose name matches a search term."""
    matches = []
    term = (name or "").lower()
    for p in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
        try:
            nm = (p.info.get("name") or "").lower()
            if term and term in nm:
                mem = p.info["memory_info"].rss / 1024 / 1024 if p.info.get("memory_info") else 0
                matches.append({"pid": p.info["pid"], "name": p.info["name"], "memory_mb": round(mem, 1)})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {"matches": matches, "count": len(matches)}


# ---------------------------------------------------------------------------
# Batch 3: more read-only diagnostics
# ---------------------------------------------------------------------------

def get_gpu_usage() -> dict:
    """Overall GPU usage % (AMD sysfs). Per-app breakdown isn't available on Linux without root tools."""
    usage = []
    out = " ".join(_attributes("drm", r"card[0-9]+", "device/gpu_busy_percent"))
    for v in out.split():
        try:
            usage.append(int(v))
        except ValueError:
            pass
    return {"gpu_usage_percent": usage, "per_app_available": False,
            "note": "Overall GPU load only; per-application GPU usage isn't exposed on this system."}


def get_bios_info() -> dict:
    """Motherboard/BIOS vendor, version, and date (dmidecode may need root; falls back to sysfs)."""
    def rd(p):
        return _small(Path(p)).strip()
    return {
        "bios_vendor": rd("/sys/class/dmi/id/bios_vendor"),
        "bios_version": rd("/sys/class/dmi/id/bios_version"),
        "bios_date": rd("/sys/class/dmi/id/bios_date"),
        "board_name": rd("/sys/class/dmi/id/board_name"),
        "product_name": rd("/sys/class/dmi/id/product_name"),
    }


def get_power_info() -> dict:
    """Power/AC adapter state and current power draw if available."""
    batt = None
    try:
        batt = psutil.sensors_battery()
    except (AttributeError, OSError):
        pass
    result = {"on_ac_power": batt.power_plugged if batt else None}
    draw = " ".join(_attributes("power_supply", r"BAT[0-9]+", "power_now")).strip()
    if draw:
        try:
            result["power_draw_watts"] = round(int(draw.split()[0]) / 1_000_000, 1)
        except (ValueError, IndexError):
            pass
    return result


def get_cpu_frequency() -> dict:
    """Current, min, and max CPU clock speeds."""
    try:
        f = psutil.cpu_freq()
    except (NotImplementedError, OSError):
        f = None
    if not f:
        return {"available": False}
    return {"available": True, "current_mhz": round(f.current), "min_mhz": round(f.min), "max_mhz": round(f.max)}


def get_open_ports() -> dict:
    """Network ports your computer is listening on (what's accepting connections)."""
    ports = []
    for c in psutil.net_connections(kind="inet"):
        if c.status == "LISTEN" and c.laddr:
            ports.append({"port": c.laddr.port, "pid": c.pid})
    # Dedup by port.
    seen = {}
    for p in ports:
        seen[p["port"]] = p
    return {"listening_ports": sorted(seen.values(), key=lambda x: x["port"]), "count": len(seen)}


def get_zombie_processes() -> dict:
    """Count of zombie/defunct processes (usually harmless but can indicate a stuck app)."""
    zombies = []
    for p in psutil.process_iter(["pid", "name", "status"]):
        try:
            if p.info["status"] == psutil.STATUS_ZOMBIE:
                zombies.append({"pid": p.info["pid"], "name": p.info["name"]})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {"zombies": zombies, "count": len(zombies)}


def get_disk_health() -> dict:
    """Device inventory only. Does not perform SMART queries."""
    out = _run("drives")
    drives = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == "disk":
            drives.append({"device": parts[0], "size": parts[1] if len(parts) > 1 else ""})
    return {"drives": drives, "note": "Deep SMART health needs admin rights; use a fix guide to check manually."}


def get_boot_time_analysis() -> dict:
    """What took longest during the last boot (systemd-analyze blame, top 8)."""
    total = _run("boot").partition("\n")[0].strip()
    blame = _run("blame")
    items = [ln.strip() for ln in blame.splitlines()[:8] if ln.strip()]
    return {"total": total, "slowest_services": items}


def get_recent_installs() -> dict:
    """Recently installed/upgraded packages (from dpkg log)."""
    try:
        with Path("/var/log/dpkg.log").open("rb") as stream:
            stream.seek(max(0, stream.seek(0, 2) - 65536))
            out = stream.read(65536).decode("utf-8", "replace")
    except OSError:
        return {"status": "unavailable"}
    items = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2] in {"install", "upgrade"}:
            items.append({"date": parts[0], "action": parts[2], "package": parts[3]})
    return {"recent": items[-12:], "count": min(12, len(items))}


def get_app_count() -> dict:
    """How many apps/processes are currently running."""
    return {"process_count": len(psutil.pids())}

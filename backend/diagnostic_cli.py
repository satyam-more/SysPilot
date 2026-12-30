"""Local-only release adapter. No HTTP, MCP registration or provider imports."""

import math
import re
import subprocess
import sys
import time

import psutil

# Fixed executable paths, arguments and environment. Never evaluate shell text.
_UTILITIES = {
    "gpu": ("/usr/bin/lspci", "-k"),
    "kernel": ("/usr/bin/dmesg", "--level=err,warn"),
}


def _read(kind):
    result = subprocess.run(
        _UTILITIES[kind], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env={"LC_ALL": "C"}, timeout=4,
        check=True, shell=False,
    )
    if len(result.stdout) > 4 * 1024 * 1024:
        raise ValueError
    lines = result.stdout.decode("utf-8", errors="replace").splitlines()
    if kind == "kernel":
        return "\n".join(lines[-15:])
    # Keep only display controllers and their active driver lines.
    selected = []
    display = False
    for line in lines:
        if line and not line[0].isspace():
            display = bool(re.match(
                r"^(?:[0-9a-f]{4}:)?[0-9a-f]{2}:[0-9a-f]{2}\.\d "
                r"(?:VGA compatible controller|3D controller|Display controller):", line, re.I
            ))
            if display:
                selected.append(line)
        elif display and line.strip().startswith("Kernel driver in use:"):
            selected.append(line)
    return "\n".join(selected)


# Extracted from backend/mcp_server/diagnostics.py at 93b404d.
# Use fixed utility adapters above and omit the unrelated VRAM probe.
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


def get_gpu() -> dict:
    """
    Graphics card(s) info via lspci + the kernel driver in use. Read-only.
    Use for 'check my gpu / graphics card' questions.
    """
    gpus: list[dict] = []
    out = _read("gpu")
    block: dict = {}
    for line in out.splitlines():
        low = line.lower()
        if "vga" in low or "3d" in low or "display" in low:
            if block:
                gpus.append(block)
            name = line.split(":", 2)[-1].strip() if ":" in line else line.strip()
            block = {"name": name, "driver": None}
        elif "kernel driver in use" in low:
            block["driver"] = line.split(":", 1)[-1].strip()
    if block:
        gpus.append(block)

    return {"gpus": gpus, "count": len(gpus)}


def get_kernel_errors() -> dict:
    """Recent kernel errors/warnings from dmesg (read-only)."""
    out = _read("kernel")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    return {"count": len(lines), "recent": lines[-10:]}


_DRIVERS = frozenset("amdgpu radeon nouveau nvidia i915 xe virtio-pci vmwgfx ast mgag200 bochs-drm".split())
_USAGE = "Usage: python -m backend.diagnostic_cli {ram|cpu|gpu|kernel}"


def _summary(kind):
    if kind == "kernel":
        count = get_kernel_errors()["count"]
        return f"Kernel warning/error lines in the last 15 matching lines: {count}"
    if kind == "gpu":
        cards = get_gpu()["gpus"][:4]
        labels = [c["driver"] if c["driver"] in _DRIVERS else "unknown" for c in cards]
        if not labels or all(label == "unknown" for label in labels):
            raise ValueError
        return "Graphics drivers: " + ", ".join(labels)

    if kind == "cpu":
        # process_iter reuses Process objects. Prime the first CPU sample.
        list_running_processes(1, "cpu")
        time.sleep(0.5)
    key, unit = ("cpu_percent", "%") if kind == "cpu" else ("memory_mb", " MiB")
    rows = list_running_processes(5, "cpu" if kind == "cpu" else "memory")["processes"]
    lines = []
    for row in rows:
        pid, value = row["pid"], row[key]
        if (type(pid) is int and 0 < pid < 2**31 and type(value) in (float, int)
                and math.isfinite(value) and 0 < value < 10**12):
            lines.append(f"PID {pid}: {value:.1f}{unit}")
    if not lines:
        raise ValueError
    return "\n".join(["CPU usage" if kind == "cpu" else "Resident memory",
                      *lines, "Malware status unknown. Usage alone cannot establish it."])


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["--help"], ["-h"]):
        print(_USAGE)
        return 0
    if len(args) != 1 or args[0] not in ("ram", "cpu", "gpu", "kernel"):
        print(_USAGE, file=sys.stderr)
        return 2
    try:
        print(_summary(args[0]))
    except (OSError, subprocess.SubprocessError, psutil.Error, ValueError, OverflowError,
            KeyError, TypeError, AttributeError):
        print("Unavailable. Check utility support, permissions or sample availability.",
              file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

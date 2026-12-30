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
        return "\n".join([line for line in lines if line.strip()][-15:])
    return "\n".join(lines)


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
    current = None
    for line in _read("gpu").splitlines():
        driver = re.fullmatch(r"\s+Kernel driver in use:\s*(\S+)\s*", line)
        if driver:
            if current is not None:
                current["driver"] = driver.group(1)
            continue
        if not line or line[0].isspace():
            continue
        current = None
        if re.fullmatch(
            r"(?:[0-9a-f]{4}:)?[0-9a-f]{2}:[0-9a-f]{2}\.[0-7] "
            r"(?:VGA compatible controller|3D controller|Display controller):.*",
            line, re.I | re.ASCII,
        ):
            current = {"driver": None}
            gpus.append(current)
    return {"gpus": gpus, "count": len(gpus)}


def get_kernel_errors() -> dict:
    """Recent kernel errors/warnings from dmesg (read-only)."""
    out = _read("kernel")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    return {"count": len(lines), "recent": lines[-10:]}


_DRIVERS = frozenset("amdgpu radeon nouveau nvidia i915 xe virtio-pci vmwgfx ast mgag200 bochs-drm".split())
_USAGE = "Usage: python -m backend.diagnostic_cli {ram|cpu} [--show-names] or {gpu|kernel}"


def _safe_label(name):
    # Reject the entire field, including oversized strings and control characters.
    if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,31}", name):
        return name
    return "hidden"


def _summary(kind, show_names=False):
    if kind == "kernel":
        count = get_kernel_errors()["count"]
        return f"Kernel warning/error lines (last 15 nonempty): {count}"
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
            label = f" [{_safe_label(row['name'])}]" if show_names else ""
            lines.append(f"PID {pid}{label}: {value:.1f}{unit}")
    if not lines:
        raise ValueError
    return "\n".join(["CPU usage" if kind == "cpu" else "Resident memory",
                      *lines, "Malware status unknown. Usage alone cannot establish it."])


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["--help"], ["-h"]):
        print(_USAGE)
        return 0
    show_names = len(args) == 2 and args.count("--show-names") == 1
    if show_names:
        args = [arg for arg in args if arg != "--show-names"]
        if args[0] not in ("ram", "cpu"):
            print(_USAGE, file=sys.stderr)
            return 2
    if len(args) != 1 or args[0] not in ("ram", "cpu", "gpu", "kernel"):
        print(_USAGE, file=sys.stderr)
        return 2
    try:
        print(_summary(args[0], show_names))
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

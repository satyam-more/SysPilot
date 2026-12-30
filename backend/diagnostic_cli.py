"""Local-only release adapter. No HTTP, MCP registration or provider imports."""

import io
import math
import re
import select
import subprocess
import sys
import time

import psutil

# Fixed executable paths, arguments and environment. Never evaluate shell text.
_UTILITIES = {
    "gpu": ("/usr/bin/lspci", "-k"),
    "kernel": ("/usr/bin/dmesg", "--level=err,warn"),
}


_MAX_BYTES = 4 * 1024 * 1024
_TIMEOUT = 4.0


def _read(kind):
    # Share one deadline across every chunk and the final wait. FileIO reads
    # once per readiness notification, even when the pipe is only partly full.
    deadline = time.monotonic() + _TIMEOUT
    child = subprocess.Popen(
        _UTILITIES[kind], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env={"LC_ALL": "C"}, bufsize=0, shell=False,
    )
    try:
        data = bytearray()
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([child.stdout], [], [], left)[0]:
                raise TimeoutError
            space = _MAX_BYTES - len(data)
            chunk = child.stdout.read(min(65536, space + 1))
            if not chunk:
                break
            if len(chunk) > space:
                raise ValueError
            data.extend(chunk)
        left = deadline - time.monotonic()
        if left <= 0 or child.wait(timeout=left) != 0:
            raise ValueError
    finally:
        try:
            if child.poll() is None:
                try:
                    child.kill()
                finally:
                    child.wait(timeout=1)
        finally:
            child.stdout.close()
    return io.StringIO(data.decode("utf-8", errors="replace"), newline=None)


# Extracted from backend/mcp_server/diagnostics.py at 93b404d.
# Use fixed utility adapters above and omit the unrelated VRAM probe.
def _rank(limit, key, show_names=False):
    """Discard unusable rows before limiting. Only read the requested metric."""
    fields = ["pid", "cpu_percent" if key == "cpu_percent" else "memory_info"]
    if show_names:
        fields.append("name")
    rows = []
    for proc in psutil.process_iter(fields):
        try:
            info = proc.info
            pid = info["pid"]
            if type(pid) is not int or not 0 < pid < 2**31:
                continue
            if key == "memory_mb":
                rss = info["memory_info"].rss
                if type(rss) is not int or rss <= 0:
                    continue
                value = round(rss / 1048576, 1)
            else:
                value = info["cpu_percent"]
            if type(value) not in (int, float) or not 0 < value < 10**12 or not math.isfinite(value):
                continue
            name = (info.get("name") or "unknown") if show_names else None
            rows.append((value, pid, name))
            rows.sort(key=lambda row: row[0], reverse=True)
            del rows[limit:]
        except (psutil.Error, OSError, AttributeError, TypeError, KeyError, ValueError, OverflowError):
            continue
    return rows


def get_gpu() -> dict:
    """
    Graphics card(s) info via lspci + the kernel driver in use. Read-only.
    Use for 'check my gpu / graphics card' questions.
    """
    gpus: list[dict] = []
    current = None
    for line in _read("gpu"):
        line = line.rstrip("\n")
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
            if len(gpus) == 4:
                break
            current = {"driver": None}
            gpus.append(current)
    return {"gpus": gpus, "count": len(gpus)}


def get_kernel_errors() -> dict:
    """Count nonempty lines without retaining a list of log messages."""
    return {"count": min(15, sum(1 for line in _read("kernel") if line.strip()))}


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
        _rank(1, "cpu_percent")
        time.sleep(0.5)
    key, unit = ("cpu_percent", "%") if kind == "cpu" else ("memory_mb", " MiB")
    lines = []
    for value, pid, name in _rank(5, key, show_names):
        label = f" [{_safe_label(name)}]" if show_names else ""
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

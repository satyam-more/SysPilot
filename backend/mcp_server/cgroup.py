"""Read-only Linux cgroup v2 checks at the visible mount root. No caller-selected paths or commands."""
import json
import os
import re
import sys
from functools import wraps

TOOLS = {}
LIMIT = 64


def _read(path, limit=LIMIT):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with open(path, "rb", opener=lambda p, _: os.open(p, flags)) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError
    return data.decode("ascii")


def _tool(fn):
    @wraps(fn)
    def checked():
        try:
            return {"status": "ok", **fn()}
        except PermissionError:
            return {"status": "permission_denied"}
        except OSError:
            return {"status": "unavailable"}
        except (ValueError, KeyError):
            return {"status": "invalid_or_oversized"}

    TOOLS[fn.__name__] = checked
    return checked


def _count(value):
    if not re.fullmatch(r"[0-9]{1,20}", value) or int(value) >= 2**64:
        raise ValueError
    return int(value)


def _maximum(text):
    return None if text == "max" else _count(text)


@_tool
def get_cgroup_cpu_quota():
    """Report visible cgroup v2 CPU bandwidth allowance in microseconds per period."""
    quota, period = _read("/sys/fs/cgroup/cpu.max").removesuffix("\n").split(" ")
    quota_us, period_us = _maximum(quota), _count(period)
    if quota_us == 0 or not period_us:
        raise ValueError
    return {"quota_us": quota_us, "period_us": period_us}


@_tool
def get_cgroup_memory_limits():
    """Report visible cgroup v2 memory usage, reclaim threshold and hard limit in bytes."""
    return {
        "current_bytes": _count(_read("/sys/fs/cgroup/memory.current").removesuffix("\n")),
        "high_bytes": _maximum(_read("/sys/fs/cgroup/memory.high").removesuffix("\n")),
        "max_bytes": _maximum(_read("/sys/fs/cgroup/memory.max").removesuffix("\n")),
    }


@_tool
def get_cgroup_task_limit():
    """Report visible cgroup v2 task count and task creation ceiling."""
    return {
        "current_tasks": _count(_read("/sys/fs/cgroup/pids.current").removesuffix("\n")),
        "max_tasks": _maximum(_read("/sys/fs/cgroup/pids.max").removesuffix("\n")),
    }


@_tool
def get_cgroup_cpu_set():
    """Count effective logical CPUs at the visible cgroup v2 root without exposing IDs."""
    text = _read("/sys/fs/cgroup/cpuset.cpus.effective", 4096).removesuffix("\n")
    if not text:
        raise OSError
    previous = -1
    total = 0
    for span in text.split(","):
        first, dash, last = span.partition("-")
        start = _count(first)
        end = _count(last) if dash else start
        if start <= previous or end < start or end >= 2**32:
            raise ValueError
        total += end - start + 1
        previous = end
    return {"effective_cpus": total}


@_tool
def get_cgroup_io_limits():
    """Count visible cgroup v2 device rows with finite bandwidth or IOPS limits."""
    seen = set()
    bandwidth = iops = 0
    for line in _read("/sys/fs/cgroup/io.max", 65536).splitlines():
        device, *fields = line.split()
        if not re.fullmatch(r"(0|[1-9][0-9]{0,9}):(0|[1-9][0-9]{0,9})", device):
            raise ValueError
        if device in seen or len(fields) != 4:
            raise ValueError
        seen.add(device)
        limits = dict(field.split("=", 1) for field in fields)
        if limits.keys() != {"rbps", "wbps", "riops", "wiops"}:
            raise ValueError
        finite = {key for key, value in limits.items() if _maximum(value) is not None}
        bandwidth += int(bool(finite & {"rbps", "wbps"}))
        iops += int(bool(finite & {"riops", "wiops"}))
    return {"device_rows": len(seen), "bandwidth_limited": bandwidth, "iops_limited": iops}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

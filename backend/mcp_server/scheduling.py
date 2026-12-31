"""Read-only Linux scheduling tools. No caller-selected paths or commands."""
import json
import os
import re
import sys
from functools import wraps

TOOLS = {}
LIMIT = 65536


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


@_tool
def get_task_churn():
    """Cumulative context switches and task creations across the system."""
    result = {}
    keys = {"ctxt": "context_switches", "processes": "tasks_created"}
    for line in _read("/proc/stat").splitlines():
        fields = line.split()
        if fields and fields[0] in keys:
            key, value = fields
            if keys[key] in result:
                raise ValueError
            result[keys[key]] = _count(value)
    if len(result) != 2:
        raise OSError
    return result


@_tool
def get_cpu_steal():
    """Cumulative virtual CPU steal ticks and total ticks without double-counting guest time."""
    rows = [row.split() for row in _read("/proc/stat").splitlines() if row.startswith("cpu ")]
    if not rows:
        raise OSError
    row, = rows
    if len(row) < 9:
        raise ValueError
    ticks = [_count(value) for value in row[1:9]]
    return {"steal_ticks": ticks[7], "total_ticks": sum(ticks)}


@_tool
def get_runqueue_delay():
    """Aggregate scheduler wait nanoseconds and timeslices across visible CPU rows."""
    lines = _read("/proc/schedstat").splitlines()
    if not lines or lines[0] not in ("version 15", "version 16", "version 17"):
        raise OSError
    seen = set()
    delay = slices = 0
    for line in lines[1:]:
        if not line.startswith("cpu"):
            continue
        fields = line.split()
        if len(fields) != 10 or not re.fullmatch(r"cpu[0-9]+", fields[0]):
            raise ValueError
        if fields[0] in seen:
            raise ValueError
        seen.add(fields[0])
        delay += _count(fields[8])
        slices += _count(fields[9])
    if not seen:
        raise OSError
    return {"queue_wait_ns": delay, "timeslices": slices}


@_tool
def get_realtime_budget():
    """Global real-time scheduling runtime allowance and period in microseconds."""
    period = _count(_read("/proc/sys/kernel/sched_rt_period_us", 32).strip())
    raw = _read("/proc/sys/kernel/sched_rt_runtime_us", 32).strip()
    runtime = None if raw == "-1" else _count(raw)
    if not period or (runtime is not None and runtime > period):
        raise ValueError
    return {"period_us": period, "runtime_us": runtime}


@_tool
def get_round_robin_slice():
    """Configured SCHED_RR time slice in milliseconds."""
    interval = _count(_read("/proc/sys/kernel/sched_rr_timeslice_ms", 32).strip())
    if not interval:
        raise ValueError
    return {"timeslice_ms": interval}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

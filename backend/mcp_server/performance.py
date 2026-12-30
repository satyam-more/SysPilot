"""Read-only Linux performance tools. No caller-selected paths or commands."""
import json
import os
import re
import sys
from functools import wraps

TOOLS = {}
LIMIT = 65536


def _read(path):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with open(path, "rb", opener=lambda p, _: os.open(p, flags)) as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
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


def _pressure(resource):
    result = {}
    for line in _read("/proc/pressure/" + resource).splitlines():
        kind, *fields = line.split()
        if kind in result or kind not in ("some", "full"):
            raise ValueError
        values = dict(field.split("=", 1) for field in fields)
        if len(fields) != 4 or len(values) != 4:
            raise ValueError
        _count(values["total"])
        result[kind] = {}
        for key in ("avg10", "avg60", "avg300"):
            value = values[key]
            if not re.fullmatch(r"[0-9]{1,3}\.[0-9]{2}", value) or float(value) > 100:
                raise ValueError
            result[kind][key] = float(value)
    if "some" not in result or (resource != "cpu" and "full" not in result):
        raise ValueError
    if resource == "cpu":
        result.pop("full", None)  # Undefined at system scope.
    return result


@_tool
def get_cpu_pressure():
    """Linux CPU stall percentages over 10, 60 and 300 seconds."""
    return _pressure("cpu")


@_tool
def get_memory_pressure():
    """Linux memory stall percentages. Pressure alone cannot establish an OOM kill."""
    return _pressure("memory")


@_tool
def get_io_pressure():
    """Linux I/O stall percentages for some or all non-idle tasks."""
    return _pressure("io")


def _counters(path, keys):
    result = {}
    for line in _read(path).splitlines():
        parts = line.split()
        if parts and parts[0] in keys:
            key, value = parts
            if key in result:
                raise ValueError
            result[key] = _count(value)
    if len(result) != len(keys):
        raise ValueError
    return result


@_tool
def get_cgroup_throttling():
    """Cumulative CPU throttling at the visible cgroup v2 mount root."""
    path = "/sys/fs/cgroup/cpu.stat"
    return _counters(path, ("nr_periods", "nr_throttled", "throttled_usec"))


@_tool
def get_process_wait_states():
    """Instantaneous Linux runnable and I/O-blocked task counts."""
    return _counters("/proc/stat", ("procs_running", "procs_blocked"))


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

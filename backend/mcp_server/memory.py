"""Aggregate Linux memory accounting. Only fixed kernel counters leave this module."""
import json
import os
import re
import sys
from functools import wraps

TOOLS = {}
_LIMIT = 65536
_FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW


def _tool(fn):
    @wraps(fn)
    def checked():
        try:
            return {"status": "ok", **fn()}
        except PermissionError:
            return {"status": "permission_denied"}
        except OSError:
            return {"status": "unavailable"}
        except ValueError:
            return {"status": "invalid_or_oversized"}

    TOOLS[fn.__name__] = checked
    return checked


def _collect(path, fields, unit):
    with open(path, "rb", opener=lambda p, _: os.open(p, _FLAGS)) as stream:
        data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError
    result = {}
    for line in data.decode("ascii").splitlines():
        parts = line.split()
        if not parts or parts[0] not in fields:
            continue
        key = fields[parts[0]]
        if key in result or len(parts) < 2 or parts[2:] != unit:
            raise ValueError
        value = parts[1]
        if not re.fullmatch(r"[0-9]{1,20}", value) or int(value) >= 2**64:
            raise ValueError
        result[key] = int(value)
    if len(result) != len(fields):
        raise OSError
    return result


@_tool
def get_memory_commit():
    """Memory commitment from Linux memory accounting."""
    return _collect("/proc/meminfo", {
        "Committed_AS:": "committed_kib",
        "CommitLimit:": "commit_limit_kib",
    }, ["kB"])


@_tool
def get_swap_activity():
    """Swap traffic from Linux cumulative page counters."""
    return _collect("/proc/vmstat", {
        "pswpin": "pages_in",
        "pswpout": "pages_out",
    }, [])


@_tool
def get_slab_usage():
    """Kernel slab allocation from Linux memory accounting."""
    return _collect("/proc/meminfo", {
        "SReclaimable:": "reclaimable_kib",
        "SUnreclaim:": "unreclaimable_kib",
    }, ["kB"])


@_tool
def get_hugepage_pool():
    """Default HugeTLB pool from Linux memory accounting."""
    return _collect("/proc/meminfo", {
        "HugePages_Total:": "total_pages",
        "HugePages_Free:": "free_pages",
        "HugePages_Rsvd:": "reserved_pages",
        "HugePages_Surp:": "surplus_pages",
    }, [])


@_tool
def get_writeback_backlog():
    """Pending memory writeback from Linux memory accounting."""
    return _collect("/proc/meminfo", {
        "Dirty:": "dirty_kib",
        "Writeback:": "writeback_kib",
    }, ["kB"])


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

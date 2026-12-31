"""Read-only Linux filesystem accounting. No caller-selected paths or commands."""
import json
import os
import re
import sys
from functools import wraps

TOOLS = {}
LIMIT = 128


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
def get_dentry_cache():
    """Report allocated, unused and negative directory cache entries."""
    fields = _read("/proc/sys/fs/dentry-state").split()
    total, unused, _, _, negative, _ = map(_count, fields)
    return {"allocated": total, "unused": unused, "negative": negative}


@_tool
def get_aio_capacity():
    """Report system-wide native asynchronous I/O event reservations and ceiling."""
    return {
        "reserved_events": _count(_read("/proc/sys/fs/aio-nr").strip()),
        "max_events": _count(_read("/proc/sys/fs/aio-max-nr").strip()),
    }


@_tool
def get_inotify_limits():
    """Report per-user inotify watch and instance limits and per-instance queue ceiling."""
    return {
        "watches_per_user": _count(_read("/proc/sys/fs/inotify/max_user_watches").strip()),
        "instances_per_user": _count(_read("/proc/sys/fs/inotify/max_user_instances").strip()),
        "events_per_instance": _count(_read("/proc/sys/fs/inotify/max_queued_events").strip()),
    }


@_tool
def get_quota_cache():
    """Count allocated and free kernel quota records without identifying accounts."""
    return {
        "allocated_records": _count(_read("/proc/sys/fs/quota/allocated_dquots").strip()),
        "free_records": _count(_read("/proc/sys/fs/quota/free_dquots").strip()),
    }


@_tool
def get_file_refaults():
    """Report file-backed workingset refault and activation counters."""
    keys = {"workingset_refault_file": "file_refaults", "workingset_activate_file": "file_activations"}
    result = {}
    for line in _read("/proc/vmstat", 65536).splitlines():
        fields = line.split()
        if fields and fields[0] in keys:
            key, value = fields
            if keys[key] in result:
                raise ValueError
            result[keys[key]] = _count(value)
    if len(result) != len(keys):
        raise OSError
    return result


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

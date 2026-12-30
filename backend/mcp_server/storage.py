"""Local, aggregate Linux storage checks on trusted kernel mounts."""
import json
import os
import re
import sys
from functools import wraps

from backend.mcp_server import hardware

TOOLS = {}
FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW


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


@_tool
def get_root_inodes():
    """Report root filesystem inode use when finite counts are available."""
    info = os.statvfs("/")
    total, free = info.f_files, info.f_ffree
    if not total or total == 2**64 - 1:
        raise OSError
    if not 0 <= free <= total < 2**64:
        raise ValueError
    return {"total": total, "free": free, "used_percent": round(100 * (total - free) / total, 2)}


def _read(path, limit):
    with open(path, "rb", opener=lambda p, _: os.open(p, FLAGS)) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError
    return data.decode("ascii")


@_tool
def get_readonly_mounts():
    """Count visible mounts with the read-only mount flag, including virtual mounts."""
    rows = _read("/proc/self/mountinfo", 262144).splitlines()
    if not rows:
        raise OSError
    readonly = 0
    for row in rows:
        left, right = row.split(" - ", 1)
        fields = left.split()
        if len(fields) < 6 or len(right.split()) < 3:
            raise ValueError
        modes = set(fields[5].split(",")) & {"ro", "rw"}
        if len(modes) != 1:
            raise ValueError
        readonly += int("ro" in modes)
    return {"mounts": len(rows), "read_only": readonly}


@_tool
def get_md_redundancy():
    """Count Linux MD slot maps and maps with missing members."""
    lines = _read("/proc/mdstat", 65536).splitlines()
    if not lines or not lines[0].startswith("Personalities :"):
        raise ValueError
    maps = missing = 0
    for line in lines:
        if " blocks " not in line:
            continue
        match = re.search(r"\[([0-9]{1,5})/([0-9]{1,5})\]\s+\[([U_]+)\]", line)
        if not match:
            if re.search(r"\[\d+/", line):
                raise ValueError
            continue
        total, active, slots = match.groups()
        if int(total) != len(slots) or int(active) != slots.count("U"):
            raise ValueError
        maps += 1
        missing += int("_" in slots)
    return {"slot_maps": maps, "maps_missing_members": missing}


@_tool
def get_filesystem_errors():
    """Count possible filesystem errors in a bounded sample of kernel warnings."""
    def matches(line):
        return re.search(rb"\b(?:ext[234]-fs|xfs|btrfs|f2fs-fs)\b", line) and re.search(
            rb"\b(?:error|corruption|corrupt|failed|aborted|shutdown)\b", line
        )

    return hardware._messages(matches)


@_tool
def get_block_io_timing():
    """Estimate cumulative mean read and write milliseconds across block rows."""
    reads = writes = read_ms = write_ms = 0
    rows = _read("/proc/diskstats", 131072).splitlines()
    if not rows:
        raise OSError
    for row in rows:
        fields = row.split()
        if len(fields) < 14:
            raise ValueError
        for index in (3, 6, 7, 10):
            value = fields[index]
            if not re.fullmatch(r"[0-9]{1,20}", value) or int(value) >= 2**64:
                raise ValueError
        reads += int(fields[3])
        read_ms += int(fields[6])
        writes += int(fields[7])
        write_ms += int(fields[10])
    return {
        "mean_read_ms": round(read_ms / reads, 3) if reads else None,
        "mean_write_ms": round(write_ms / writes, 3) if writes else None,
    }


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Local, aggregate Linux network checks on trusted kernel mounts."""
import json
import os
import re
import sys
from functools import wraps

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


def _read(path, limit):
    with open(path, "rb", opener=lambda p, _: os.open(p, FLAGS)) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError
    return data.decode("ascii")


@_tool
def get_link_states():
    """Count reported operational states including virtual interfaces, excluding lo."""
    counts = dict.fromkeys(("up", "down", "lowerlayerdown", "dormant", "testing",
                            "unknown", "notpresent"), 0)
    with os.scandir("/sys/class/net") as entries:
        for index, entry in enumerate(entries):
            if index >= 256:
                raise ValueError
            if entry.name == "lo":
                continue
            if entry.name in (".", "..") or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", entry.name):
                raise ValueError
            state = _read("/sys/class/net/" + entry.name + "/operstate", 32).strip()
            if state not in counts:
                raise ValueError
            counts[state] += 1
    return counts


def _counter(value):
    if not re.fullmatch(r"[0-9]{1,20}", value) or int(value) >= 2**64:
        raise ValueError
    return int(value)


@_tool
def get_packet_faults():
    """Sum receive and transmit errors and drops across interfaces except lo."""
    first, second, *rows = _read("/proc/net/dev", 65536).splitlines()
    if first.split() != ["Inter-|", "Receive", "|", "Transmit"]:
        raise ValueError
    if second.replace("|", " ").split() != (
        "face bytes packets errs drop fifo frame compressed multicast "
        "bytes packets errs drop fifo colls carrier compressed"
    ).split():
        raise ValueError
    totals = dict.fromkeys(("rx_errors", "rx_drops", "tx_errors", "tx_drops"), 0)
    for row in rows:
        name, fields = row.split(":", 1)
        values = [_counter(field) for field in fields.split()]
        if not name.strip() or len(values) != 16:
            raise ValueError
        if name.strip() != "lo":
            for key, index in zip(totals, (2, 3, 10, 11)):
                totals[key] += values[index]
    return totals


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

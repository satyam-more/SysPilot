"""Local, aggregate Linux network checks on trusted kernel mounts."""
import errno
import ipaddress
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


@_tool
def get_ipv4_defaults():
    """Count IPv4 default routes and those marked up without a reject flag."""
    header, *rows = _read("/proc/net/route", 65536).splitlines()
    if header.split() != "Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT".split():
        raise ValueError
    total = up = 0
    for row in rows:
        fields = row.split()
        if len(fields) != 11 or not re.fullmatch(r"[0-9A-Fa-f]{1,8}", fields[3]):
            raise ValueError
        for i in (1, 2, 7):
            if not re.fullmatch(r"[0-9A-Fa-f]{8}", fields[i]):
                raise ValueError
        if fields[1] == fields[7] == "00000000":
            total += 1
            flags = int(fields[3], 16)
            if flags & 1 and not flags & 0x200:
                up += 1
    return {"defaults": total, "up_nonreject": up}


@_tool
def get_resolver_config():
    """Count literal DNS nameserver directives and loopback entries without queries."""
    path = "/etc/resolv.conf"
    try:
        target = os.readlink(path)
    except OSError as exc:
        if exc.errno != errno.EINVAL:  # Ordinary file
            raise
    else:
        allowed = ("/run/systemd/resolve/stub-resolv.conf", "/run/systemd/resolve/resolv.conf",
                   "/run/NetworkManager/resolv.conf", "/run/resolvconf/resolv.conf")
        if target.startswith("../run/"):
            target = target[2:]
        if target not in allowed:
            raise OSError
        path = target
    valid = loopback = unsupported = 0
    for line in _read(path, 16384).splitlines():
        words = re.split(r"[#;]", line, 1)[0].split()
        if not words or words[0] != "nameserver":
            continue
        if len(words) != 2 or "%" in words[1]:
            unsupported += 1
            continue
        try:
            address = ipaddress.ip_address(words[1])
        except ValueError:
            unsupported += 1
            continue
        valid += 1
        loopback += int(address.is_loopback)
    return {"literal_entries": valid, "loopback": loopback, "unsupported": unsupported}


@_tool
def get_tcp_retransmissions():
    """Report cumulative TCP retransmitted segments and failed connection attempts."""
    rows = [line.split()[1:] for line in _read("/proc/net/snmp", 65536).splitlines()
            if line.startswith("Tcp:")]
    keys, values = rows
    if len(keys) != len(values) or len(keys) != len(set(keys)):
        raise ValueError
    return {"retransmitted_segments": _counter(values[keys.index("RetransSegs")]),
            "failed_attempts": _counter(values[keys.index("AttemptFails")])}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

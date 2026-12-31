"""Read-only Linux network queue counters. No caller-selected paths or commands."""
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


def _table(path, prefix, wanted):
    rows = [row.split()[1:] for row in _read(path).splitlines() if row.startswith(prefix)]
    if not rows:
        raise OSError
    keys, values = rows
    if len(keys) != len(values) or len(keys) != len(set(keys)):
        raise ValueError
    counters = dict(zip(keys, values))
    if not counters.keys() >= wanted.keys():
        raise OSError
    return {label: _count(counters[key]) for key, label in wanted.items()}


@_tool
def get_listen_queue():
    """Cumulative TCP listen queue events from the local kernel."""
    return _table("/proc/net/netstat", "TcpExt:", {
        "ListenOverflows": "listen_overflows",
        "ListenDrops": "listen_drops",
    })


@_tool
def get_udp_buffer_errors():
    """Cumulative IPv4 UDP buffer errors from the local kernel."""
    return _table("/proc/net/snmp", "Udp:", {
        "RcvbufErrors": "receive_buffer_errors",
        "SndbufErrors": "send_buffer_errors",
    })


@_tool
def get_ipv4_reassembly():
    """Cumulative IPv4 fragment reassembly from the local kernel."""
    return _table("/proc/net/snmp", "Ip:", {
        "ReasmReqds": "fragments_received",
        "ReasmOKs": "datagrams_reassembled",
        "ReasmFails": "reassembly_failures",
    })


@_tool
def get_tcp_memory_pressure():
    """Cumulative TCP memory pressure and receive queue drops from the local kernel."""
    return _table("/proc/net/netstat", "TcpExt:", {
        "TCPMemoryPressures": "memory_pressure_events",
        "TCPRcvQDrop": "receive_queue_drops",
    })


@_tool
def get_softnet_backlog():
    """Aggregate receive backlog drops and processing budget exhaustion across CPU rows."""
    rows = _read("/proc/net/softnet_stat").splitlines()
    if not rows:
        raise OSError
    processed = dropped = squeezed = 0
    for row in rows:
        fields = row.split()
        if len(fields) < 3:
            raise ValueError
        for field in fields[:3]:
            if not re.fullmatch(r"[0-9a-fA-F]{8}", field):
                raise ValueError
        processed += int(fields[0], 16)
        dropped += int(fields[1], 16)
        squeezed += int(fields[2], 16)
    return {"processed": processed, "backlog_drops": dropped, "time_squeeze": squeezed}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

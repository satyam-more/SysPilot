"""Local, aggregate Linux hardware checks on trusted kernel mounts."""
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


def _entries(root, pattern):
    # sysfs device entries are kernel-managed symlinks.
    with os.scandir(root) as entries:
        for index, entry in enumerate(entries):
            if index >= 512:
                raise ValueError
            if re.fullmatch(pattern, entry.name):
                yield root + "/" + entry.name


@_tool
def get_pci_binding():
    """Count PCI functions with and without a reported bound driver."""
    bound = missing = 0
    for device in _entries("/sys/bus/pci/devices", r"[a-f0-9]{4,8}:[a-f0-9]{2}:[a-f0-9]{2}\.[0-7]"):
        lines = _read(device + "/uevent", 4096).splitlines()
        if "PCI_SLOT_NAME=" + device.rsplit("/", 1)[1] not in lines:
            raise ValueError
        drivers = [line for line in lines if line.startswith("DRIVER=")]
        if drivers:
            if len(drivers) != 1 or not drivers[0][7:].strip():
                raise ValueError
            bound += 1
        else:
            missing += 1
    return {"bound": bound, "no_driver_reported": missing}


@_tool
def get_module_states():
    """Count live, loading and unloading kernel modules."""
    counts = {"live": 0, "loading": 0, "unloading": 0}
    for line in _read("/proc/modules", 262144).splitlines():
        fields = line.split()
        if len(fields) < 6 or fields[4] not in ("Live", "Loading", "Unloading"):
            raise ValueError
        counts[fields[4].lower()] += 1
    return counts


def _messages(matches):
    hits = scanned = 0
    fd = os.open("/dev/kmsg", FLAGS)
    try:
        while scanned < 256:
            try:
                record = os.read(fd, 8192)
            except BlockingIOError:
                break
            if not record:
                break
            header, message = record.split(b";", 1)
            priority, sequence, timestamp, _ = header.split(b",", 3)
            if not all(n.isdigit() and len(n) <= 20 for n in (priority, sequence, timestamp)):
                raise ValueError
            scanned += 1
            # Kernel facility, warning or higher. Ignore metadata lines.
            if int(priority) <= 4 and matches(message.split(b"\n", 1)[0].lower()):
                hits += 1
    finally:
        os.close(fd)
    if not scanned:
        raise OSError
    return {"records_scanned": scanned, "matches": hits, "limit_reached": scanned == 256}


@_tool
def get_usb_errors():
    """Count USB failure markers in a bounded kernel warning sample."""
    def matches(line):
        return re.search(rb"\b(?:usb|usbcore|xhci_hcd|xhci-hcd)\b", line) and re.search(
            rb"\b(?:error|failed|timeout|timed out|unable to enumerate|not accepting address)\b", line
        )

    return _messages(matches)


@_tool
def get_firmware_warnings():
    """Count possible firmware load failures in a bounded kernel warning sample."""
    def matches(line):
        return re.search(rb"\bfirmware\b", line) and re.search(
            rb"\b(?:failed to load|loading|load|request_firmware)\b", line
        ) and re.search(rb"\b(?:failed|missing|not found|error|could not|unable)\b", line)

    return _messages(matches)


@_tool
def get_drm_activation():
    """Count connected DRM connectors by encoder activation state."""
    counts = {"connected_enabled": 0, "connected_disabled": 0, "disconnected": 0, "unknown": 0}
    for connector in _entries("/sys/class/drm", r"card[0-9]+-[A-Za-z0-9_-]+-[0-9]+"):
        state = _read(connector + "/status", 32).strip()
        if state == "connected":
            enabled = _read(connector + "/enabled", 32).strip()
            if enabled not in ("enabled", "disabled"):
                raise ValueError
            counts["connected_" + enabled] += 1
        elif state in ("unknown", "disconnected"):
            counts[state] += 1
        else:
            raise ValueError
    return counts


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

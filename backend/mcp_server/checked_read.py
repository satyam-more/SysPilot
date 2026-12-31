"""Short, fixed Linux reads where command failure must differ from empty output."""
import os
import re
import selectors
import subprocess
import time

COMMANDS = {
    "services": ("/usr/bin/systemctl", "list-unit-files", "--type=service", "--state=enabled", "--no-legend", "--no-pager"),
    "user_services": ("/usr/bin/systemctl", "--user", "list-unit-files", "--type=service", "--state=enabled", "--no-legend", "--no-pager"),
    "failed": ("/usr/bin/systemctl", "--failed", "--no-legend", "--no-pager"),
    "journal": ("/usr/bin/journalctl", "-p", "err", "-b", "--no-pager", "-n", "20", "-o", "cat"),
    "power": ("/usr/bin/upower", "-e"),
    "pci": ("/usr/bin/lspci", "-k"),
    "usb": ("/usr/bin/lsusb",),
    "fans": ("/usr/bin/sensors",),
    "drives": ("/usr/bin/lsblk", "-dn", "-o", "NAME,SIZE,TYPE"),
    "boot": ("/usr/bin/systemd-analyze", "--no-pager"),
    "blame": ("/usr/bin/systemd-analyze", "--no-pager", "blame"),
    "radios": ("/usr/sbin/rfkill", "list"),
    "connections": ("/usr/bin/nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active"),
    "updates": ("/usr/bin/apt", "list", "--upgradable"),
    "kernel": ("/usr/bin/dmesg", "--level=err,warn"),
}
LIMIT = 1024 * 1024


def read(key):
    """None indicates an unavailable sample. Only successful EOF can yield an empty string."""
    try:
        if isinstance(key, tuple):
            kind, device = key
            if kind != "battery" or not re.fullmatch(r"/org/freedesktop/UPower/devices/battery_[A-Za-z0-9_]{1,80}", device):
                return None
            cmd = ("/usr/bin/upower", "-i", device)
        else:
            cmd = COMMANDS[key]
        deadline = time.monotonic() + 4
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env={"LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin"})
        try:
            data = bytearray()
            with selectors.DefaultSelector() as ready:
                ready.register(proc.stdout, selectors.EVENT_READ)
                while len(data) <= LIMIT:
                    left = deadline - time.monotonic()
                    if left <= 0 or not ready.select(left):
                        return None
                    chunk = os.read(proc.stdout.fileno(), min(16384, LIMIT + 1 - len(data)))
                    if not chunk:
                        if proc.wait(timeout=max(0, deadline - time.monotonic())) == 0:
                            return data.decode("utf-8")
                        return None
                    data.extend(chunk)
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=1)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    return None


def updates():
    lines = (read("updates") or "").splitlines()
    if not lines or lines[0].strip() not in ("Listing...", "Listing... Done"):
        return {"status": "unavailable"}
    rows = [line for line in lines[1:] if line.strip()]
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*/\S+ \S+ \S+ \[upgradable from: [^\]]+\]", row)
           for row in rows):
        return {"status": "unavailable"}
    return {"updates_available": len(rows)}


def warnings():
    raw = read("kernel")
    if raw is None:
        return {"status": "unavailable"}
    lines = [line for line in raw.splitlines() if line.strip()][-15:]
    return {"count": len(lines), "recent": lines[-10:]}


def radios():
    devices = []
    for line in (read("radios") or "").splitlines():
        header = re.fullmatch(r"\d+: [^:]+: (.+)", line)
        if header:
            devices.append({"type": header[1], "soft_blocked": None, "hard_blocked": None})
        elif devices:
            flag = re.fullmatch(r"\s*(Soft|Hard) blocked: (yes|no)", line)
            if flag:
                devices[-1][flag[1].lower() + "_blocked"] = flag[2] == "yes"
    result = {"devices": devices}
    for key, kinds in (("bluetooth_on", {"bluetooth"}), ("wifi_on", {"wireless lan", "wlan", "wifi"})):
        states = {(row["soft_blocked"], row["hard_blocked"]) for row in devices
                  if row["type"].lower() in kinds}
        if states and all(None not in pair for pair in states):
            result[key] = (False, False) in states
    return result if len(result) > 1 else {"status": "unavailable"}

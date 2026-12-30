"""Local, aggregate Linux reliability checks on trusted kernel mounts."""
import json
import os
import re
import stat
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


def _count(text):
    if not re.fullmatch(r"[0-9]{1,20}", text) or int(text) >= 2**64:
        raise ValueError
    return int(text)


@_tool
def get_file_handle_use():
    """Report system file handle use and the configured ceiling."""
    fields = _read("/proc/sys/fs/file-nr", 128).split()
    allocated, unused, limit = map(_count, fields)
    if unused > allocated or not limit:
        raise ValueError
    return {"in_use": allocated - unused, "limit": limit}


@_tool
def get_oom_kills():
    """Return the cumulative kernel OOM kill counter, without identities."""
    matches = []
    for line in _read("/proc/vmstat", 65536).splitlines():
        fields = line.split()
        if fields and fields[0] == "oom_kill":
            _, value = fields
            matches.append(_count(value))
    if not matches:
        raise OSError
    count, = matches
    return {"oom_kills": count}


@_tool
def get_time_sync_marker():
    """Check for a systemd time synchronization marker, without querying a server."""
    info = os.lstat("/run/systemd/timesync/synchronized")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError
    return {"marker_present": True}


@_tool
def get_suspend_outcomes():
    """Report cumulative successful and failed system suspend attempts."""
    success = _read("/sys/power/suspend_stats/success", 32)
    failed = _read("/sys/power/suspend_stats/fail", 32)
    return {"success": _count(success.strip()), "failed": _count(failed.strip())}


@_tool
def get_pcm_endpoints():
    """Count ALSA PCM entries advertising playback or capture substreams."""
    playback = capture = 0
    rows = _read("/proc/asound/pcm", 65536).splitlines()
    for row in rows:
        if not re.match(r"^[0-9]+-[0-9]+:", row):
            raise ValueError
        fields = row.split(" : ")
        modes = set()
        for field in reversed(fields):
            match = re.fullmatch(r"(playback|capture) ([0-9]+)", field.strip())
            if not match:
                break
            mode, amount = match.groups()
            if mode in modes or not _count(amount):
                raise ValueError
            modes.add(mode)
        if not modes:
            raise ValueError
        playback += int("playback" in modes)
        capture += int("capture" in modes)
    return {"pcm_entries": len(rows), "playback_entries": playback, "capture_entries": capture}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

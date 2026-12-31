"""Read-only Linux kernel recovery indicators. No caller-selected paths or commands."""
import json
import os
import re
import sys
from functools import wraps

TOOLS = {}
LIMIT = 32


def _read(path):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with open(path, "rb", opener=lambda p, _: os.open(p, flags)) as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError
    return data.decode("ascii").removesuffix("\n")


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


def _seconds(path):
    raw = _read(path)
    if not re.fullmatch(r"[0-9]{1,20}", raw) or int(raw) >= 2**64:
        raise ValueError
    return int(raw)


@_tool
def get_hung_task_timeout():
    """Report the kernel timeout for detecting tasks stuck in uninterruptible sleep."""
    timeout = _seconds("/proc/sys/kernel/hung_task_timeout_secs")
    return {"timeout_seconds": timeout, "disabled": timeout == 0}


def _flag(path):
    raw = _read(path)
    if raw not in ("0", "1"):
        raise ValueError
    return raw == "1"


@_tool
def get_lockup_watchdog():
    """Report the combined CPU lockup detector switch and base threshold."""
    return {
        "watchdog_switch": _flag("/proc/sys/kernel/watchdog"),
        "threshold_seconds": _seconds("/proc/sys/kernel/watchdog_thresh"),
    }


@_tool
def get_panic_reboot_policy():
    """Report the configured automatic restart behavior after a kernel panic."""
    raw = _read("/proc/sys/kernel/panic")
    if not re.fullmatch(r"-?[0-9]{1,10}", raw):
        raise ValueError
    delay = int(raw)
    if not -(2**31) <= delay < 2**31:
        raise ValueError
    if delay < 0:
        return {"mode": "immediate", "delay_seconds": 0}
    if delay == 0:
        return {"mode": "wait_indefinitely", "delay_seconds": None}
    return {"mode": "delayed", "delay_seconds": delay}


@_tool
def get_crash_kernel_status():
    """Report whether a crash capture kernel image is currently loaded."""
    return {"loaded": _flag("/sys/kernel/kexec_crash_loaded")}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

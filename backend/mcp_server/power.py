"""Read-only Linux power policy checks. No caller-selected paths or commands."""
import json
import os
import re
import sys
from functools import wraps

TOOLS = {}
LIMIT = 256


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


def _selection(path, allowed):
    text = _read(path)
    if "\n" in text:
        raise ValueError
    seen = set()
    selected = None
    for token in text.rstrip(" ").split(" "):
        marked = token.startswith("[") and token.endswith("]")
        mode = token[1:-1] if marked else token
        if mode not in allowed or mode in seen:
            raise ValueError
        seen.add(mode)
        if marked:
            if selected is not None:
                raise ValueError
            selected = mode
    if selected is None:
        raise ValueError
    return {"selected": selected, "options": len(seen)}


@_tool
def get_suspend_mode():
    """Report the selected memory sleep variant and count of offered variants."""
    return _selection("/sys/power/mem_sleep", {"s2idle", "shallow", "deep"})


@_tool
def get_hibernation_policy():
    """Report the selected post-image hibernation action and option count."""
    return _selection("/sys/power/disk", {
        "platform", "shutdown", "reboot", "suspend", "test_resume", "disabled",
    })


@_tool
def get_pcie_aspm_policy():
    """Report the global PCI Express active state power management policy."""
    return _selection("/sys/module/pcie_aspm/parameters/policy", {
        "default", "performance", "powersave", "powersupersave",
    })


@_tool
def get_usb_autosuspend():
    """Report the default USB autosuspend delay for newly detected devices."""
    raw = _read("/sys/module/usbcore/parameters/autosuspend")
    if not re.fullmatch(r"-?(0|[1-9][0-9]{0,9})", raw):
        raise ValueError
    seconds = int(raw)
    if not -(2**31) <= seconds < 2**31:
        raise ValueError
    return {"disabled_by_default": seconds < 0, "delay_seconds": None if seconds < 0 else seconds}


@_tool
def get_cpu_idle_governor():
    """Report the CPU idle state selection governor from a fixed set."""
    governor = _read("/sys/devices/system/cpu/cpuidle/current_governor_ro")
    if governor == "none":
        raise OSError
    if governor not in {"menu", "teo", "ladder", "haltpoll"}:
        raise ValueError
    return {"governor": governor}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Read-only Linux policy indicators with fixed inputs and enumerated outputs."""
import json
import os
import sys

TOOLS = {}
_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


def _policy(path, modes):
    try:
        with open(path, "rb", opener=lambda p, _: os.open(p, _FLAGS)) as stream:
            data = stream.read(129)
        if len(data) > 128:
            return {"status": "invalid_or_oversized"}
        mode = modes[data.decode("ascii").removesuffix("\n")]
    except PermissionError:
        return {"status": "permission_denied"}
    except OSError:
        return {"status": "unavailable"}
    except (UnicodeError, KeyError):
        return {"status": "invalid_or_oversized"}
    return {"status": "ok", "mode": mode}


def _tool(fn):
    TOOLS[fn.__name__] = fn
    return fn


@_tool
def get_aslr_policy():
    """Report the visible ASLR default without changing it."""
    return _policy("/proc/sys/kernel/randomize_va_space", {
        "0": "disabled",
        "1": "partial",
        "2": "includes_heap",
    })


@_tool
def get_lockdown_policy():
    """Report the visible kernel lockdown mode without changing it."""
    return _policy("/sys/kernel/security/lockdown", {
        "[none] integrity confidentiality": "none",
        "none [integrity] confidentiality": "integrity",
        "none integrity [confidentiality]": "confidentiality",
    })


@_tool
def get_selinux_policy():
    """Report the visible SELinux enforcement without changing it."""
    return _policy("/sys/fs/selinux/enforce", {
        "0": "permissive",
        "1": "enforcing",
    })


@_tool
def get_yama_policy():
    """Report the visible Yama attach policy without changing it."""
    return _policy("/proc/sys/kernel/yama/ptrace_scope", {
        "0": "classic",
        "1": "restricted",
        "2": "admin_only",
        "3": "no_attach",
    })


@_tool
def get_unprivileged_bpf_policy():
    """Report the visible unprivileged BPF policy without changing it."""
    return _policy("/proc/sys/kernel/unprivileged_bpf_disabled", {
        "0": "allowed_by_setting",
        "1": "disabled_until_reboot",
        "2": "disabled_reversible",
    })


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

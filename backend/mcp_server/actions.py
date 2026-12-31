"""Read-only compatibility API. Classification is informational only."""
from pathlib import Path


import re
import shlex
import subprocess

READ_ONLY = "read_only"
APPROVAL_REQUIRED = "approval_required"
DENY = "deny"

# Hard deny — never run these, even with confirmation. Matched as substrings.
_DENY_PATTERNS = [
    r"\brm\s+-rf\s+/\s*$", r"\brm\s+-rf\s+/\s", r":\(\)\s*\{", r"\bmkfs\b",
    r"\bdd\b.*\bof=/dev/", r"\b>\s*/dev/sd", r"\bchmod\s+-R\s+777\s+/",
    r"\bshutdown\b", r"\breboot\b", r"\bhalt\b", r"\bpoweroff\b",
    r"forkbomb", r"\buserdel\b", r"\bpasswd\b", r"\bfdisk\b",
    r"\b>\s*/etc/", r"\bcurl\b.*\|\s*(sudo\s+)?(bash|sh)\b",
    r"\bwget\b.*\|\s*(sudo\s+)?(bash|sh)\b",
]

# Legacy display labels only. Never use as authorization.
_READ_ONLY_LEADERS = {
    "df", "du", "free", "ps", "top", "systemctl", "journalctl", "lspci",
    "lsusb", "uname", "uptime", "sensors", "nmcli", "ip", "cat", "ls",
    "systemd-analyze", "dmesg", "whoami", "id", "env", "echo",
}
# systemctl/nmcli are only read-only for their query subcommands.
_READ_ONLY_SUBCOMMANDS = {
    "systemctl": {"status", "list-units", "list-unit-files", "--failed", "show", "is-active", "is-enabled", "cat"},
    "nmcli": {"device", "connection", "general", "radio"},
    "ip": {"addr", "a", "link", "route", "r"},
    "journalctl": set(),
    "dmesg": set(),
}


def classify_command(command: str) -> str:
    """Classify a shell command into read_only / approval_required / deny."""
    cmd = command.strip()
    if not cmd:
        return DENY

    low = cmd.lower()
    for pat in _DENY_PATTERNS:
        if re.search(pat, low):
            return DENY

    try:
        tokens = shlex.split(cmd)
    except ValueError:
        return DENY  # unparseable / unbalanced quotes
    if not tokens:
        return DENY

    # Strip a leading sudo for leader analysis, but sudo implies state change
    # unless the underlying command is purely read-only.
    has_sudo = tokens[0] == "sudo"
    rest = tokens[1:] if has_sudo else tokens
    if not rest:
        return DENY
    leader = rest[0]

    # Pipes/redirects/chaining to a writable target → needs approval.
    if any(sym in cmd for sym in ("&&", "||", ";", ">", ">>")):
        # A pure read pipe (e.g. `journalctl | grep`) is still read-only.
        if leader in _READ_ONLY_LEADERS and "|" in cmd and ">" not in cmd:
            pass
        else:
            return APPROVAL_REQUIRED

    if leader in _READ_ONLY_LEADERS:
        subs = _READ_ONLY_SUBCOMMANDS.get(leader)
        if subs is None:
            return READ_ONLY
        if not subs:
            return READ_ONLY
        # Needs a recognised read-only subcommand.
        sub = rest[1] if len(rest) > 1 else ""
        return READ_ONLY if sub in subs else APPROVAL_REQUIRED

    return APPROVAL_REQUIRED

def needs_interactive_input(command: str) -> bool:
    """
    True if the command would prompt for input we can't provide headlessly
    (most commonly a sudo password). Such commands must be run by the user in
    their own terminal — running them here would just hang until timeout.
    """
    try:
        tokens = shlex.split(command)
    except ValueError:
        return False
    # sudo without -n/--non-interactive will prompt for a password.
    if "sudo" in tokens:
        if "-n" not in tokens and "--non-interactive" not in tokens:
            return True
    # Other common interactive leaders.
    interactive_leaders = {"su", "passwd", "ssh", "ssh-keygen", "vi", "vim", "nano", "less", "top", "htop"}
    first = tokens[0] if tokens else ""
    if first in interactive_leaders:
        return True
    return False



_WRITE_ROOT = Path.home()


def _write_allowed(path: str) -> bool:
    """Empty write allowlist, including new, existing and symlink targets."""
    return False


def _disabled() -> dict:
    return {"status": "error", "classification": DENY, "pending_id": None,
            "message": "System actions are disabled."}


def propose_action(command: str, explanation: str = "") -> dict:
    return _disabled()


def propose_file_write(path: str, content: str, mode: str = "create") -> dict:
    return _disabled()


def confirm_and_apply(pending_id: str) -> dict:
    return _disabled()


def confirm_file_write(pending_id: str) -> dict:
    return _disabled()


def clear_pending() -> None:
    """No command state exists in this profile."""


def clear_pending_writes() -> None:
    """No write state exists in this profile."""

"""Terminal-only approval experiment. No import from the app, CLI, MCP or models."""
from dataclasses import dataclass
import os
import secrets
import select
import signal
import subprocess
import sys
import termios
import threading
import time


def _now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _session(tty):
    uid = os.getuid()
    group = os.getpgrp()
    if (not uid or os.getresuid() != (uid, uid, uid)
            or len(set(os.getresgid())) != 1 or not os.isatty(tty)
            or os.tcgetpgrp(tty) != group):
        raise PermissionError
    return uid, os.getsid(0), group, os.fstat(tty).st_rdev


def _audit(code):
    print("owned-task", code, file=sys.stderr, flush=True)


def _prompt(tty, preview, deadline):
    if not termios.tcgetattr(tty)[3] & termios.ICANON:
        raise PermissionError
    data = preview.encode("ascii")
    if os.write(tty, data) != len(data):
        raise OSError
    remaining = deadline - _now()
    if remaining <= 0 or not select.select([tty], [], [], remaining)[0]:
        return b""
    return os.read(tty, 80)


def _spawn():
    # Private stdin pipe. EOF ends the fixture even if its supervisor crashes.
    return subprocess.Popen(
        (sys.executable, "-ISB", os.path.join(os.path.dirname(__file__), "owned_waiter.py")),
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        cwd="/", env={}, close_fds=True, start_new_session=True,
    )


@dataclass(frozen=True)
class _Binding:
    session: tuple
    pid: int
    handle: int
    inode: int
    action: str = "terminate-owned-waiter"
    signum: int = signal.SIGTERM


class Supervisor:
    """One request per instance. No caller-supplied child, decision, PID or action."""
    def __init__(self):
        self._used = False
        self._attempted = False
        self._lock = threading.Lock()

    def review(self):
        with self._lock:
            if self._used:
                _audit("replay-rejected")
                return "rejected"
            self._used = True
        try:
            result = self._serve()
        except KeyboardInterrupt:
            result = "unverified" if self._attempted else "cancelled"
        except (OSError, AttributeError, subprocess.SubprocessError, termios.error):
            result = "unverified" if self._attempted else "unavailable"
        _audit(result)
        return result

    def _serve(self):
        if (not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal")
                or signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL):
            return "unsupported"
        tty = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            session = _session(tty)
            child = _spawn()
            try:
                handle = os.pidfd_open(child.pid)
                try:
                    return self._review_child(tty, session, child, handle)
                finally:
                    os.close(handle)
            finally:
                child.stdin.close()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    _audit("cleanup-unverified")
        finally:
            os.close(tty)

    def _review_child(self, tty, session, child, handle):
        # Only this supervisor reaps the child. A live child after opening the
        # pidfd establishes the association. Never signal by numeric PID.
        target = _Binding(session, child.pid, handle, os.fstat(handle).st_ino)
        if child.poll() is not None or _session(tty) != session:
            return "unavailable"
        token = secrets.token_hex(8)
        deadline = _now() + 20
        preview = (
            f"\nSysPilot lab: {target.action} (PID {target.pid}, this run only).\n"
            f"Send SIGTERM ({target.signum}) once to end the idle test child now.\n"
            "No work or files will be saved. No other process is targeted.\n"
            "Deny, cancel or timeout sends no signal. The fixture exits on pipe closure.\n"
            f"Within 20 seconds type approve {token}, deny or cancel: "
        )
        _audit("preview")
        reply = _prompt(tty, preview, deadline)
        if _now() >= deadline or not reply:
            return "expired"
        if reply == b"deny\n":
            return "denied"
        if reply == b"cancel\n":
            return "cancelled"
        if not secrets.compare_digest(reply, f"approve {token}\n".encode("ascii")):
            return "rejected"
        _audit("approval-received")
        current = _Binding(_session(tty), child.pid, handle, os.fstat(handle).st_ino)
        if current != target or child.poll() is not None:
            return "invalidated"
        if _now() >= deadline:
            return "expired"
        try:
            self._attempted = True
            signal.pidfd_send_signal(target.handle, target.signum)
            return "terminated" if child.wait(timeout=2) == -target.signum else "unverified"
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt):
            return "unverified"


def main():
    if len(sys.argv) != 1 or not sys.flags.isolated:
        raise SystemExit("Use python3.12 -I scripts/owned_task_lab.py with no arguments.")
    status = Supervisor().review()
    return 0 if status in {"terminated", "denied", "cancelled"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

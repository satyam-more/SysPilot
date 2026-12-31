"""Foreground Linux load sampler. One private child, no external targets or signals."""
from contextlib import ExitStack
import os
import secrets
import select
import signal
import struct
import sys
import termios
import threading
import time

STOPPED = 42
PERIODS = 20


def _now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _session():
    uid = os.getuid()
    group = os.getpgrp()
    if (not uid or os.getresuid() != (uid,) * 3 or len(set(os.getresgid())) != 1
            or any(not os.isatty(i) or os.tcgetpgrp(i) != group for i in range(3))
            or not termios.tcgetattr(0)[3] & termios.ICANON):
        raise PermissionError
    devices = {os.fstat(i).st_rdev for i in range(3)}
    if len(devices) != 1:
        raise PermissionError
    return uid, os.getsid(0), group, devices.pop(), os.getpid()


def _sample(control, output):
    # At most 160 bytes. Neither endpoint is shared with another job.
    for _ in range(PERIODS):
        load = os.getloadavg()[0]
        if not 0 <= load <= 1e7 or os.write(output, struct.pack("!d", load)) != 8:
            return 1
        if select.select([control], [], [], 1)[0]:
            return STOPPED if os.read(control, 1) == b"S" else 1
    return 0


def _read(fd):
    value, = struct.unpack("!d", os.read(fd, 8))
    if not 0 <= value <= 1e7:
        raise ValueError
    return value


def _identity(pid, handle, control):
    # waitid(P_PIDFD) must identify a live child of this supervisor.
    if (pid <= 1 or pid in (os.getpid(), os.getppid(), os.getsid(pid), os.getpgid(pid))
            or os.getsid(pid) != os.getsid(0) or os.getpgid(pid) != os.getpgrp()
            or os.waitid(os.P_PIDFD, handle, os.WEXITED | os.WNOHANG | os.WNOWAIT)):
        raise PermissionError
    return (_session(), pid, os.fstat(handle).st_ino, os.fstat(control).st_ino)


def _review(pid, handle, control, first, session, tty):
    target = _identity(pid, handle, control)
    if target[0] != session:
        raise PermissionError
    token = secrets.token_hex(8)
    deadline = _now() + 15
    preview = (
        f"SysPilot 20-second load sampler, this run only (PID {pid}).\n"
        f"Initial one-minute system load: {first:.2f} (not CPU percent).\n"
        "Stop this sampler early and skip remaining readings. No files or signals.\n"
        "Deny, cancel or timeout leaves it running to its normal end.\n"
        f"Within 15 seconds type STOP {token}, deny or cancel:\n"
    ).encode("ascii")
    termios.tcflush(tty, termios.TCIFLUSH)
    if os.write(1, preview) != len(preview):
        raise OSError
    remaining = deadline - _now()
    if remaining <= 0:
        return "expired"
    ready = select.select([tty, handle], [], [], remaining)[0]
    if not ready:
        return "expired"
    if handle in ready:
        raise ChildProcessError
    reply = os.read(tty, 64)
    if reply in (b"deny\n", b"cancel\n"):
        return "denied" if reply == b"deny\n" else "cancelled"
    if not secrets.compare_digest(reply, f"STOP {token}\n".encode("ascii")):
        return "rejected"
    if target != _identity(pid, handle, control):
        raise PermissionError
    if _now() >= deadline:
        return "expired"
    if os.write(control, b"S") != 1:
        raise OSError
    return "requested"


def _wait(pid, timeout):
    end = _now() + timeout
    while True:
        child, status = os.waitpid(pid, os.WNOHANG)
        if child == pid:
            return os.waitstatus_to_exitcode(status)
        if _now() >= end:
            raise TimeoutError
        time.sleep(0.05)


def _run():
    session = _session()
    if (threading.active_count() != 1 or signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL
            or not hasattr(os, "pidfd_open") or not hasattr(os, "P_PIDFD")):
        raise PermissionError
    with ExitStack() as stack:
        tty = os.open("/dev/tty", os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
        stack.callback(os.close, tty)
        if os.tcgetpgrp(tty) != session[2]:
            raise PermissionError
        receive, send = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
        stack.callback(os.close, send)
        stack.callback(os.close, receive)
        read, write = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
        stack.callback(os.close, read)
        stack.callback(os.close, write)
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                os.close(send)
                os.close(read)
                code = _sample(receive, write)
            finally:
                os._exit(code)
        reaped = False
        try:
            handle = os.pidfd_open(pid)
            stack.callback(os.close, handle)
            if read not in select.select([read, handle], [], [], 2)[0]:
                raise TimeoutError
            first = _read(read)
            decision = _review(pid, handle, send, first, session, tty)
            print("sampler", decision, file=sys.stderr, flush=True)
            requested = decision == "requested"
            code = _wait(pid, 2 if requested else PERIODS + 2)
            reaped = True
            if code != (STOPPED if requested else 0) or session != _session():
                raise ChildProcessError
            values = [first]
            while len(values) < PERIODS and select.select([read], [], [], 0)[0]:
                values.append(_read(read))
            if not requested and len(values) != PERIODS:
                raise ValueError
            print(f"Samples: {len(values)}. One-minute load: "
                  f"min {min(values):.2f}, max {max(values):.2f}, last {values[-1]:.2f}")
            return "stopped" if requested else "completed"
        finally:
            if not reaped:
                # Close the control writer before a bounded cleanup wait.
                stack.close()
                _wait(pid, 2)


def main(args):
    if args != ["--sample-load"] or not (sys.flags.isolated and sys.flags.no_site):
        print("Use python3.12 -ISB scripts/managed_sampler.py --sample-load", file=sys.stderr)
        return 2
    try:
        result = _run()
    except (OSError, ValueError, AttributeError, termios.error, KeyboardInterrupt, struct.error):
        result = "unverified"
    try:
        print("sampler", result, file=sys.stderr, flush=True)
    except OSError:
        return 1
    return 0 if result in ("stopped", "completed") else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

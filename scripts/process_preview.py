"""Terminal-only snapshot of a hypothetical graceful stop. No execution capability."""
import os
import re
import select
import sys
import time
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Identity:
    pid: int
    start_ticks: int
    uid: int
    group: int
    session: int


def _foreground():
    uid = os.getuid()
    group = os.getpgrp()
    if (uid == 0 or os.getresuid() != (uid,) * 3 or len(set(os.getresgid())) != 1
            or any(not os.isatty(fd) or os.tcgetpgrp(fd) != group for fd in range(3))):
        raise PermissionError
    devices = {os.fstat(fd).st_rdev for fd in range(3)}
    if len(devices) != 1:
        raise PermissionError
    return uid, group, os.getsid(0), devices.pop()


def _read(directory, leaf):
    fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        data = os.read(fd, 8193)
        if len(data) > 8192 or not data.endswith(b"\n") or os.read(fd, 1):
            raise ValueError
        return data
    finally:
        os.close(fd)


def _identity(pid, uid):
    directory = os.open(f"/proc/{pid}", os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        status = _read(directory, "status")
        stat = _read(directory, "stat")
    finally:
        os.close(directory)
    owners = [line.split()[1:] for line in status.splitlines() if line.startswith(b"Uid:")]
    if owners != [[str(uid).encode()] * 4]:
        raise PermissionError
    # comm may contain whitespace, parentheses and newlines. Never display it.
    prefix, _, tail = stat.rpartition(b") ")
    fields = tail.split()
    if (not prefix.startswith(f"{pid} (".encode()) or len(fields) < 20
            or fields[0] not in (b"S", b"R", b"D", b"T", b"I")):
        raise ValueError
    group, session, ticks = map(int, (fields[2], fields[3], fields[19]))
    if min(group, session, ticks) <= 0 or max(group, session, ticks) >= 2**64:
        raise ValueError
    return Identity(pid, ticks, uid, group, session)


def _now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _snapshot(pid):
    context = _foreground()
    if pid in (os.getpid(), os.getppid()):
        raise PermissionError
    deadline = _now() + 5
    handle = os.pidfd_open(pid)
    try:
        watch = select.poll()
        watch.register(handle, select.POLLIN)
        first = _identity(pid, context[0])
        if (pid in (first.group, first.session) or first != _identity(pid, context[0])
                or context != _foreground() or watch.poll(0) or _now() >= deadline):
            raise PermissionError
        return first
    finally:
        os.close(handle)


def main(args):
    try:
        if (len(args) != 2 or args[0] != "--preview-stop"
                or not re.fullmatch(r"[1-9][0-9]{0,6}", args[1])
                or not 2 <= int(args[1]) <= 4194304):
            print("Usage: process_preview.py --preview-stop PID", file=sys.stderr)
            return 2
        target = _snapshot(int(args[1]))
        print(f"PREVIEW ONLY · PID {target.pid} · start {target.start_ticks} ticks since boot\n"
              "Hypothetical SIGTERM to this single process. No signal sent. No approval possible.\n"
              "It may exit, ignore the request or restart. Unsaved work could be lost,\n"
              "services interrupted or a desktop session closed. Ownership and usage do not\n"
              "establish safety. Check the application and save work before closing it normally.\n"
              "Snapshot only. The process may change or its PID may be reused.", flush=True)
        event, code = "previewed", 0
    except KeyboardInterrupt:
        event, code = "cancelled", 130
    except (AttributeError, OSError, ValueError, OverflowError):
        event, code = "unavailable", 1
    try:
        print("process-preview", event, file=sys.stderr, flush=True)
    except OSError:
        return 1
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

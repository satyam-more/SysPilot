"""Single foreground Linux report export. No app imports or callable action registry."""
from contextlib import contextmanager
import math
import os
import re
import secrets
import select
import stat
import sys
import termios
import time

DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
FILE = "load.txt"


def _report():
    loads = os.getloadavg()
    count = len(os.sched_getaffinity(0))
    if (len(loads) != 3 or not 1 <= count <= 1048576
            or any(not math.isfinite(x) or not 0 <= x <= 1e7 for x in loads)):
        raise ValueError
    values = " / ".join(f"{x:.2f}" for x in loads)
    return (f"SysPilot Linux load snapshot\n"
            f"System load (1 / 5 / 15 min): {values}\n"
            f"Logical CPUs allowed by this task's affinity: {count}\n"
            "Load includes runnable and uninterruptible tasks. It is not CPU percent.\n"
            "System scope may exceed this task's CPU or container limits.\n").encode("ascii")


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


@contextmanager
def _fd(fd):
    try:
        yield fd
    finally:
        os.close(fd)


def _private(info, uid, mode):
    if info.st_uid != uid or info.st_mode != mode:
        raise PermissionError


def _verify(parent, path, uid):
    if (len(path) > 512 or not re.fullmatch(r"(?:/[A-Za-z0-9_.-]+){1,32}", path)
            or os.getcwd() != path):
        raise PermissionError
    # getcwd supplies the physical path. Reject writable shared ancestors.
    current = os.open("/", DIRECTORY)
    try:
        for part in path[1:].split("/"):
            info = os.fstat(current)
            if info.st_uid not in (0, uid) or info.st_mode & 0o022:
                raise PermissionError
            previous = current
            current = os.open(part, DIRECTORY, dir_fd=previous)
            os.close(previous)
        info = os.fstat(current)
        _private(info, uid, stat.S_IFDIR | 0o700)
        if not os.path.samestat(info, os.fstat(parent)):
            raise PermissionError
    finally:
        os.close(current)


def _confirm(path, data, challenge, deadline):
    prompt = (f"Create private directory and file (0700 / 0600): {path}\n"
              f"Persistent local copy, no automatic deletion. Exact {len(data)} ASCII bytes (LF):\n"
              ).encode("ascii") + data + (
                  f"End of report. Within 30 seconds type SAVE {challenge} or CANCEL:\n"
              ).encode("ascii")
    termios.tcflush(0, termios.TCIFLUSH)
    if os.write(1, prompt) != len(prompt):
        raise OSError
    remaining = deadline - _now()
    if remaining <= 0 or not select.select([0], [], [], remaining)[0]:
        return False
    return secrets.compare_digest(os.read(0, 64), f"SAVE {challenge}\n".encode("ascii"))


def _export():
    session = _session()
    uid = session[0]
    path = os.getcwd()
    name = "syspilot-" + secrets.token_hex(12)
    with _fd(os.open(".", DIRECTORY)) as parent:
        _verify(parent, path, uid)
        data = _report()
        if not 0 < len(data) <= 384:
            raise ValueError
        deadline = _now() + 30
        # One local stack frame binds this single reply to immutable bytes and destination.
        if not _confirm(f"{path}/{name}/{FILE}", data, secrets.token_hex(8), deadline):
            return "cancelled"

        def validate():
            _verify(parent, path, uid)
            if session != _session() or _now() >= deadline:
                raise PermissionError

        validate()
        os.mkdir(name, 0o700, dir_fd=parent)
        with _fd(os.open(name, DIRECTORY, dir_fd=parent)) as folder:
            info = os.fstat(folder)
            _private(info, uid, stat.S_IFDIR | 0o700)

            def check_folder():
                validate()
                entry = os.stat(name, dir_fd=parent, follow_symlinks=False)
                _private(entry, uid, stat.S_IFDIR | 0o700)
                if not os.path.samestat(info, entry):
                    raise PermissionError

            # A short write, sync failure or interruption drops the unnamed inode.
            with _fd(os.open(".", os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=folder)) as tmp:
                _private(os.fstat(tmp), uid, stat.S_IFREG | 0o600)
                if os.write(tmp, data) != len(data) or os.pread(tmp, 385, 0) != data:
                    raise OSError
                os.fsync(tmp)
                check_folder()
                # linkat with a pinned kernel descriptor, never a supplied source path.
                os.link(f"/proc/self/fd/{tmp}", FILE, dst_dir_fd=folder, follow_symlinks=True)
                os.fsync(folder)
                os.fsync(parent)
                check_folder()
                saved = os.stat(FILE, dir_fd=folder, follow_symlinks=False)
                _private(saved, uid, stat.S_IFREG | 0o600)
                if saved.st_nlink != 1 or not os.path.samestat(saved, os.fstat(tmp)):
                    raise OSError
    return "saved"


def main(args):
    if args != ["--save-load-here"]:
        print("Usage: save_report.py --save-load-here", file=sys.stderr)
        return 2
    try:
        event = _export()
    except (OSError, ValueError, AttributeError, termios.error, KeyboardInterrupt):
        event = "unconfirmed; directory or report may exist"
    try:
        print("report-export", event, file=sys.stderr, flush=True)
    except OSError:
        return 1
    return 0 if event == "saved" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

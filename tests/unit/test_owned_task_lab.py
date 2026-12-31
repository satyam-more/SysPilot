"""Synthetic terminal and owned pidfd doubles only. Never signal the host."""
import os
import signal
import subprocess
import sys
import termios
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from scripts import owned_task_lab as lab

TOKEN = "0123456789abcdef"
YES = b"approve 0123456789abcdef\n"


@pytest.fixture
def rig(monkeypatch):
    child = Mock(pid=555, poll=Mock(return_value=None), wait=Mock(return_value=-15))
    fake_os = NS(getuid=lambda: 42, getresuid=lambda: (42,)*3, getresgid=lambda: (43,)*3,
                 getpgrp=lambda: 44, getsid=lambda _: 45, tcgetpgrp=lambda _: 44, isatty=lambda _: True,
                 fstat=lambda _: NS(st_ino=789, st_rdev=456), pidfd_open=Mock(return_value=91),
                 open=Mock(return_value=80), close=Mock(), read=Mock(return_value=YES),
                 write=Mock(side_effect=lambda _, data: len(data)), path=os.path,
                 O_RDWR=os.O_RDWR, O_NONBLOCK=os.O_NONBLOCK, O_CLOEXEC=os.O_CLOEXEC, O_NOCTTY=os.O_NOCTTY)
    fake_signal = NS(SIGCHLD=signal.SIGCHLD, SIG_DFL=signal.SIG_DFL, getsignal=lambda _: signal.SIG_DFL,
                     pidfd_send_signal=Mock())
    monkeypatch.setattr(lab, "os", fake_os)
    monkeypatch.setattr(lab, "signal", fake_signal)
    monkeypatch.setattr(lab, "termios", NS(error=termios.error, ICANON=2, tcgetattr=lambda _: [0,0,0,2]))
    monkeypatch.setattr(lab, "secrets", NS(token_hex=lambda _: TOKEN, compare_digest=lab.secrets.compare_digest))
    monkeypatch.setattr(lab, "select", NS(select=Mock(return_value=([80], [], []))))
    spawn = Mock(return_value=child)
    monkeypatch.setattr(lab, "subprocess", NS(Popen=spawn, PIPE=-1, DEVNULL=-3, SubprocessError=subprocess.SubprocessError,
                                            TimeoutExpired=subprocess.TimeoutExpired))
    clock = Mock(return_value=10)
    monkeypatch.setattr(lab, "_now", clock)
    return NS(child=child, os=fake_os, send=fake_signal.pidfd_send_signal, clock=clock, spawn=spawn)


def test_success_and_audit(rig, capsys):
    server = lab.Supervisor()
    assert server.review() == "terminated"
    assert server.review() == "rejected"
    rig.spawn.assert_called_once()
    argv = rig.spawn.call_args.args[0]
    assert argv[:2] == (sys.executable, "-ISB") and argv[2].endswith("/owned_waiter.py")
    assert not rig.spawn.call_args.kwargs.get("shell") and rig.spawn.call_args.kwargs["env"] == {}
    preview = rig.os.write.call_args.args[1]
    assert all(x in preview for x in (b"PID 555", b"SIGTERM", b"20 seconds", b"pipe closure", YES.strip()))
    rig.send.assert_called_once_with(91, signal.SIGTERM)
    rig.child.stdin.close.assert_called_once()
    assert [call.args[0] for call in rig.os.close.call_args_list] == [91, 80]
    audit = capsys.readouterr().err
    assert TOKEN not in audit and "555" not in audit
    assert audit.splitlines() == ["owned-task " + event for event in
        ("preview", "approval-received", "terminated", "replay-rejected")]


@pytest.mark.parametrize("reply,expected", [(b"deny\n","denied"), (b"cancel\n","cancelled"),
    (b"","expired"), (b"approve\n","rejected"), (b"approve wrong\n","rejected"),
    (YES + b"deny\n","rejected"), (b"approve 0123456789abcdef 555\n","rejected"),
    (b"yes\n","rejected"), (b"\xff","rejected")])
def test_nonapproval(rig, reply, expected, capsys):
    rig.os.read.return_value = reply
    server = lab.Supervisor()
    assert server.review() == expected
    assert server.review() == "rejected"
    assert "owned-task " + expected in capsys.readouterr().err
    rig.send.assert_not_called()


@pytest.mark.parametrize("fault", ["uid","euid","egid","tty","foreground","canonical","short",
    "session","no-terminal","no-handle","unsupported","no-signal","reaper","early-exit",
    "late-exit","pid","reuse","timeout","already-expired","after-input","before-send","interrupt"])
def test_boundary(rig, fault):
    o = rig.os
    if fault == "uid": o.getuid = lambda: 0
    if fault == "euid": o.getresuid = lambda: (42,0,42)
    if fault == "egid": o.getresgid = lambda: (43,0,43)
    if fault == "tty": o.isatty = lambda _: False
    if fault == "foreground": o.tcgetpgrp = lambda _: 11
    if fault == "canonical": lab.termios.tcgetattr = lambda _: [0]*4
    if fault == "short": o.write.side_effect = lambda *_: 1
    if fault == "session": o.getsid = Mock(side_effect=[45,45,46])
    if fault == "no-terminal": o.open.side_effect = OSError
    if fault == "no-handle": o.pidfd_open.side_effect = PermissionError
    if fault == "unsupported": del o.pidfd_open
    if fault == "no-signal": del lab.signal.pidfd_send_signal
    if fault == "reaper": lab.signal.getsignal = lambda _: signal.SIG_IGN
    if fault == "early-exit": rig.child.poll.return_value = 0
    if fault == "late-exit": rig.child.poll.side_effect = [None,0]
    if fault == "pid":
        def changed(*args):
            rig.child.pid += 1
            return YES
        o.read.side_effect = changed
    if fault == "reuse":
        o.fstat = lambda fd: NS(st_ino=789 + int(o.read.called), st_rdev=456)
    if fault == "timeout": lab.select.select.return_value = ([],[],[])
    if fault == "already-expired": rig.clock.side_effect = [0,20,20]
    if fault == "after-input": rig.clock.side_effect = [0,1,21]
    if fault == "before-send": rig.clock.side_effect = [0,1,2,20]
    if fault == "interrupt": o.read.side_effect = KeyboardInterrupt
    assert lab.Supervisor().review() in {"unsupported","unavailable","expired","cancelled","invalidated"}
    rig.send.assert_not_called()


@pytest.mark.parametrize("fault", ["gone","timeout","other","interrupt","cleanup"])
def test_never_retry_ambiguous(rig, fault):
    if fault == "gone": rig.send.side_effect = ProcessLookupError
    if fault == "timeout": rig.child.wait.side_effect = subprocess.TimeoutExpired("fixture", 2)
    if fault == "other": rig.child.wait.return_value = 0
    if fault == "interrupt": rig.child.stdin.close.side_effect = KeyboardInterrupt
    if fault == "cleanup": rig.child.stdin.close.side_effect = OSError
    server = lab.Supervisor()
    assert server.review() == "unverified"
    assert server.review() == "rejected"
    rig.send.assert_called_once()


def test_wrong_challenge_from_previous_run(rig):
    lab.secrets.token_hex = lambda _: "aaaaaaaaaaaaaaaa"
    assert lab.Supervisor().review() == "rejected"
    rig.send.assert_not_called()


@pytest.mark.parametrize("isolated,args,status", [(False,[],None),(True,["--pid","555"],None),
    (True,["approve"],None),(True,[],0),(True,[],1)])
def test_entry(rig, monkeypatch, isolated,args,status):
    monkeypatch.setattr(lab, "sys", NS(flags=NS(isolated=isolated), argv=["lab",*args], executable="fixture", stderr=sys.stderr))
    if status is None:
        with pytest.raises(SystemExit):
            lab.main()
        rig.spawn.assert_not_called()
    else:
        rig.os.read.return_value = YES if status == 0 else b"bad"
        assert lab.main() == status


def test_parallel_review_is_single_use(rig):
    import threading
    entered, release = threading.Event(), threading.Event()
    def blocked(*args):
        entered.set()
        assert release.wait(2)
        return YES
    rig.os.read.side_effect = blocked
    server = lab.Supervisor()
    outcomes = []
    thread = threading.Thread(target=lambda: outcomes.append(server.review()))
    thread.start()
    try:
        assert entered.wait(1)
        assert server.review() == "rejected"
    finally:
        release.set()
        thread.join(2)
    assert outcomes == ["terminated"]
    rig.send.assert_called_once()


def test_immutable_action(rig):
    from dataclasses import FrozenInstanceError
    target = lab._Binding((42, 45, 44, 456), 555, 91, 789)
    with pytest.raises(FrozenInstanceError):
        target.signum = signal.SIGKILL
    with pytest.raises(TypeError):
        lab.Supervisor().review(pid=555, origin="https://foreign.invalid", approval=YES)
    rig.send.assert_not_called()
    rig.spawn.assert_not_called()


def test_untrusted_http_cannot_trigger_lab(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.api.auth import get_session_token
    spawn = Mock(side_effect=AssertionError)
    monkeypatch.setattr(lab, "_spawn", spawn)
    base = "http://127.0.0.1:8000"
    client = TestClient(app, client=("127.0.0.1", 50000), base_url=base)
    for origin in ("https://foreign.invalid", base):
        headers = {"Origin": origin, "X-Session-Token": get_session_token()}
        for path in ("/api/sys/confirm", "/api/sys/approve", "/api/owned-task"):
            reply = client.post(path, headers=headers, json={"pending_id":TOKEN})
            assert reply.status_code in (403,404,405)
    spawn.assert_not_called()


def test_waiter_is_bounded(monkeypatch):
    import runpy
    from pathlib import Path
    wait = Mock(return_value=([],[],[]))
    monkeypatch.setitem(sys.modules, "select", NS(select=wait))
    runpy.run_path(str(Path(lab.__file__).with_name("owned_waiter.py")), run_name="fixture_import")
    wait.assert_not_called()
    runpy.run_path(str(Path(lab.__file__).with_name("owned_waiter.py")), run_name="__main__")
    wait.assert_called_once_with([0], [], [], 30)


def test_clock(monkeypatch):
    monkeypatch.setattr(lab, "time", NS(CLOCK_BOOTTIME=7, clock_gettime=lambda key: 1 if key == 7 else -1))
    assert lab._now() >= 0

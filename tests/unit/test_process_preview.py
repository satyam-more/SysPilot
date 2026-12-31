"""Only synthetic process, kernel and terminal fixtures."""
from unittest.mock import Mock, call
import pytest
from scripts import process_preview as preview

ARGS = ["--preview-stop", "731"]
STATUS = b"Name:\tprivate\nUid:\t42 42 42 42\n"
STAT = b"731 (private ) \n) S 32 30 20 " + b"0 " * 15 + b"901 0\n"


@pytest.fixture
def kernel(monkeypatch):
    os = Mock(O_RDONLY=0, O_DIRECTORY=2, O_NOFOLLOW=4, O_NONBLOCK=8)
    for key, value in dict(getuid=42, getresuid=(42,)*3, getresgid=(1,)*3,
                           getpgrp=40, tcgetpgrp=40, isatty=True, getsid=20,
                           getpid=700, getppid=701, pidfd_open=100).items():
        getattr(os, key).return_value = value
    os.open.side_effect = [10, 11, 12, 20, 21, 22]
    os.read.side_effect = [STATUS, b"", STAT, b""] * 2
    monkeypatch.setattr(preview, "os", os)
    monkeypatch.setattr(preview, "_now", Mock(side_effect=[1, 2]))
    monkeypatch.setattr(preview, "select", Mock(POLLIN=1))
    preview.select.poll().poll.return_value = []
    return os


def test_terminal(kernel, capsys):
    assert preview.main(ARGS) == 0
    out, err = capsys.readouterr()
    assert all(s in out for s in ("PREVIEW ONLY", "731", "901 ticks", "SIGTERM", "Unsaved"))
    assert "private" not in out and err == "process-preview previewed\n"
    assert kernel.close.call_args_list == list(map(call, [11,12,10,21,22,20,100]))
    assert kernel.open.call_args_list[:3] == [
        call("/proc/731", 6), call("status", 12, dir_fd=10), call("stat", 12, dir_fd=10)]
    assert not kernel.kill.called


@pytest.mark.parametrize("args", [[], ["--approve", "731"], ["--execute", "731"],
                                  ARGS + ["--yes"], ARGS + ["731"], *[
                                      [ARGS[0], v] for v in ("1","0","-2","02","４","42\n",
                                                             "4194305","../42","9"*100)]])
def test_no_approval_or_replay(kernel, args):
    for _ in range(2):
        assert preview.main(args) == 2
    kernel.pidfd_open.assert_not_called()


@pytest.mark.parametrize("method,value", [
    ("getuid", 0), ("getresuid", (42,42,0)), ("getresgid", (1,2,1)),
    ("isatty", False), ("tcgetpgrp", 1), ("getpid", 731), ("getppid", 731)])
def test_denied(kernel, method, value):
    getattr(kernel, method).return_value = value
    assert preview.main(ARGS) == 1
    kernel.pidfd_open.assert_not_called()


@pytest.mark.parametrize("error", [AttributeError(), PermissionError(), ProcessLookupError()])
def test_no_pidfd(kernel, error):
    kernel.pidfd_open.side_effect = error
    assert preview.main(ARGS) == 1
    kernel.open.assert_not_called()


@pytest.mark.parametrize("status,stat", [
    (STATUS.replace(b"42", b"41", 1), STAT), (STATUS * 2, STAT),
    (STATUS, STAT.replace(b"731", b"732")), (STATUS, b"731 (x) S\n"),
    (STATUS, STAT.replace(b"S", b"Z")), (STATUS, STAT.replace(b"901", b"0")),
    (STATUS, STAT.replace(b"901", b"902")), (STATUS, STAT.replace(b"30", b"41")),
    (STATUS, STAT.replace(b"901", b"2"*21)), (STATUS, STAT[:-1]),
    (b"x"*8193, STAT)])
def test_identity_changed_or_unavailable(kernel, status, stat, capsys):
    kernel.read.side_effect = [STATUS,b"",STAT,b"",status,b"",stat,b""]
    assert preview.main(ARGS) == 1
    assert capsys.readouterr() == ("", "process-preview unavailable\n")
    assert kernel.close.call_args == call(100)


@pytest.mark.parametrize("case", ["reuse", "expiry", "session", "leader", "truncated",
                                  "denied", "interrupt", "cleanup", "output", "audit"])
def test_fail_closed(kernel, case, monkeypatch):
    if case == "reuse":
        preview.select.poll().poll.return_value = [(100, 1)]  # identical PID and tick
    elif case == "expiry":
        preview._now.side_effect = [1, 6]
    elif case == "session":
        kernel.getsid.side_effect = [20, 21]
    elif case == "leader":
        kernel.read.side_effect = [STATUS,b"",STAT.replace(b"30", b"731"),b""]
    elif case == "truncated":
        kernel.read.side_effect = [STATUS,b"x"]
    elif case == "denied":
        kernel.open.side_effect = PermissionError("private")
    elif case == "interrupt":
        kernel.read.side_effect = KeyboardInterrupt()
    elif case == "cleanup":
        kernel.close.side_effect = OSError()
    else:
        monkeypatch.setattr(preview, "print", Mock(side_effect=[
            None if case == "audit" else BrokenPipeError(), BrokenPipeError()]), raising=False)
    assert preview.main(ARGS) == (130 if case == "interrupt" else 1)
    assert kernel.close.call_args == call(100)
    kernel.kill.assert_not_called()


def test_split_terminal(kernel):
    kernel.fstat.side_effect = [Mock(st_rdev=n) for n in (1, 1, 2)]
    assert preview.main(ARGS) == 1
    kernel.pidfd_open.assert_not_called()

import os
import re
import stat
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from scripts import save_report as app

ARGS = ["--save-load-here"]


@pytest.fixture
def lab(tmp_path, monkeypatch):
    base = tmp_path / "private"
    base.mkdir(mode=0o700)
    tmp_path.chmod(0o700)
    # Virtual root confined to the disposable fixture. Real descriptor operations.
    proxy = Mock(wraps=os)
    proxy.O_TMPFILE, proxy.O_RDWR = os.O_TMPFILE, os.O_RDWR
    proxy.path = os.path
    proxy.open.side_effect = lambda p, *a, **kw: os.open(
        tmp_path if p == "/" else base if p == "." and not kw else p, *a, **kw)
    proxy.getcwd.return_value = "/private"
    proxy.getloadavg.return_value = (1., 2., 3.)
    proxy.sched_getaffinity.return_value = {1, 2}
    uid = base.stat().st_uid
    proxy.getuid.return_value = uid
    proxy.getresuid.return_value = (uid,) * 3
    proxy.getresgid.return_value = (1,) * 3
    proxy.isatty.return_value = True
    proxy.tcgetpgrp.return_value = proxy.getpgrp.return_value = 3
    proxy.getsid.return_value = 9
    proxy.fstat.side_effect = lambda fd: os.fstat(fd) if fd > 2 else SimpleNamespace(st_rdev=7)
    state = SimpleNamespace(base=base, os=proxy, prompt=b"", reply=None)
    def write(fd, data):
        if fd == 1:
            state.prompt = data
            return len(data)
        return os.write(fd, data)
    proxy.write.side_effect = write
    proxy.read.side_effect = lambda *_: state.reply or re.search(
        rb"SAVE [0-9a-f]{16}", state.prompt)[0] + b"\n"
    monkeypatch.setattr(app, "os", proxy)
    monkeypatch.setattr(app.termios, "tcgetattr", lambda _: [0,0,0,app.termios.ICANON])
    monkeypatch.setattr(app.termios, "tcflush", lambda *_: None)
    monkeypatch.setattr(app, "select", Mock())
    app.select.select.return_value = ([0], [], [])
    monkeypatch.setattr(app, "_now", Mock(return_value=1))
    return state


def run():
    return app.main(ARGS)


def test_saved_and_replay(lab, capsys):
    assert run() == 0
    path, = lab.base.glob("*/load.txt")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert path.read_bytes() == app._report() and path.read_bytes() in lab.prompt
    assert f"/private/{path.parent.name}/load.txt".encode() in lab.prompt
    assert capsys.readouterr().err == "report-export saved\n"
    lab.reply = lab.os.read.side_effect()
    assert run() == 1
    assert len(list(lab.base.iterdir())) == 1


@pytest.mark.parametrize("args", [[], ["--yes"], ARGS+["/tmp"], ["--approve", "123"]])
def test_invalid(lab, args):
    assert app.main(args) == 2
    lab.os.open.assert_not_called()


@pytest.mark.parametrize("case", [
    "root","uid","gid","tty","background","split","canonical","shared","ancestor",
    "invalid","cwd","wrong","cancel","interrupt","timeout","late","expired","session",
    "overflow","nan","count","cap","prompt","owner","substitute"])
def test_refuse(lab, case, monkeypatch):
    p = lab.os
    if case == "root": p.getuid.return_value = 0
    elif case == "uid": p.getresuid.return_value = (0,0,0)
    elif case == "gid": p.getresgid.return_value = (1,2,1)
    elif case == "tty": p.isatty.return_value = False
    elif case == "background": p.tcgetpgrp.return_value = 4
    elif case == "split": p.fstat.side_effect = lambda fd: SimpleNamespace(st_rdev=fd)
    elif case == "canonical": monkeypatch.setattr(app.termios, "tcgetattr", lambda _: [0]*4)
    elif case == "shared": lab.base.chmod(0o755)
    elif case == "ancestor": lab.base.parent.chmod(0o777)
    elif case == "invalid": p.getcwd.return_value = "/x\n"
    elif case == "cwd": p.getcwd.side_effect = ["/private","/private","/other"]
    elif case == "wrong": lab.reply = b"SAVE 0000\n"
    elif case == "cancel": lab.reply = b"CANCEL\n"
    elif case == "interrupt": p.read.side_effect = KeyboardInterrupt()
    elif case == "timeout": app.select.select.return_value = ([],[],[])
    elif case == "late": app._now.side_effect = [1,31]
    elif case == "expired": app._now.side_effect = [1,2,31]
    elif case == "session": p.getsid.side_effect = [9,10]
    elif case == "overflow": p.getloadavg.return_value = (0,1,1e9)
    elif case == "nan": p.getloadavg.return_value = (0,1,float("nan"))
    elif case == "count": p.sched_getaffinity.return_value = set()
    elif case == "cap": monkeypatch.setattr(app, "_report", lambda: b"x"*385)
    elif case == "prompt": p.write.side_effect = lambda *_: 1
    elif case == "owner":
        p.getuid.return_value = 1234567
        p.getresuid.return_value = (1234567,)*3
    elif case == "substitute":
        def swap(*_):
            lab.base.rename(lab.base.parent/"old")
            lab.base.mkdir(mode=0o700)
            return re.search(rb"SAVE [0-9a-f]{16}",lab.prompt)[0]+b"\n"
        p.read.side_effect = swap
    assert run() == 1
    p.mkdir.assert_not_called()
    assert not list(lab.base.iterdir())


@pytest.mark.parametrize("case", ["collision","symlink","rename","partial","verify",
                                  "sync","link","post","file","replace","unsupported"])
def test_failure(lab, case, capsys):
    p = lab.os
    def mkdir(name, *args, **kw):
        target = lab.base/name
        if case == "collision": target.mkdir()
        if case == "symlink": target.symlink_to(lab.base)
        os.mkdir(name,*args,**kw)
        if case == "file": (target/"load.txt").write_bytes(b"prior")
    p.mkdir.side_effect = mkdir
    def sync(fd):
        if case == "sync": raise OSError("private")
        if p.fsync.call_count == 1 and case == "rename":
            target, = lab.base.iterdir()
            target.rename(lab.base/"old")
            target.mkdir(mode=0o700)
        if p.fsync.call_count == 2:
            if case == "post": raise OSError()
            if case == "replace":
                path, = lab.base.glob("*/load.txt")
                path.rename(path.with_name("old"))
                path.write_bytes(b"prior")
                path.chmod(0o600)
    p.fsync.side_effect = sync
    if case == "partial":
        original = p.write.side_effect
        p.write.side_effect = lambda fd,data: original(fd,data) if fd == 1 else 1
    if case == "verify": p.pread.return_value = b"bad"
    if case == "link": p.link.side_effect = PermissionError()
    if case == "unsupported": p.open.side_effect = PermissionError()
    assert run() == 1
    assert capsys.readouterr().err == "report-export unconfirmed; directory or report may exist\n"
    files = list(lab.base.glob("*/load.txt"))
    if case in ("file","replace"): assert files[0].read_bytes() == b"prior"
    elif case == "post": assert files[0].read_bytes() == app._report()
    else: assert not files
    for arg in p.close.call_args_list:
        with pytest.raises(OSError):
            os.fstat(arg.args[0])

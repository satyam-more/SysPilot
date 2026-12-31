"""Synthetic control pipes, terminal, child and load samples."""
import struct
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock, call

import pytest
from scripts import managed_sampler as app

ARGS = ["--sample-load"]
TOKEN = "1234567890abcdef"
ANSWER = f"STOP {TOKEN}\n".encode()


@pytest.fixture
def lab(monkeypatch, capsys):
    p = Mock(O_RDONLY=0, O_NONBLOCK=1, O_NOCTTY=2, O_CLOEXEC=4, WEXITED=1,
             WNOHANG=2, WNOWAIT=4, P_PIDFD=3)
    for key, result in dict(getuid=42, getresuid=(42,)*3, getresgid=(7,)*3,
                            getpgrp=30, getpgid=30, isatty=True, tcgetpgrp=30,
                            getsid=20, getpid=50, getppid=40, open=4, fork=60,
                            pidfd_open=9, waitid=None, waitpid=(60,42),
                            waitstatus_to_exitcode=42, getloadavg=(1.,2.,3.)).items():
        getattr(p, key).return_value = result
    p.fstat.side_effect = lambda fd: NS(st_rdev=7, st_ino=fd)
    p.pipe2.side_effect = [(5,6),(7,8)]
    p.write.side_effect = lambda f,b: len(b)
    p.read.side_effect = lambda f,n: ANSWER if f == 4 else struct.pack("!d", 1.)
    monkeypatch.setattr(app, "os", p)
    class Runtime:
        flags = NS(isolated=True, no_site=True)
        stderr = property(lambda _: sys.stderr)
    monkeypatch.setattr(app, "sys", Runtime())
    monkeypatch.setattr(app, "termios", NS(ICANON=1, TCIFLUSH=0, error=OSError,
                        tcgetattr=lambda _: [0,0,0,1], tcflush=Mock()))
    monkeypatch.setattr(app, "threading", NS(active_count=lambda:1))
    monkeypatch.setattr(app, "signal", NS(getsignal=lambda _:0,SIGCHLD=17,SIG_DFL=0))
    monkeypatch.setattr(app, "secrets", NS(token_hex=lambda _:TOKEN,
                                          compare_digest=app.secrets.compare_digest))
    monkeypatch.setattr(app, "select", Mock())
    app.select.select.side_effect = lambda f,*_: [f[:1]]
    monkeypatch.setattr(app, "_now", Mock(return_value=1))
    return p


def test_stop(lab,capsys):
    app.select.select.side_effect = [([7],),([4],),([],)]
    assert app.main(ARGS) == 0
    out,err = capsys.readouterr()
    assert "Samples: 1" in out and err == "sampler requested\nsampler stopped\n"
    assert lab.write.call_args_list[1:] == [call(6,b"S")]
    assert b"PID 60" in lab.write.call_args_list[0].args[1]
    assert sorted(c.args[0] for c in lab.close.call_args_list) == list(range(4,10))


@pytest.mark.parametrize("reply,event", [(b"deny\n","denied"),(b"cancel\n","cancelled"),
                                        (b"STOP stale\n","rejected"),(b"","rejected"),
                                        (ANSWER+b"extra","rejected"),(None,"expired")])
def test_no_stop(lab,reply,event,capsys):
    if reply is None:
        app.select.select.side_effect = lambda f,*_: [[] if 4 in f else f[:1]]
    lab.read.side_effect = lambda f,n: reply if f == 4 else struct.pack("!d",1.)
    lab.waitstatus_to_exitcode.return_value = 0
    assert app.main(ARGS) == 0
    assert capsys.readouterr().err == f"sampler {event}\nsampler completed\n"
    assert call(6,b"S") not in lab.write.call_args_list


@pytest.mark.parametrize("case", ["pid","root","uid","gid","foreground","tty","canonical","split",
    "leader","ancestor","init","self","session","missing","dead","handle","pipe","expired",
    "late","preview","startup","interrupt","early","reaper","corrupt","changed","threads",
    "wronggroup","shell","reply","invalidload","no_site"])
def test_no_authority(lab,case,capsys):
    args = ARGS
    if case == "pid": args = ARGS+["61"]
    elif case == "shell": args = ["--exec"]
    elif case == "root": lab.getuid.return_value = 0
    elif case == "uid": lab.getresuid.return_value = (42,42,0)
    elif case == "gid": lab.getresgid.return_value = (1,2,1)
    elif case == "foreground": lab.tcgetpgrp.return_value = 20
    elif case == "tty": lab.isatty.return_value = False
    elif case == "canonical": app.termios.tcgetattr = lambda _: [0]*4
    elif case == "split": lab.fstat.side_effect = lambda f: NS(st_rdev=f)
    elif case == "leader": lab.fork.return_value = 30; lab.waitpid.return_value = (30,1)
    elif case == "ancestor": lab.fork.return_value = 40; lab.waitpid.return_value = (40,1)
    elif case == "init": lab.fork.return_value = 1; lab.waitpid.return_value = (1,1)
    elif case == "self": lab.fork.return_value = 50; lab.waitpid.return_value = (50,1)
    elif case == "session": lab.getsid.side_effect = lambda p: 21 if p else 20
    elif case == "missing": lab.pidfd_open.side_effect = PermissionError("private")
    elif case == "dead": lab.waitid.side_effect = [None,True]
    elif case in ("handle","pipe"):
        n = 9 if case == "handle" else 6
        lab.fstat.side_effect = lambda f: NS(st_rdev=7,st_ino=f+int(f==n and lab.read.call_count==2))
    elif case == "expired": app._now.side_effect = [1,2,16,16]
    elif case == "late": app._now.side_effect = [1,17,17]
    elif case == "preview": lab.write.side_effect = lambda *_:0
    elif case == "startup": app.select.select.side_effect = [([],)]
    elif case == "interrupt": lab.read.side_effect = KeyboardInterrupt()
    elif case == "early": app.select.select.side_effect = [([7],),([9],)]
    elif case == "reaper": app.signal.getsignal = lambda _:1
    elif case == "corrupt": lab.read.side_effect = lambda *_: b"x"
    elif case == "changed": lab.getpid.side_effect = [50,50,51]
    elif case == "threads": app.threading.active_count = lambda:2
    elif case == "wronggroup": lab.getpgid.return_value = 31
    elif case == "reply": lab.tcgetpgrp.side_effect = [30,30,30,10]
    elif case == "invalidload": lab.read.side_effect = lambda *_: struct.pack("!d",float("nan"))
    elif case == "no_site": app.sys.flags.no_site = False
    assert app.main(args) != 0
    assert call(6,b"S") not in lab.write.call_args_list
    assert "private" not in capsys.readouterr().err


@pytest.mark.parametrize("case", ["short","natural","timeout","broken","lost"])
def test_ambiguous(lab,case,capsys):
    if case == "short": lab.write.side_effect = lambda fd,b: len(b) if fd==1 else 0
    if case == "natural": lab.waitstatus_to_exitcode.return_value = 0
    if case == "broken":
        def broken(fd, data):
            if fd == 6:
                raise BrokenPipeError
            return len(data)
        lab.write.side_effect = broken
    if case == "lost": lab.waitpid.side_effect = ChildProcessError()
    if case == "timeout":
        lab.waitpid.side_effect = [(0,0),(60,42)]
        app._now.side_effect = [1,1,1,1,4,5]
    assert app.main(ARGS) == 1
    assert "unverified" in capsys.readouterr().err
    assert lab.write.call_args_list.count(call(6,b"S")) <= 1


@pytest.mark.parametrize("response,result", [(b"S",42),(b"",1),(b"x",1),(None,0)])
def test_worker(lab,response,result):
    lab.read.side_effect = lambda *_:response
    if response is None: app.select.select.side_effect = lambda *_:[[]]
    assert app._sample(5,8) == result
    assert lab.write.call_count == (20 if response is None else 1)


def test_bad_sample(lab):
    lab.getloadavg.return_value = (float("inf"),)
    assert app._sample(5,8) == 1
    lab.write.assert_not_called()

"""Exercise the module entry point with synthetic processes and utility responses."""
import io
import select
import time
import runpy
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest


def child(data):
    process = Mock()
    process.stdout = Mock(wraps=io.BytesIO(data))
    process.poll.return_value = None

    def wait(timeout):
        process.poll.return_value = 0
        return 0

    process.wait.side_effect = wait
    return process


@pytest.fixture
def sources(monkeypatch):
    run = Mock(side_effect=AssertionError("unexpected utility"))
    processes = Mock(side_effect=AssertionError("unexpected process scan"))
    monkeypatch.setattr(subprocess, "Popen", run)
    monkeypatch.setattr(select, "select", lambda r, w, x, t: (r, [], []))
    monkeypatch.setattr(time, "sleep", lambda t: None)
    monkeypatch.setattr(psutil, "process_iter", processes)
    return run, processes


def invoke(args, code, capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["diagnostic_cli", *args])
    with pytest.raises(SystemExit) as result:
        runpy.run_module("backend.diagnostic_cli", run_name="__main__")
    assert result.value.code == code
    out, err = capsys.readouterr()
    assert len(out + err) < 300 and "PRIVATE" not in out + err
    assert bool(err) == (code == 2)
    assert bool(out) == (code == 0)
    return out


@pytest.mark.parametrize("args", [[], ["RAM"], ["--path", "PRIVATE"], ["cpu", "2"],
                                  ["kernel", "--raw"], ["gpu;PRIVATE"], ["--help"]])
def test_fixed_interface(args, sources, capsys, monkeypatch):
    invoke(args, 0 if args == ["--help"] else 2, capsys, monkeypatch)
    for source in sources:
        source.assert_not_called()


@pytest.mark.parametrize("mode", ["ram", "cpu"])
def test_ranking(mode, sources, capsys, monkeypatch):
    def rows(fields):
        assert set(fields) == {"pid", "memory_info" if mode == "ram" else "cpu_percent"}
        return [SimpleNamespace(info=dict(pid=i, name="PRIVATE", cpu_percent=110-i,
                                          memory_info=SimpleNamespace(rss=i*1024**2)))
                for i in range(1, 9)]
    sources[1].side_effect = rows
    output = invoke([mode], 0, capsys, monkeypatch)
    expected = range(8, 3, -1) if mode == "ram" else range(1, 6)
    assert [int(s.split(":")[0][4:]) for s in output.splitlines()[1:-1]] == list(expected)
    assert "Malware status unknown" in output
    assert sources[1].call_count == (2 if mode == "cpu" else 1)


@pytest.mark.parametrize("error", [psutil.AccessDenied(), OSError("PRIVATE"), None])
def test_no_processes(error, sources, capsys, monkeypatch):
    sources[1].side_effect = error
    sources[1].return_value = []
    invoke(["ram"], 2, capsys, monkeypatch)


GPU = b"03:00.0 VGA compatible controller: PRIVATE\n Kernel driver in use: amdgpu\n"


@pytest.mark.parametrize("kind,data,expected", [
    ("gpu", GPU * 8, "Graphics drivers: amdgpu, amdgpu, amdgpu, amdgpu"),
    ("gpu", GPU.replace(b"amdgpu", b"PRIVATE"), None),
    ("gpu", GPU.replace(b"VGA compatible", b"Ethernet"), None),
    ("gpu", b"", None),
    ("kernel", b"PRIVATE\n"*20, "Kernel warning/error lines (last 15 nonempty): 15"),
    ("kernel", b"", "Kernel warning/error lines (last 15 nonempty): 0"),
    ("kernel", b"x" * (4*1024*1024+1), None),
])
def test_outputs(kind, data, expected, sources, capsys, monkeypatch):
    run = sources[0]
    run.side_effect = None
    run.return_value = child(data)
    out = invoke([kind], 0 if expected else 2, capsys, monkeypatch)
    assert out.strip() == (expected or "")
    assert run.call_count == 1
    call = run.call_args
    assert call.args[0] == (("/usr/bin/lspci", "-k") if kind == "gpu"
                            else ("/usr/bin/dmesg", "--level=err,warn"))
    assert call.kwargs["shell"] is False and call.kwargs["bufsize"] == 0
    assert call.kwargs["stdin"] == subprocess.DEVNULL and call.kwargs["stderr"] == subprocess.DEVNULL


@pytest.mark.parametrize("kind", ["kernel", "gpu"])
@pytest.mark.parametrize("error", [FileNotFoundError("PRIVATE"), PermissionError("PRIVATE"),
                                  subprocess.TimeoutExpired("PRIVATE", 4),
                                  subprocess.CalledProcessError(1, "PRIVATE")])
def test_unavailable(kind, error, sources, capsys, monkeypatch):
    sources[0].side_effect = error
    invoke([kind], 2, capsys, monkeypatch)


def sample(name):
    return SimpleNamespace(info=dict(pid=84201, name=name, cpu_percent=27,
                                     memory_info=SimpleNamespace(rss=16*1024**2)))


@pytest.mark.parametrize("mode", ["ram", "cpu"])
@pytest.mark.parametrize("first", [False, True])
def test_names_are_opt_in(mode, first, sources, capsys, monkeypatch):
    sources[1].side_effect = lambda fields: [sample("demo-app_1.2+")]
    assert "demo-app" not in invoke([mode], 0, capsys, monkeypatch)
    args = [mode, "--show-names"]
    assert "[demo-app_1.2+]" in invoke(args[::-1] if first else args, 0, capsys, monkeypatch)


@pytest.mark.parametrize("name", [
    "/PRIVATE/bin", "PRIVATE arg", "PRIVATE@host", "user=PRIVATE", "PRIVATE\n",
    "PRIVATE\x1b[31m", "PRIVATE\r", "PRIVATE\u202e", "PRIVATE\\file",
    "PRIVATE\x00", "x"*33, "-PRIVATE", "../PRIVATE", 123,
])
def test_unsafe_label_hidden(name, sources, capsys, monkeypatch):
    sources[1].side_effect = lambda fields: [sample(name)]
    assert "[hidden]" in invoke(["ram", "--show-names"], 0, capsys, monkeypatch)


@pytest.mark.parametrize("args", [
    ["--show-names"], ["gpu", "--show-names"], ["--show-names", "kernel"],
    ["ram", "--show-names", "--show-names"], ["--show-names=1", "cpu"],
])
def test_invalid_names_flag(args, sources, capsys, monkeypatch):
    invoke(args, 2, capsys, monkeypatch)
    for source in sources:
        source.assert_not_called()


def test_gpu_boundaries(sources, capsys, monkeypatch):
    sources[0].side_effect = None
    sources[0].return_value = child((
        b" Kernel driver in use: display3d\n"
        b"00:02.0 Display controller: PRIVATE\n Kernel driver in use: display3d\n"
        b"00:03.0 Ethernet controller: display 3D VGA\n Kernel driver in use: xe\n"
        b"0000:00:04.0 3D controller: PRIVATE\n Kernel driver in use: i915\n" + GPU
    ))
    assert invoke(["gpu"], 0, capsys, monkeypatch).strip() == (
        "Graphics drivers: unknown, i915, amdgpu"
    )


def test_count_ignores_blanks(sources, capsys, monkeypatch):
    sources[0].side_effect = None
    sources[0].return_value = child(b"PRIVATE\n  \n"*16)
    assert invoke(["kernel"], 0, capsys, monkeypatch).strip().endswith(": 15")


def test_import_allowlist():
    import ast
    from pathlib import Path

    source = Path(__file__).resolve().parents[2] / "backend" / "diagnostic_cli.py"
    tree = ast.parse(source.read_text())
    assert not any(isinstance(node, ast.ImportFrom) for node in ast.walk(tree))
    assert {a.name for node in ast.walk(tree) if isinstance(node, ast.Import)
            for a in node.names} == {"io", "select", "math", "re", "subprocess", "sys", "time", "psutil"}


@pytest.mark.parametrize("mode", ["ram", "cpu"])
def test_bad_samples_do_not_displace_valid_ones(mode, sources, capsys, monkeypatch):
    bad = [None, SimpleNamespace(info={}), SimpleNamespace(info=None)]
    for value in [None, "PRIVATE", False, -1, float("inf"), float("nan"), 10**500]:
        bad.append(SimpleNamespace(info=dict(pid=1, memory_info=SimpleNamespace(rss=value),
                                             cpu_percent=value)))
    for pid in [None, -1, True, 2**40, "PRIVATE"]:
        bad.append(SimpleNamespace(info=dict(pid=pid, memory_info=SimpleNamespace(rss=10**10),
                                             cpu_percent=900)))
    sources[1].side_effect = lambda fields: [*bad, sample("PRIVATE")]
    out = invoke([mode], 0, capsys, monkeypatch)
    assert out.count("PID ") == 1 and "PID 84201:" in out


@pytest.mark.parametrize("extra", [0, 99999])
def test_limit_and_cleanup(extra, sources, capsys, monkeypatch):
    proc = child(b"x" * (4194304 + extra))
    sources[0].side_effect = lambda *a, **k: proc
    invoke(["kernel"], 2 if extra else 0, capsys, monkeypatch)
    assert sum(c.args[0] for c in proc.stdout.read.call_args_list) == 4194305
    assert proc.stdout.read.call_args.args == (1,)
    proc.stdout.close.assert_called_once()
    proc.wait.assert_called_once()
    assert proc.kill.call_count == bool(extra)


@pytest.mark.parametrize("failure", ["silent", "read", "deadline", "wait", "exit", "interrupt"])
def test_failure_cleanup(failure, sources, capsys, monkeypatch):
    proc = child(GPU)
    sources[0].side_effect = lambda *a, **k: proc
    if failure == "silent":
        monkeypatch.setattr(select, "select", lambda *a: ([], [], []))
    elif failure == "read":
        proc.stdout.read.side_effect = OSError("PRIVATE")
    elif failure == "deadline":
        monkeypatch.setattr(time, "monotonic", Mock(side_effect=[0, 1, 4.1]))
    elif failure == "wait":
        proc.wait.side_effect = [subprocess.TimeoutExpired("PRIVATE", 4), 0]
    elif failure == "exit":
        proc.wait.side_effect = None
        proc.wait.return_value = proc.poll.return_value = 1
    else:
        proc.stdout.read.side_effect = KeyboardInterrupt
    invoke(["gpu"], 130 if failure == "interrupt" else 2, capsys, monkeypatch)
    proc.stdout.close.assert_called_once()
    assert proc.kill.call_count == (failure != "exit")
    assert proc.wait.call_count == (2 if failure == "wait" else 1)
    assert all(0 < call.kwargs["timeout"] <= 4 for call in proc.wait.call_args_list)

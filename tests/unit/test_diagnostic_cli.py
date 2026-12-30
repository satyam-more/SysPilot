"""Exercise the module entry point with synthetic processes and utility responses."""
import runpy
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest


@pytest.fixture
def sources(monkeypatch):
    run = Mock(side_effect=AssertionError("unexpected utility"))
    processes = Mock(side_effect=AssertionError("unexpected process scan"))
    monkeypatch.setattr(subprocess, "run", run)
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
        assert set(fields) == {"pid", "name", "cpu_percent", "memory_info"}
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
    ("kernel", b"PRIVATE\n"*20, "Kernel warning/error lines in the last 15 matching lines: 15"),
    ("kernel", b"", "Kernel warning/error lines in the last 15 matching lines: 0"),
    ("kernel", b"x" * (4*1024*1024+1), None),
])
def test_outputs(kind, data, expected, sources, capsys, monkeypatch):
    run = sources[0]
    run.side_effect = None
    run.return_value = SimpleNamespace(stdout=data)
    out = invoke([kind], 0 if expected else 2, capsys, monkeypatch)
    assert out.strip() == (expected or "")
    assert run.call_count == 1
    call = run.call_args
    assert call.args[0] == (("/usr/bin/lspci", "-k") if kind == "gpu"
                            else ("/usr/bin/dmesg", "--level=err,warn"))
    assert call.kwargs["shell"] is False and call.kwargs["check"]
    assert call.kwargs["timeout"] == 4 and call.kwargs["stderr"] == subprocess.DEVNULL


@pytest.mark.parametrize("kind", ["kernel", "gpu"])
@pytest.mark.parametrize("error", [FileNotFoundError("PRIVATE"), PermissionError("PRIVATE"),
                                  subprocess.TimeoutExpired("PRIVATE", 4),
                                  subprocess.CalledProcessError(1, "PRIVATE")])
def test_unavailable(kind, error, sources, capsys, monkeypatch):
    sources[0].side_effect = error
    invoke([kind], 2, capsys, monkeypatch)

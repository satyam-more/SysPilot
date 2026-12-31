import builtins
import io
import json
import os
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, cgroup


CASES = {
    "get_cgroup_cpu_quota": (
        {"/sys/fs/cgroup/cpu.max": b"250000 100000\n"}, dict(quota_us=250000, period_us=100000),
    ),
    "get_cgroup_memory_limits": (
        {"/sys/fs/cgroup/memory.current": b"16384\n", "/sys/fs/cgroup/memory.high": b"8192\n",
         "/sys/fs/cgroup/memory.max": b"max\n"},
        dict(current_bytes=16384, high_bytes=8192, max_bytes=None),
    ),
    "get_cgroup_task_limit": (
        {"/sys/fs/cgroup/pids.current": b"19\n", "/sys/fs/cgroup/pids.max": b"12\n"},
        dict(current_tasks=19, max_tasks=12),
    ),
    "get_cgroup_cpu_set": (
        {"/sys/fs/cgroup/cpuset.cpus.effective": b"0-3,6,8-10\n"}, dict(effective_cpus=8),
    ),
    "get_cgroup_io_limits": (
        {"/sys/fs/cgroup/io.max": b"8:0 rbps=1024 wbps=max riops=9 wiops=max\n"
                                  b"8:1 wiops=10 riops=max wbps=max rbps=max\n"
                                  b"8:2 rbps=max wbps=max riops=max wiops=max\n"},
        dict(device_rows=3, bandwidth_limited=1, iops_limited=2),
    ),
}


@pytest.fixture
def source(monkeypatch):
    opener = MagicMock()
    monkeypatch.setattr(cgroup, "open", opener, raising=False)
    return opener


@pytest.mark.parametrize("name", CASES)
def test_agent(name, source, monkeypatch):
    inputs, expected = CASES[name]
    streams = [io.BytesIO(data) for data in inputs.values()]
    source.side_effect = streams
    assert agent_tools.execute(name, {}) == {"status": "ok", **expected}
    assert all(stream.closed for stream in streams)
    assert [call.args for call in source.call_args_list] == [(path, "rb") for path in inputs]
    fake = MagicMock()
    monkeypatch.setattr(cgroup, "os", fake)
    for path, call in zip(inputs, source.call_args_list):
        call.kwargs["opener"](path, os.O_WRONLY)
        fake.open.assert_called_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_cli(name, monkeypatch, capsys):
    inputs, expected = CASES[name]
    source = MagicMock(side_effect=[io.BytesIO(data) for data in inputs.values()])
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", ["cgroup", name])
        patch.setattr(builtins, "open", source)
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module(cgroup.__name__, run_name="__main__")
    assert exit_info.value.code == 0
    assert [call.args for call in source.call_args_list] == [(path, "rb") for path in inputs]
    assert json.loads(capsys.readouterr().out) == {"status": "ok", **expected}


@pytest.mark.parametrize("name", CASES)
def test_contract(name, source, capsys):
    assert agent_tools._TOOLS[name]["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in (None, [], {"path": "PRIVATE"}, {"command": "PRIVATE"}):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    for argv in ([], [name, "PRIVATE"], ["PRIVATE"]):
        assert cgroup.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    source.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_error(name, source, error, status, capsys):
    source.side_effect = error("PRIVATE")
    assert cgroup.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("name", CASES)
def test_limits(name, source):
    for data in (b"x" * 65537, b"\xff"):
        source.return_value = io.BytesIO(data)
        assert cgroup.TOOLS[name]() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [
    b"", b"PRIVATE", b"0 10", b"1 0", b"1 2 3", b"1\n2", b"18446744073709551616 1",
])
def test_bad_quota(source, data):
    source.return_value = io.BytesIO(data)
    assert cgroup.get_cgroup_cpu_quota() == {"status": "invalid_or_oversized"}


def test_unlimited_quota(source):
    source.return_value = io.BytesIO(b"max 100000")
    assert cgroup.get_cgroup_cpu_quota() == {"status": "ok", "quota_us": None, "period_us": 100000}


def test_incomplete_memory(source):
    source.side_effect = [io.BytesIO(b"1"), io.BytesIO(b"max"), PermissionError("PRIVATE")]
    assert cgroup.get_cgroup_memory_limits() == {"status": "permission_denied"}


def test_zero_memory_limit(source):
    source.side_effect = [io.BytesIO(b"0"), io.BytesIO(b"max"), io.BytesIO(b"0")]
    assert cgroup.get_cgroup_memory_limits() == {
        "status": "ok", "current_bytes": 0, "high_bytes": None, "max_bytes": 0,
    }


def test_unlimited_tasks(source):
    source.side_effect = [io.BytesIO(b"0"), io.BytesIO(b"max")]
    assert cgroup.get_cgroup_task_limit() == {"status": "ok", "current_tasks": 0, "max_tasks": None}


def test_invalid_tasks(source):
    source.side_effect = [io.BytesIO(b"1"), io.BytesIO(b"-1")]
    assert cgroup.get_cgroup_task_limit() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [b"0-2,2", b"2-1", b"0-", b"4294967296", b"1,,2", b"2,1"])
def test_bad_set(source, data):
    source.return_value = io.BytesIO(data)
    assert cgroup.get_cgroup_cpu_set() == {"status": "invalid_or_oversized"}


def test_empty_set(source):
    source.return_value = io.BytesIO(b"\n")
    assert cgroup.get_cgroup_cpu_set() == {"status": "unavailable"}


@pytest.mark.parametrize("data", [
    b"PRIVATE", b"8:1 rbps=max", b"8:1 rbps=1 rbps=2 riops=max wiops=max",
    b"8:0 rbps=-1 wbps=max riops=max wiops=max",
    b"8:0 rbps=9 wbps=max riops=max wiops=max\n" * 2,
])
def test_bad_io(source, data):
    source.return_value = io.BytesIO(data)
    assert cgroup.get_cgroup_io_limits() == {"status": "invalid_or_oversized"}


def test_no_io_rows(source):
    source.return_value = io.BytesIO(b"")
    assert cgroup.get_cgroup_io_limits() == {
        "status": "ok", "device_rows": 0, "bandwidth_limited": 0, "iops_limited": 0,
    }

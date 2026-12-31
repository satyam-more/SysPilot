import builtins
import io
import json
import os
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, scheduling


CASES = {
    "get_task_churn": (
        {"/proc/stat": b"\nPRIVATE 3\nctxt 123\nprocesses 45\n"},
        dict(context_switches=123, tasks_created=45),
    ),
    "get_cpu_steal": (
        {"/proc/stat": b"cpu  1 2 3 4 5 6 7 8 1 2\ncpu0 99 0 0 0 0 0 0 0"},
        dict(steal_ticks=8, total_ticks=36),
    ),
    "get_runqueue_delay": (
        {"/proc/schedstat": b"version 17\ntimestamp 42\ncpu0 0 0 0 0 0 0 700 12 3\n"
                            b"domain0 PRIVATE\ncpu2 0 0 0 0 0 0 300 8 2\n"},
        dict(queue_wait_ns=20, timeslices=5),
    ),
    "get_realtime_budget": (
        {"/proc/sys/kernel/sched_rt_period_us": b"1000000\n",
         "/proc/sys/kernel/sched_rt_runtime_us": b"950000\n"},
        dict(period_us=1000000, runtime_us=950000),
    ),
    "get_round_robin_slice": (
        {"/proc/sys/kernel/sched_rr_timeslice_ms": b"100\n"}, dict(timeslice_ms=100),
    ),
}


@pytest.fixture
def source(monkeypatch):
    opener = MagicMock()
    monkeypatch.setattr(scheduling, "open", opener, raising=False)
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
    monkeypatch.setattr(scheduling, "os", fake)
    for path, call in zip(inputs, source.call_args_list):
        call.kwargs["opener"](path, os.O_WRONLY)
        fake.open.assert_called_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_cli(name, monkeypatch, capsys):
    inputs, expected = CASES[name]
    source = MagicMock(side_effect=[io.BytesIO(data) for data in inputs.values()])
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", ["scheduling", name])
        patch.setattr(builtins, "open", source)
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module(scheduling.__name__, run_name="__main__")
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
        assert scheduling.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    source.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_error(name, source, error, status, capsys):
    source.side_effect = error("PRIVATE")
    assert scheduling.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("name", CASES)
def test_limits(name, source):
    for data in (b"x" * 65537, b"\xff"):
        source.return_value = io.BytesIO(data)
        assert scheduling.TOOLS[name]() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [
    b"ctxt 1\nctxt 1", b"processes -1", b"ctxt 18446744073709551616", b"ctxt 2 PRIVATE",
])
def test_invalid_churn(data, source):
    source.return_value = io.BytesIO(data)
    assert scheduling.get_task_churn() == {"status": "invalid_or_oversized"}


def test_missing_churn(source):
    source.return_value = io.BytesIO(b"ctxt 2")
    assert scheduling.get_task_churn() == {"status": "unavailable"}


@pytest.mark.parametrize("data", [b"cpu0 1", b"cpu 1", b"cpu 1\ncpu 2"])
def test_bad_cpu(data, source):
    source.return_value = io.BytesIO(data)
    assert scheduling.get_cpu_steal()["status"] != "ok"


@pytest.mark.parametrize("data", [
    b"", b"version 18", b"version 16", b"version 15\ncpu0 1",
    b"version 17\ncpuX 0 0 0 0 0 0 0 0 0",
    b"version 17" + b"\ncpu0 0 0 0 0 0 0 0 0 0" * 2,
])
def test_bad_schedstat(data, source):
    source.return_value = io.BytesIO(data)
    assert scheduling.get_runqueue_delay()["status"] != "ok"


@pytest.mark.parametrize("period,runtime", [(b"0", b"0"), (b"2", b"3"), (b"2", b"-2")])
def test_bad_budget(period, runtime, source):
    source.side_effect = [io.BytesIO(period), io.BytesIO(runtime)]
    assert scheduling.get_realtime_budget()["status"] == "invalid_or_oversized"


def test_unlimited_budget(source):
    source.side_effect = [io.BytesIO(b"100"), io.BytesIO(b"-1")]
    assert scheduling.get_realtime_budget() == {"status": "ok", "period_us": 100, "runtime_us": None}


@pytest.mark.parametrize("data", [b"0", b"-1", b"1" * 33, b"PRIVATE"])
def test_bad_slice(data, source):
    source.return_value = io.BytesIO(data)
    assert scheduling.get_round_robin_slice() == {"status": "invalid_or_oversized"}

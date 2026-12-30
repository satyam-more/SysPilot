import io
import json
from unittest.mock import Mock

import pytest

from backend.mcp_server import agent_tools, performance as perf

PSI = ("some avg10=1.20 avg60=2.00 avg300=0.01 total=100\n"
       "full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
SOME = {"avg10": 1.2, "avg60": 2.0, "avg300": 0.01}
BOTH = {"some": SOME, "full": dict.fromkeys(SOME, 0.0)}
CASES = {
    "get_cpu_pressure": ("/proc/pressure/cpu", PSI, {"some": SOME}),
    "get_memory_pressure": ("/proc/pressure/memory", PSI, BOTH),
    "get_io_pressure": ("/proc/pressure/io", PSI, BOTH),
    "get_cgroup_throttling": (
        "/sys/fs/cgroup/cpu.stat",
        "usage_usec 999\nnr_periods 12\nnr_throttled 2\nthrottled_usec 11\n",
        {"nr_periods": 12, "nr_throttled": 2, "throttled_usec": 11},
    ),
    "get_process_wait_states": (
        "/proc/stat", "cpu 22 33\nprocs_running 12\nprocs_blocked 3\n",
        {"procs_running": 12, "procs_blocked": 3},
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_entry_points(name, monkeypatch, capsys):
    path, sample, expected = CASES[name]
    read = Mock(return_value=sample)
    monkeypatch.setattr(perf, "_read", read)
    assert perf.main([name]) == 0
    read.assert_called_once_with(path)
    result = {"status": "ok", **expected}
    assert json.loads(capsys.readouterr().out) == result
    assert agent_tools.execute(name, {}) == result
    schemas = [s["function"] for s in agent_tools.tool_schemas()]
    schema, = [s for s in schemas if s["name"] == name]
    assert schema["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in ({"path": "PRIVATE"}, [], None, False):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    assert perf.main([name, "PRIVATE"]) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    assert read.call_count == 2


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("data,status", [
    (PermissionError("PRIVATE"), "permission_denied"),
    (FileNotFoundError("PRIVATE"), "unavailable"),
    (b"PRIVATE", "invalid_or_oversized"),
    (b"\xff", "invalid_or_oversized"),
    (b"x" * (perf.LIMIT + 1), "invalid_or_oversized"),
])
def test_failure(name, data, status, monkeypatch, capsys):
    stream = io.BytesIO(data if isinstance(data, bytes) else b"")
    stream.read = Mock(wraps=stream.read)
    opener = Mock(return_value=stream)
    if isinstance(data, Exception):
        opener.side_effect = data
    monkeypatch.setattr(perf, "open", opener, raising=False)
    assert perf.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}
    if isinstance(data, bytes):
        stream.read.assert_called_once_with(perf.LIMIT + 1)
        assert stream.closed


@pytest.mark.parametrize("name", CASES)
def test_duplicate_and_invalid_numbers(name, monkeypatch):
    sample = CASES[name][1]
    for bad in (sample * 2, sample.replace("1", "-1"), sample.replace("1", "9" * 21)):
        monkeypatch.setattr(perf, "_read", lambda _: bad)
        assert perf.TOOLS[name]() == {"status": "invalid_or_oversized"}

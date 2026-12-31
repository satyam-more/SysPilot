import builtins
import io
import json
import os
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, recovery


CASES = {
    "get_hung_task_timeout": (
        {"/proc/sys/kernel/hung_task_timeout_secs": b"120\n"},
        dict(timeout_seconds=120, disabled=False),
    ),
    "get_lockup_watchdog": (
        {"/proc/sys/kernel/watchdog": b"1\n", "/proc/sys/kernel/watchdog_thresh": b"10\n"},
        dict(watchdog_switch=True, threshold_seconds=10),
    ),
    "get_panic_reboot_policy": (
        {"/proc/sys/kernel/panic": b"30\n"}, dict(mode="delayed", delay_seconds=30),
    ),
    "get_crash_kernel_status": (
        {"/sys/kernel/kexec_crash_loaded": b"0\n"}, dict(loaded=False),
    ),
}


@pytest.fixture
def source(monkeypatch):
    opener = MagicMock()
    monkeypatch.setattr(recovery, "open", opener, raising=False)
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
    monkeypatch.setattr(recovery, "os", fake)
    for path, call in zip(inputs, source.call_args_list):
        call.kwargs["opener"](path, os.O_WRONLY)
        fake.open.assert_called_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_cli(name, monkeypatch, capsys):
    inputs, expected = CASES[name]
    source = MagicMock(side_effect=[io.BytesIO(data) for data in inputs.values()])
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", ["recovery", name])
        patch.setattr(builtins, "open", source)
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module(recovery.__name__, run_name="__main__")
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
        assert recovery.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    source.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_error(name, source, error, status, capsys):
    source.side_effect = error("PRIVATE")
    assert recovery.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("name", CASES)
def test_limits(name, source):
    for data in (b"x" * 33, b"\xff"):
        source.return_value = io.BytesIO(data)
        assert recovery.TOOLS[name]() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [
    b"", b"PRIVATE", b"1\n2", b"-1", b"18446744073709551616", b"0" * 33,
])
def test_invalid_timeout(source, data):
    source.return_value = io.BytesIO(data)
    assert recovery.get_hung_task_timeout() == {"status": "invalid_or_oversized"}


def test_disabled_timeout(source):
    source.return_value = io.BytesIO(b"0")
    assert recovery.get_hung_task_timeout() == {"status": "ok", "timeout_seconds": 0, "disabled": True}


def test_watchdog_missing_threshold(source):
    source.side_effect = [io.BytesIO(b"1"), PermissionError("PRIVATE")]
    assert recovery.get_lockup_watchdog() == {"status": "permission_denied"}


def test_zero_threshold(source):
    source.side_effect = [io.BytesIO(b"1"), io.BytesIO(b"0")]
    assert recovery.get_lockup_watchdog() == {
        "status": "ok", "watchdog_switch": True, "threshold_seconds": 0,
    }


def test_unknown_watchdog_flag(source):
    source.return_value = io.BytesIO(b"2")
    assert recovery.get_lockup_watchdog() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("raw,mode,delay", [
    (b"-1", "immediate", 0), (b"0", "wait_indefinitely", None), (b"1", "delayed", 1),
])
def test_reboot_modes(source, raw, mode, delay):
    source.return_value = io.BytesIO(raw)
    assert recovery.get_panic_reboot_policy() == {"status": "ok", "mode": mode, "delay_seconds": delay}


@pytest.mark.parametrize("raw", [b"-2147483649", b"2147483648", b"PRIVATE", b"1 2"])
def test_bad_panic(source, raw):
    source.return_value = io.BytesIO(raw)
    assert recovery.get_panic_reboot_policy() == {"status": "invalid_or_oversized"}


def test_loaded(source):
    source.return_value = io.BytesIO(b"1")
    assert recovery.get_crash_kernel_status() == {"status": "ok", "loaded": True}


@pytest.mark.parametrize("raw", [b"", b"01", b"PRIVATE", b"0\n1"])
def test_bad_capture_flag(source, raw):
    source.return_value = io.BytesIO(raw)
    assert recovery.get_crash_kernel_status() == {"status": "invalid_or_oversized"}

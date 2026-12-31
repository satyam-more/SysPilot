import builtins
import io
import json
import os
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, power


CASES = {
    "get_suspend_mode": (
        {"/sys/power/mem_sleep": b"s2idle [deep]\n"}, dict(selected="deep", options=2),
    ),
    "get_hibernation_policy": (
        {"/sys/power/disk": b"[platform] shutdown reboot suspend test_resume\n"},
        dict(selected="platform", options=5),
    ),
    "get_pcie_aspm_policy": (
        {"/sys/module/pcie_aspm/parameters/policy": b"default performance [powersave] powersupersave \n"},
        dict(selected="powersave", options=4),
    ),
    "get_usb_autosuspend": (
        {"/sys/module/usbcore/parameters/autosuspend": b"2\n"},
        dict(disabled_by_default=False, delay_seconds=2),
    ),
    "get_cpu_idle_governor": (
        {"/sys/devices/system/cpu/cpuidle/current_governor_ro": b"teo\n"}, dict(governor="teo"),
    ),
}


@pytest.fixture
def source(monkeypatch):
    opener = MagicMock()
    monkeypatch.setattr(power, "open", opener, raising=False)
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
    monkeypatch.setattr(power, "os", fake)
    for path, call in zip(inputs, source.call_args_list):
        call.kwargs["opener"](path, os.O_WRONLY)
        fake.open.assert_called_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_cli(name, monkeypatch, capsys):
    inputs, expected = CASES[name]
    source = MagicMock(side_effect=[io.BytesIO(data) for data in inputs.values()])
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", ["power", name])
        patch.setattr(builtins, "open", source)
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module(power.__name__, run_name="__main__")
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
        assert power.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    source.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_error(name, source, error, status, capsys):
    source.side_effect = error("PRIVATE")
    assert power.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("name", CASES)
def test_limits(name, source):
    for data in (b"x" * 257, b"\xff"):
        source.return_value = io.BytesIO(data)
        assert power.TOOLS[name]() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [
    b"", b"[PRIVATE]", b"deep", b"deep [deep]", b"[deep] [s2idle]", b"[deep]\ns2idle", b"[deep",
])
def test_bad_selection(data, source):
    source.return_value = io.BytesIO(data)
    assert power.get_suspend_mode() == {"status": "invalid_or_oversized"}


def test_single_mode(source):
    source.return_value = io.BytesIO(b"[s2idle]")
    assert power.get_suspend_mode() == {"status": "ok", "selected": "s2idle", "options": 1}


def test_disabled_hibernation(source):
    source.return_value = io.BytesIO(b"[disabled]\n")
    assert power.get_hibernation_policy() == {"status": "ok", "selected": "disabled", "options": 1}


def test_unrecognized_disk_mode(source):
    source.return_value = io.BytesIO(b"[shutdown] PRIVATE")
    assert power.get_hibernation_policy() == {"status": "invalid_or_oversized"}


def test_aspm_unknown(source):
    source.return_value = io.BytesIO(b"default [PRIVATE]")
    assert power.get_pcie_aspm_policy() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("raw", [b"-1", b"-7", b"-2147483648"])
def test_negative_usb(raw, source):
    source.return_value = io.BytesIO(raw)
    assert power.get_usb_autosuspend() == {
        "status": "ok", "disabled_by_default": True, "delay_seconds": None,
    }


@pytest.mark.parametrize("raw", [b"2147483648", b"-2147483649", b"PRIVATE", b"1 2"])
def test_bad_usb(raw, source):
    source.return_value = io.BytesIO(raw)
    assert power.get_usb_autosuspend() == {"status": "invalid_or_oversized"}


def test_zero_delay(source):
    source.return_value = io.BytesIO(b"0")
    assert power.get_usb_autosuspend()["delay_seconds"] == 0


@pytest.mark.parametrize("raw,status", [
    (b"none", "unavailable"), (b"PRIVATE", "invalid_or_oversized"), (b"menu", "ok"),
])
def test_governors(raw, status, source):
    source.return_value = io.BytesIO(raw)
    assert power.get_cpu_idle_governor()["status"] == status

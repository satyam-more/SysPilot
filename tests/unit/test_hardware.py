import io
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from backend.mcp_server import agent_tools, hardware as hw

CASES = {
    "get_pci_binding": (
        ["0000:00:01.0", "0000:00:02.0"],
        [b"PCI_SLOT_NAME=0000:00:01.0\nDRIVER=PRIVATE", b"PCI_SLOT_NAME=0000:00:02.0"],
        {"bound": 1, "no_driver_reported": 1},
    ),
    "get_module_states": (
        [], [b"PRIVATE 10 2 - Live 0x123\nx 10 1 - Loading 0x123\ny 1 2 - Unloading 0x123"],
        {"live": 1, "loading": 1, "unloading": 1},
    ),
    "get_usb_errors": ([], [], {"records_scanned": 5, "matches": 1, "limit_reached": False}),
    "get_firmware_warnings": ([], [], {"records_scanned": 5, "matches": 1, "limit_reached": False}),
    "get_drm_activation": (
        ["card0-DP-1", "card0-HDMI-A-1", "card1-DP-2", "card0-eDP-1"],
        [b"connected", b"disabled", b"disconnected", b"unknown", b"connected", b"enabled"],
        {"connected_enabled": 1, "connected_disabled": 1, "disconnected": 1, "unknown": 1},
    ),
}


@pytest.fixture
def fake(monkeypatch):
    os = MagicMock()
    os.open.return_value = 17
    os.scandir.return_value.__enter__.return_value = iter([])
    monkeypatch.setattr(hw, "os", os)
    monkeypatch.setattr(hw, "open", Mock(side_effect=AssertionError), raising=False)
    return os


def entries(fake, names):
    fake.scandir.return_value.__enter__.return_value = iter(SimpleNamespace(name=n) for n in names)


@pytest.mark.parametrize("name", CASES)
def test_contract(name, fake, capsys):
    assert agent_tools._TOOLS[name]["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in (None, [], {"path": "PRIVATE"}, {"command": "PRIVATE"}):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    assert hw.main([name, "PRIVATE"]) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    fake.open.assert_not_called()
    fake.scandir.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("err,status", [
    (PermissionError, "permission_denied"),
    (FileNotFoundError, "unavailable"),
    (ValueError, "invalid_or_oversized"),
])
def test_errors(name, err, status, fake, capsys):
    for fn in (fake.scandir, fake.open, hw.open):
        fn.side_effect = err("PRIVATE")
    assert hw.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}
    assert agent_tools.execute(name, {}) == {"status": status}


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("cli", [True, False])
def test_output(name, cli, fake, capsys):
    names, files, expected = CASES[name]
    entries(fake, names + ["../PRIVATE"])
    hw.open.side_effect = [io.BytesIO(data) for data in files]
    fake.read.side_effect = [
        b"3,1,1,-;usb 1-1: error PRIVATE",
        b"4,2,2,-;Direct firmware load for PRIVATE failed",
        b"6,3,3,-;usb error firmware load failed",
        b"12,4,4,-;usb error firmware load failed",
        b"3,5,5,-;unrelated\n usb error firmware load failed",
        BlockingIOError(),
    ]
    if cli:
        assert hw.main([name]) == 0
        result = json.loads(capsys.readouterr().out)
    else:
        result = agent_tools.execute(name, {})
    assert result == {"status": "ok", **expected}
    assert "PRIVATE" not in str(hw.open.call_args_list)
    if fake.read.called:
        fake.open.assert_called_once_with("/dev/kmsg", hw.FLAGS)
        fake.close.assert_called_once_with(17)


def test_directory_limit(fake):
    entries(fake, ["invalid"] * 513)
    assert hw.get_pci_binding()["status"] == "invalid_or_oversized"


@pytest.mark.parametrize("data", [b"x" * 4097, b"PRIVATE", b"\xff"])
def test_bad_pci(fake, data):
    entries(fake, ["0000:00:01.0"])
    hw.open.side_effect = [io.BytesIO(data)]
    assert hw.get_pci_binding() == {"status": "invalid_or_oversized"}


def test_invalid_module(fake):
    hw.open.side_effect = [io.BytesIO(b"PRIVATE 2 3 - Wrong 0")]
    assert hw.get_module_states() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [b"PRIVATE", OSError("PRIVATE"), BlockingIOError()])
def test_closed_on_failure(fake, data):
    fake.read.side_effect = [data]
    assert hw.get_usb_errors()["status"] != "ok"
    fake.close.assert_called_once_with(17)


def test_record_limit(fake):
    fake.read.return_value = b"3,1,2,-;usb timeout"
    assert hw.get_usb_errors()["limit_reached"]
    assert fake.read.call_count == 256
    fake.read.assert_called_with(17, 8192)


def test_unrelated_firmware_warning(fake):
    fake.read.side_effect = [b"4,1,2,-;firmware version error", BlockingIOError()]
    assert hw.get_firmware_warnings()["matches"] == 0


def test_invalid_activation(fake):
    entries(fake, ["card0-DP-1"])
    hw.open.side_effect = [io.BytesIO(b"connected"), io.BytesIO(b"PRIVATE")]
    assert hw.get_drm_activation() == {"status": "invalid_or_oversized"}

import io
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, reliability as rel

CASES = {
    "get_file_handle_use": (
        {"/proc/sys/fs/file-nr": b"33\t3\t4096\n"}, dict(in_use=30, limit=4096),
    ),
    "get_oom_kills": (
        {"/proc/vmstat": b"PRIVATE 123\n\noom_kill 2\n"}, dict(oom_kills=2),
    ),
    "get_time_sync_marker": ({}, dict(marker_present=True)),
    "get_suspend_outcomes": (
        {"/sys/power/suspend_stats/success": b"3\n", "/sys/power/suspend_stats/fail": b"0\n"},
        dict(success=3, failed=0),
    ),
    "get_pcm_endpoints": (
        {"/proc/asound/pcm": b"00-00: PRIVATE : playback 2 : capture 1\n01-03: PRIVATE : playback 1\n"},
        dict(pcm_entries=2, playback_entries=2, capture_entries=1),
    ),
}


@pytest.fixture
def fake(monkeypatch):
    os = MagicMock()
    os.lstat.return_value = SimpleNamespace(st_mode=0o100644)
    monkeypatch.setattr(rel, "os", os)
    monkeypatch.setattr(rel, "open", MagicMock(), raising=False)
    return os


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("cli", [True, False])
def test_entry(name, cli, fake, capsys):
    inputs, expected = CASES[name]
    streams = [io.BytesIO(data) for data in inputs.values()]
    rel.open.side_effect = streams
    if cli:
        assert rel.main([name]) == 0
        result = json.loads(capsys.readouterr().out)
    else:
        result = agent_tools.execute(name, {})
    assert result == {"status": "ok", **expected}
    assert [c.args for c in rel.open.call_args_list] == [(p, "rb") for p in inputs]
    assert all(s.closed for s in streams)
    if not inputs:
        fake.lstat.assert_called_once_with("/run/systemd/timesync/synchronized")
    else:
        fake.lstat.assert_not_called()


@pytest.mark.parametrize("name", CASES)
def test_contract(name, fake, capsys):
    assert agent_tools._TOOLS[name]["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in (None, [], {"path": "PRIVATE"}, {"command": "PRIVATE"}):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    for argv in ([], [name, "PRIVATE"], ["PRIVATE"]):
        assert rel.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    fake.lstat.assert_not_called()
    rel.open.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("err,status", [
    (PermissionError, "permission_denied"),
    (FileNotFoundError, "unavailable"),
    (ValueError, "invalid_or_oversized"),
])
def test_errors(name, fake, err, status, capsys):
    for fn in (fake.lstat, rel.open):
        fn.side_effect = err("PRIVATE")
    assert rel.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("data", [
    b"", b"PRIVATE", b"1 2 3", b"1 0 0", b"1 0 18446744073709551616",
    b"1 0 -1", b"x" * 129, b"\xff",
])
def test_bad_handles(fake, data):
    rel.open.return_value = io.BytesIO(data)
    assert rel.get_file_handle_use() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [b"oom_kill 1\noom_kill 2", b"oom_kill", b"oom_kill -1"])
def test_invalid_oom(fake, data):
    rel.open.return_value = io.BytesIO(data)
    assert rel.get_oom_kills()["status"] == "invalid_or_oversized"


def test_no_counter(fake):
    rel.open.return_value = io.BytesIO(b"PRIVATE 1")
    assert rel.get_oom_kills() == {"status": "unavailable"}


@pytest.mark.parametrize("mode", [0o120777, 0o040755, 0o010600])
def test_nonregular_marker(fake, mode):
    fake.lstat.return_value.st_mode = mode
    assert rel.get_time_sync_marker() == {"status": "invalid_or_oversized"}
    rel.open.assert_not_called()


def test_incomplete_suspend(fake):
    rel.open.side_effect = [io.BytesIO(b"22"), PermissionError("PRIVATE")]
    assert rel.get_suspend_outcomes() == {"status": "permission_denied"}


@pytest.mark.parametrize("data", [
    b"PRIVATE", b"01-02: PRIVATE", b"00-00: x : playback 1 : playback 1",
    b"01-02: x : capture 0", b"01-02: x : capture -1",
])
def test_bad_audio(fake, data):
    rel.open.return_value = io.BytesIO(data)
    assert rel.get_pcm_endpoints() == {"status": "invalid_or_oversized"}


def test_empty_pcm(fake):
    rel.open.return_value = io.BytesIO(b"")
    assert rel.get_pcm_endpoints() == {
        "status": "ok", "pcm_entries": 0, "playback_entries": 0, "capture_entries": 0,
    }

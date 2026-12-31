import builtins
import io
import json
import os
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, fs_accounting


CASES = {
    "get_dentry_cache": (
        {"/proc/sys/fs/dentry-state": b"128\t34\t45\t0\t12\t0\n"},
        dict(allocated=128, unused=34, negative=12),
    ),
    "get_aio_capacity": (
        {"/proc/sys/fs/aio-nr": b"10\n", "/proc/sys/fs/aio-max-nr": b"65536\n"},
        dict(reserved_events=10, max_events=65536),
    ),
    "get_inotify_limits": (
        {"/proc/sys/fs/inotify/max_user_watches": b"8192\n",
         "/proc/sys/fs/inotify/max_user_instances": b"128\n",
         "/proc/sys/fs/inotify/max_queued_events": b"16384\n"},
        dict(watches_per_user=8192, instances_per_user=128, events_per_instance=16384),
    ),
    "get_quota_cache": (
        {"/proc/sys/fs/quota/allocated_dquots": b"9", "/proc/sys/fs/quota/free_dquots": b"0"},
        dict(allocated_records=9, free_records=0),
    ),
    "get_file_refaults": (
        {"/proc/vmstat": b"\nPRIVATE 100\nworkingset_activate_file 3\nworkingset_refault_file 14\n"},
        dict(file_refaults=14, file_activations=3),
    ),
}


@pytest.fixture
def source(monkeypatch):
    opener = MagicMock()
    monkeypatch.setattr(fs_accounting, "open", opener, raising=False)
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
    monkeypatch.setattr(fs_accounting, "os", fake)
    for path, call in zip(inputs, source.call_args_list):
        call.kwargs["opener"](path, os.O_WRONLY)
        fake.open.assert_called_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_cli(name, monkeypatch, capsys):
    inputs, expected = CASES[name]
    source = MagicMock(side_effect=[io.BytesIO(data) for data in inputs.values()])
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", ["fs_accounting", name])
        patch.setattr(builtins, "open", source)
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module(fs_accounting.__name__, run_name="__main__")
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
        assert fs_accounting.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    source.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_error(name, source, error, status, capsys):
    source.side_effect = error("PRIVATE")
    assert fs_accounting.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("name", CASES)
def test_limits(name, source):
    for data in (b"x" * 65537, b"\xff"):
        source.return_value = io.BytesIO(data)
        assert fs_accounting.TOOLS[name]() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("data", [
    b"", b"1 2", b"1 2 3 4 5 6 7", b"1 2 3 4 -5 6", b"1 2 3 4 PRIVATE 6",
    b"18446744073709551616 2 3 4 5 6", b"0 0 0 0 0 0".ljust(129),
])
def test_bad_dentry(source, data):
    source.return_value = io.BytesIO(data)
    assert fs_accounting.get_dentry_cache() == {"status": "invalid_or_oversized"}


def test_aio_missing_limit(source):
    source.side_effect = [io.BytesIO(b"123"), FileNotFoundError("PRIVATE")]
    assert fs_accounting.get_aio_capacity() == {"status": "unavailable"}


def test_aio_zero(source):
    source.side_effect = [io.BytesIO(b"0"), io.BytesIO(b"0")]
    assert fs_accounting.get_aio_capacity() == {"status": "ok", "reserved_events": 0, "max_events": 0}


@pytest.mark.parametrize("last", [b"PRIVATE", b"1 2", b"-1", b"1" * 129])
def test_bad_queue(source, last):
    source.side_effect = [io.BytesIO(b"1"), io.BytesIO(b"2"), io.BytesIO(last)]
    assert fs_accounting.get_inotify_limits() == {"status": "invalid_or_oversized"}


def test_quota_denied(source):
    source.side_effect = [io.BytesIO(b"7"), PermissionError("PRIVATE")]
    assert fs_accounting.get_quota_cache() == {"status": "permission_denied"}


@pytest.mark.parametrize("data", [
    b"workingset_activate_file 2\nworkingset_activate_file 3",
    b"workingset_refault_file PRIVATE", b"workingset_refault_file 1 2",
])
def test_bad_refault(source, data):
    source.return_value = io.BytesIO(data)
    assert fs_accounting.get_file_refaults() == {"status": "invalid_or_oversized"}


def test_old_kernel(source):
    source.return_value = io.BytesIO(b"workingset_refault 1\nworkingset_activate 2")
    assert fs_accounting.get_file_refaults() == {"status": "unavailable"}

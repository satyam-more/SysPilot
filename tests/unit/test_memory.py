import builtins
import io
import json
import os
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, memory


CASES = {
    "get_memory_commit": (
        "/proc/meminfo", b"Committed_AS: 17 kB\nCommitLimit: 8 kB\n",
        dict(committed_kib=17, commit_limit_kib=8),
    ),
    "get_swap_activity": (
        "/proc/vmstat", b"pswpin 17\npswpout 0\n", dict(pages_in=17, pages_out=0),
    ),
    "get_slab_usage": (
        "/proc/meminfo", b"SUnreclaim: 0 kB\nSReclaimable: 17 kB\n",
        dict(reclaimable_kib=17, unreclaimable_kib=0),
    ),
    "get_hugepage_pool": (
        "/proc/meminfo",
        b"HugePages_Total: 17\nHugePages_Free: 5\nHugePages_Rsvd: 4\nHugePages_Surp: 1\n",
        dict(total_pages=17, free_pages=5, reserved_pages=4, surplus_pages=1),
    ),
    "get_writeback_backlog": (
        "/proc/meminfo", b"Dirty: 17 kB\nWriteback: 0 kB\n",
        dict(dirty_kib=17, writeback_kib=0),
    ),
}


@pytest.fixture
def source(monkeypatch):
    opener = MagicMock()
    monkeypatch.setattr(memory, "open", opener, raising=False)
    return opener


@pytest.mark.parametrize("name", CASES)
def test_agent(name, source, monkeypatch):
    path, data, expected = CASES[name]
    stream = io.BytesIO(b"\nPRIVATE 73\n" + data)
    source.return_value = stream
    assert agent_tools.execute(name, {}) == {"status": "ok", **expected}
    assert stream.closed
    assert source.call_args.args == (path, "rb")
    fake = MagicMock()
    monkeypatch.setattr(memory, "os", fake)
    source.call_args.kwargs["opener"](path, os.O_WRONLY)
    fake.open.assert_called_once_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_cli(name, monkeypatch, capsys):
    path, data, expected = CASES[name]
    source = MagicMock(return_value=io.BytesIO(data))
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", ["memory", name])
        patch.setattr(builtins, "open", source)
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module(memory.__name__, run_name="__main__")
    assert exit_info.value.code == 0
    assert source.call_args.args == (path, "rb")
    assert json.loads(capsys.readouterr().out) == {"status": "ok", **expected}


@pytest.mark.parametrize("name", CASES)
def test_contract(name, source, capsys):
    assert agent_tools._TOOLS[name]["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in (None, [], {"path": "PRIVATE"}, {"command": "PRIVATE"}):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    for argv in ([], [name, "PRIVATE"], ["PRIVATE"]):
        assert memory.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    source.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_error(name, source, error, status, capsys):
    source.side_effect = error("PRIVATE")
    assert memory.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("name", CASES)
def test_limits(name, source):
    _, data, expected = CASES[name]
    key = data.split()[0]
    for bad in (data * 2, b"\xff", key, key + b" 123 PRIVATE", data.ljust(65537),
                data.replace(b"17", b"-1"), data.replace(b"17", b"18446744073709551616")):
        source.return_value = io.BytesIO(bad)
        assert memory.TOOLS[name]() == {"status": "invalid_or_oversized"}
    source.return_value = io.BytesIO(data.ljust(65536))
    assert memory.TOOLS[name]() == {"status": "ok", **expected}
    source.return_value = io.BytesIO(data.splitlines()[0])
    assert memory.TOOLS[name]() == {"status": "unavailable"}

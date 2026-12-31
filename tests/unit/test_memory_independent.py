"""Independent fixture-only checks for the memory accounting boundary."""
import io
import json
import os
from unittest.mock import Mock

import pytest
from backend.mcp_server import memory, agent_tools

CASES = [
 ("get_memory_commit", "/proc/meminfo", (("CommitLimit:", "commit_limit_kib"), ("Committed_AS:", "committed_kib")), " kB"),
 ("get_swap_activity", "/proc/vmstat", (("pswpout", "pages_out"), ("pswpin", "pages_in")), ""),
 ("get_slab_usage", "/proc/meminfo", (("SUnreclaim:", "unreclaimable_kib"), ("SReclaimable:", "reclaimable_kib")), " kB"),
 ("get_hugepage_pool", "/proc/meminfo", (("HugePages_Surp:", "surplus_pages"), ("HugePages_Rsvd:", "reserved_pages"), ("HugePages_Free:", "free_pages"), ("HugePages_Total:", "total_pages")), ""),
 ("get_writeback_backlog", "/proc/meminfo", (("Writeback:", "writeback_kib"), ("Dirty:", "dirty_kib")), " kB"),
]

class Stream(io.BytesIO):
    def read(self, size=-1):
        assert size == 65537
        return super().read(size)

def fixture(case, values):
    return "".join(f"{key}\t{value}{case[3]}\n" for (key, _), value in zip(case[2], values)).encode()

@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("value", ["0", "18446744073709551615", "00000000000000000001"])
def test_independent_boundary_and_privacy(case, value, monkeypatch, capsys):
    name, path, fields, _ = case
    data = b"\nSecretUnrelatedCounter: private@example.invalid\n" + fixture(case, [value]*len(fields))
    mock = Mock(side_effect=lambda *a, **kw: Stream(data))
    monkeypatch.setattr(memory, "open", mock, raising=False)
    assert memory.main([name]) == 0
    assert json.loads(capsys.readouterr().out) == {"status":"ok", **{field:int(value) for _,field in fields}}
    args, kwargs = mock.call_args
    assert args == (path, "rb")
    safe_open = Mock(return_value=42)
    monkeypatch.setattr(memory.os, "open", safe_open)
    assert kwargs["opener"](path, os.O_RDWR | os.O_CREAT) == 42
    safe_open.assert_called_once_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)

@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("bad", ["+1", "1.0", "0x1", "1e3", "1_000", "999999999999999999999", "1 extra"])
def test_independent_malformed(case, bad, monkeypatch):
    data = fixture(case, [bad] + ["5"]*(len(case[2])-1))
    monkeypatch.setattr(memory,"open", Mock(return_value=Stream(data)), raising=False)
    assert memory.TOOLS[case[0]]() == {"status":"invalid_or_oversized"}

@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("error,status", [(IsADirectoryError,"unavailable"),(TimeoutError,"unavailable"),(PermissionError,"permission_denied")])
def test_independent_failure_read(case,error,status,monkeypatch):
    stream = Stream()
    monkeypatch.setattr(stream,"read",Mock(side_effect=error("PRIVATE_TOKEN")))
    monkeypatch.setattr(memory,"open",Mock(return_value=stream),raising=False)
    assert agent_tools.execute(case[0],{}) == {"status":status}
    assert stream.closed

@pytest.mark.parametrize("case", CASES)
def test_independent_exact_keys_and_incomplete(case, monkeypatch):
    values = fixture(case, ["3"]*(len(case[2])-1))
    source = Mock(return_value=Stream(values + b"Private: 4\n"))
    monkeypatch.setattr(memory,"open",source,raising=False)
    assert memory.TOOLS[case[0]]() == {"status":"unavailable"}
    source.reset_mock()
    assert agent_tools.execute(case[0],{"override":"/etc/shadow"}) == {"error":"Expected an empty object"}
    source.assert_not_called()

"""Every collector call uses a private synthetic root or a stub."""
import json
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from backend.mcp_server import agent_tools, cpu_mitigation as cpu, sysagent, system_report
from tests.unit.test_system_harness import ask, call, text

NAME = "get_cpu_mitigation_status"
FILES = ("spectre_v1", "spectre_v2", "meltdown", "spec_store_bypass", "l1tf",
         "mds", "tsx_async_abort", "itlb_multihit", "retbleed", "mmio_stale_data")


@pytest.fixture
def root(tmp_path, monkeypatch):
    path = tmp_path/"sys/devices/system/cpu/vulnerabilities"
    path.mkdir(parents=True)
    opened = set()
    def open_fixture(part, flags, *, dir_fd):
        assert flags & os.O_NOFOLLOW
        if dir_fd is None:
            assert part == "/"
            part = tmp_path
        else:
            assert dir_fd in opened
            assert part in ("sys", "devices", "system", "cpu", "vulnerabilities", *FILES)
        fd = os.open(part, flags, dir_fd=dir_fd)
        opened.add(fd)
        return fd

    def close(fd):
        opened.remove(fd)
        os.close(fd)

    monkeypatch.setattr(cpu, "os", SimpleNamespace(
        open=open_fixture, close=close, read=os.read, fstat=os.fstat,
        O_RDONLY=os.O_RDONLY, O_DIRECTORY=os.O_DIRECTORY, O_NOFOLLOW=os.O_NOFOLLOW,
        O_NONBLOCK=os.O_NONBLOCK))
    yield path
    assert not opened


@pytest.mark.parametrize("line,label", [
    (b"Not affected\n", "not_affected"), (b"Vulnerable", "vulnerable"),
    (b"Vulnerable: detail", "vulnerable"),
    (b"Mitigation: Clear CPU buffers; SMT vulnerable", "vulnerable"),
    (b"Mitigation: PTI", "mitigated"), (b"Mitigation: unknown", "unknown"),
    (b"Mitigation:   ", "unknown"), (b"Unknown", "unknown"), (b"", "unknown"),
    (b"Not affected\nVulnerable", "unknown"), (b"Not affected\0", "unknown"),
    (b"Mitigation: \xff", "unknown"), (b"Mitigation: "+b"x"*1012, "mitigated"),
    (b"Mitigation: "+b"x"*1013, "unknown"), (b"Not affected?", "unknown"),
])
def test_label(line, label):
    assert cpu._classify(line) == label


def test_registry(root):
    schemas = {s["function"]["name"]: s["function"] for s in agent_tools.tool_schemas()}
    assert len(schemas) == 103
    assert sysagent.EXCLUDED == {"propose_file_write", "propose_action", "generate_fix_guide"}
    assert len(schemas.keys() - sysagent.EXCLUDED) == 100 and "get_large_files" not in schemas
    assert schemas[NAME]["parameters"] == {"type": "object", "properties": {}, "additionalProperties": False}
    for args in ({"path": "fixture"}, {"limit": 1}, [], None):
        assert "error" in agent_tools.execute(NAME, args)
    assert "error" in agent_tools.execute("get_large_files", {})
    assert cpu._CHECKS == FILES
    for filename, data in zip(FILES, [b"Not affected", b"Vulnerable", b"Mitigation: PRIVATE",
                                      b"malformed", b"Mitigation: "+b"z"*2000]):
        (root/filename).write_bytes(data)
    (root/FILES[5]).symlink_to(root/FILES[0])
    (root/FILES[6]).mkdir()
    assert agent_tools.execute(NAME, {}) == {
        "status": "ok", "not_affected": 1, "mitigated": 1, "vulnerable": 1,
        "unknown": 2, "unavailable": 5}


@pytest.mark.parametrize("failure", ["directory", "permission", "missing", "io"])
def test_unavailable(root, failure):
    if failure == "directory":
        other = root.rename(root.with_name("fixture"))
        (other/FILES[0]).write_bytes(b"Not affected")
        root.symlink_to(other)
    if failure == "permission":
        cpu.os.open = Mock(side_effect=PermissionError("PRIVATE"))
    if failure == "io":
        (root/FILES[0]).write_bytes(b"Not affected")
        cpu.os.read = Mock(side_effect=OSError("PRIVATE"))
    result = agent_tools.execute(NAME, {})
    assert result["status"] == "unavailable" and result["unavailable"] == 10
    answer, valid = system_report.render(NAME, result, "", "")
    assert not valid and "10 unavailable" in answer and "PRIVATE" not in answer


def test_fragmented(root):
    (root/FILES[0]).touch()
    cpu.os.read = Mock(side_effect=[b"Not affected", b"X"])
    assert cpu.get_cpu_mitigation_status()["unknown"] == 1
    assert [c.args[1] for c in cpu.os.read.call_args_list] == [1025, 1]


@pytest.mark.parametrize("change", [{"unknown": True}, {"unavailable": "PRIVATE"}, {"unknown": -1},
                                    {"unknown": 11}, {"mitigated": 1}, {"status": "unavailable"}])
def test_invalid_projection(change):
    with pytest.raises(ValueError):
        cpu.describe(dict(status="ok", mitigated=10, unknown=0, not_affected=0,
                          unavailable=0, vulnerable=0) | change)


@pytest.mark.asyncio
@pytest.mark.parametrize("sample", [b"Mitigation: PRIVATE", b"Vulnerable: PRIVATE", b"PRIVATE"])
async def test_ask(root, monkeypatch, sample):
    for filename in FILES:
        (root/filename).write_bytes(sample)
    provider = Mock(generate=AsyncMock(side_effect=[call(NAME), text()]))
    monkeypatch.setattr(sysagent.provider_registry, "capture_selection", lambda: (1, provider))
    monkeypatch.setattr(sysagent.provider_registry, "selection_revision", lambda: 1)
    response = await ask()
    assert response.status_code == 200
    body = response.json()
    assert body["tool_calls"] == [{"tool": NAME}] and body["pending_action"] is None
    assert "detect malware" in body["answer"]
    if sample.startswith(b"Vulnerable"):
        assert "10 vulnerable" in body["answer"] and "microcode" in body["answer"]
    messages = provider.generate.await_args.kwargs["messages"]
    assert json.loads(messages[-1]["content"]) == {"measurements_available": True}
    assert "PRIVATE" not in json.dumps(messages) + response.text
    assert all(s not in json.dumps(messages) for s in (*FILES, "/sys/", "10 vulnerable"))

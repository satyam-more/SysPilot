import json
import os
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, policy

CASES = {
    "get_aslr_policy": ("/proc/sys/kernel/randomize_va_space", {
        "0": "disabled",
        "1": "partial",
        "2": "includes_heap",
    }),
    "get_lockdown_policy": ("/sys/kernel/security/lockdown", {
        "[none] integrity confidentiality": "none",
        "none [integrity] confidentiality": "integrity",
        "none integrity [confidentiality]": "confidentiality",
    }),
    "get_selinux_policy": ("/sys/fs/selinux/enforce", {
        "0": "permissive",
        "1": "enforcing",
    }),
    "get_yama_policy": ("/proc/sys/kernel/yama/ptrace_scope", {
        "0": "classic",
        "1": "restricted",
        "2": "admin_only",
        "3": "no_attach",
    }),
    "get_unprivileged_bpf_policy": ("/proc/sys/kernel/unprivileged_bpf_disabled", {
        "0": "allowed_by_setting",
        "1": "disabled_until_reboot",
        "2": "disabled_reversible",
    }),
}


@pytest.fixture
def source(monkeypatch):
    stream = MagicMock()
    stream.__enter__.return_value = stream
    monkeypatch.setattr(policy, "open", MagicMock(return_value=stream), raising=False)
    return stream


@pytest.mark.parametrize("name", CASES)
def test_modes(name, source, capsys, monkeypatch):
    path, modes = CASES[name]
    fake_os = MagicMock()
    monkeypatch.setattr(policy, "os", fake_os)
    for raw, mode in modes.items():
        expected = {"status": "ok", "mode": mode}
        source.read.return_value = raw.encode()
        assert agent_tools.execute(name, {}) == expected
        source.read.return_value += b"\n"
        assert policy.main([name]) == 0
        assert json.loads(capsys.readouterr().out) == expected
        assert policy.open.call_args.args == (path, "rb")
        policy.open.call_args.kwargs["opener"](path, os.O_WRONLY)
        fake_os.open.assert_called_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        source.read.assert_called_with(129)
    assert source.__exit__.call_count == len(modes) * 2


@pytest.mark.parametrize("name", CASES)
def test_schema(name, source, capsys):
    assert agent_tools._TOOLS[name]["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in (None, [], {"path": "PRIVATE"}, {"mode": "PRIVATE"}):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    for argv in ([], [name, "PRIVATE"], ["PRIVATE"]):
        assert policy.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    policy.open.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("raw", [
    b"", b"PRIVATE", b"1\nPRIVATE", b"0\n\n", b"9", b"\xff",
    b"[none] [integrity] confidentiality", b"x" * 129,
])
def test_invalid(name, raw, source, capsys):
    source.read.return_value = raw
    assert policy.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_failures(name, source, error, status):
    source.read.side_effect = error("PRIVATE")
    assert agent_tools.execute(name, {}) == {"status": status}
    source.__exit__.assert_called_once()


@pytest.mark.parametrize("name", CASES)
def test_missing(name, source):
    policy.open.side_effect = FileNotFoundError("PRIVATE")
    assert policy.TOOLS[name]() == {"status": "unavailable"}

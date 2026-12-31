import builtins
import io
import json
import os
import runpy
import sys
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, queues


CASES = {
    "get_listen_queue": (
        {"/proc/net/netstat": b"IpExt: OTHER\nTcpExt: ListenDrops PRIVATE ListenOverflows\n"
                              b"TcpExt: 17 998 4\n"},
        dict(listen_overflows=4, listen_drops=17),
    ),
    "get_udp_buffer_errors": (
        {"/proc/net/snmp": b"UdpLite: OTHER\nUdp: PRIVATE RcvbufErrors SndbufErrors\n"
                           b"Udp: 998 17 0\n"},
        dict(receive_buffer_errors=17, send_buffer_errors=0),
    ),
    "get_ipv4_reassembly": (
        {"/proc/net/snmp": b"Ip: ReasmOKs ReasmFails PRIVATE ReasmReqds\nIp: 17 2 998 42\n"},
        dict(fragments_received=42, datagrams_reassembled=17, reassembly_failures=2),
    ),
    "get_tcp_memory_pressure": (
        {"/proc/net/netstat": b"TcpExt: TCPRcvQDrop PRIVATE TCPMemoryPressures\nTcpExt: 17 998 2\n"},
        dict(memory_pressure_events=2, receive_queue_drops=17),
    ),
    "get_softnet_backlog": (
        {"/proc/net/softnet_stat": b"000000a0 00000001 0000000B PRIVATE\n"
                                   b"00000010 00000002 00000000 00000000\n"},
        dict(processed=176, backlog_drops=3, time_squeeze=11),
    ),
}


@pytest.fixture
def source(monkeypatch):
    opener = MagicMock()
    monkeypatch.setattr(queues, "open", opener, raising=False)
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
    monkeypatch.setattr(queues, "os", fake)
    for path, call in zip(inputs, source.call_args_list):
        call.kwargs["opener"](path, os.O_WRONLY)
        fake.open.assert_called_with(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_cli(name, monkeypatch, capsys):
    inputs, expected = CASES[name]
    source = MagicMock(side_effect=[io.BytesIO(data) for data in inputs.values()])
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", ["queues", name])
        patch.setattr(builtins, "open", source)
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module(queues.__name__, run_name="__main__")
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
        assert queues.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    source.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("error,status", [
    (PermissionError, "permission_denied"), (FileNotFoundError, "unavailable"),
    (BlockingIOError, "unavailable"),
])
def test_error(name, source, error, status, capsys):
    source.side_effect = error("PRIVATE")
    assert queues.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("name", CASES)
def test_limits(name, source):
    for data in (b"x" * 65537, b"\xff"):
        source.return_value = io.BytesIO(data)
        assert queues.TOOLS[name]() == {"status": "invalid_or_oversized"}


@pytest.mark.parametrize("name", [name for name in CASES if name != "get_softnet_backlog"])
@pytest.mark.parametrize("fault", ["missing", "partial", "duplicate", "short", "negative", "overflow"])
def test_table_failures(name, fault, source):
    inputs, _ = CASES[name]
    header, values = next(iter(inputs.values())).splitlines()[-2:]
    prefix = header.split()[0]
    sample = {
        "missing": b"PRIVATE",
        "partial": prefix + b" Other\n" + prefix + b" 1",
        "duplicate": header + b" PRIVATE\n" + values + b" 0",
        "short": header + b"\n" + values + b" 0",
        "negative": header + b"\n" + values.replace(b"17", b"-1"),
        "overflow": header + b"\n" + values.replace(b"17", b"18446744073709551616"),
    }[fault]
    source.return_value = io.BytesIO(sample)
    status = "unavailable" if fault in ("missing", "partial") else "invalid_or_oversized"
    assert queues.TOOLS[name]() == {"status": status}


@pytest.mark.parametrize("data", [b"PRIVATE", b"00000000 gg 00000000", b"1 2 3"])
def test_bad_softnet(source, data):
    source.return_value = io.BytesIO(data)
    assert queues.get_softnet_backlog() == {"status": "invalid_or_oversized"}


def test_empty_softnet(source):
    source.return_value = io.BytesIO(b"")
    assert queues.get_softnet_backlog() == {"status": "unavailable"}

import errno
import io
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, network as net

CASES = {
    "get_link_states": (
        "/sys/class/net/PRIVATE/operstate", "up\n",
        dict(up=1, down=0, lowerlayerdown=0, dormant=0, testing=0, unknown=0, notpresent=0),
    ),
    "get_packet_faults": (
        "/proc/net/dev",
        "Inter-| Receive | Transmit\n"
        " face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed\n"
        " lo: 0 0 7 7 0 0 0 0 0 0 7 7 0 0 0 0\n"
        " PRIVATE: 0 0 1 2 0 0 0 0 0 0 3 4 0 0 0 0\n",
        dict(rx_errors=1, rx_drops=2, tx_errors=3, tx_drops=4),
    ),
    "get_ipv4_defaults": (
        "/proc/net/route",
        "Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\n"
        "PRIVATE 00000000 01020304 0003 0 0 0 00000000 0 0 0\n"
        "PRIVATE 00000000 00000000 0201 0 0 0 00000000 0 0 0\n"
        "PRIVATE 00000000 00000000 0000 0 0 0 00000000 0 0 0\n"
        "PRIVATE 00000000 00000000 0001 0 0 0 00FFFFFF 0 0 0\n",
        dict(defaults=3, up_nonreject=1),
    ),
    "get_resolver_config": (
        "/etc/resolv.conf",
        "search PRIVATE\nnameserver ::1 # PRIVATE\nnameserver 192.0.2.3\nnameserver PRIVATE\n",
        dict(literal_entries=2, loopback=1, unsupported=1),
    ),
    "get_tcp_retransmissions": (
        "/proc/net/snmp", "Tcp: AttemptFails MaxConn RetransSegs\nTcp: 8 -1 42\n",
        dict(retransmitted_segments=42, failed_attempts=8),
    ),
}


@pytest.fixture
def fake(monkeypatch):
    os = MagicMock()
    os.readlink.side_effect = OSError(errno.EINVAL, "PRIVATE")
    os.scandir.return_value.__enter__.return_value = [SimpleNamespace(name="lo"),
                                                       SimpleNamespace(name="PRIVATE")]
    monkeypatch.setattr(net, "os", os)
    monkeypatch.setattr(net, "open", MagicMock(), raising=False)
    return os


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("cli", [True, False])
def test_output(fake, name, cli, capsys):
    path, data, expected = CASES[name]
    net.open.return_value = io.BytesIO(data.encode())
    if cli:
        assert net.main([name]) == 0
        result = json.loads(capsys.readouterr().out)
    else:
        result = agent_tools.execute(name, {})
    assert result == {"status": "ok", **expected}
    assert net.open.call_args.args == (path, "rb")
    assert net.open.return_value.closed


@pytest.mark.parametrize("name", CASES)
def test_schema(fake, name, capsys):
    assert agent_tools._TOOLS[name]["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in ([], None, {"path": "PRIVATE"}, {"host": "PRIVATE"}):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    assert net.main([name, "PRIVATE"]) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    net.open.assert_not_called()
    fake.readlink.assert_not_called()
    fake.scandir.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("data,status", [
    (PermissionError("PRIVATE"), "permission_denied"),
    (FileNotFoundError("PRIVATE"), "unavailable"),
    (b"\xff", "invalid_or_oversized"),
    (b"x" * 65537, "invalid_or_oversized"),
])
def test_error(fake, name, data, status, capsys):
    if isinstance(data, bytes):
        net.open.return_value = io.BytesIO(data)
    else:
        net.open.side_effect = data
    assert net.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("entry", [".", "..", "../PRIVATE", "x" * 16])
def test_unsafe_link(fake, entry):
    fake.scandir.return_value.__enter__.return_value = [SimpleNamespace(name=entry)]
    assert net.get_link_states() == {"status": "invalid_or_oversized"}
    net.open.assert_not_called()


def test_limit(fake):
    fake.scandir.return_value.__enter__.return_value = [SimpleNamespace(name="lo")] * 257
    assert net.get_link_states() == {"status": "invalid_or_oversized"}


def test_bad_packet_count(fake):
    sample = CASES["get_packet_faults"][1].replace("1 2", "-1 2")
    net.open.return_value = io.BytesIO(sample.encode())
    assert net.get_packet_faults()["status"] == "invalid_or_oversized"


def test_bad_route(fake):
    sample = CASES["get_ipv4_defaults"][1].replace("0003", "PRIVATE")
    net.open.return_value = io.BytesIO(sample.encode())
    assert net.get_ipv4_defaults()["status"] == "invalid_or_oversized"


def test_unknown_symlink(fake):
    fake.readlink.side_effect = None
    fake.readlink.return_value = "/run/../PRIVATE"
    assert net.get_resolver_config() == {"status": "unavailable"}
    net.open.assert_not_called()


def test_stub(fake):
    fake.readlink.side_effect = None
    fake.readlink.return_value = "../run/systemd/resolve/stub-resolv.conf"
    net.open.return_value = io.BytesIO(b"nameserver 127.0.0.53")
    assert net.get_resolver_config()["loopback"] == 1
    assert net.open.call_args.args[0] == "/run/systemd/resolve/stub-resolv.conf"


@pytest.mark.parametrize("sample", [b"", b"Tcp: RetransSegs\nTcp: 9", b"Tcp: a a\nTcp: 2 3"])
def test_incomplete_tcp(fake, sample):
    net.open.return_value = io.BytesIO(sample)
    assert net.get_tcp_retransmissions() == {"status": "invalid_or_oversized"}

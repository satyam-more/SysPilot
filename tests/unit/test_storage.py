import io
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.mcp_server import agent_tools, storage as st

CASES = {
    "get_root_inodes": ("/", "", dict(total=80, free=20, used_percent=75.0)),
    "get_readonly_mounts": (
        "/proc/self/mountinfo",
        "1 0 0:1 / /PRIVATE ro,nodev - ext4 PRIVATE rw\n2 0 0:2 / / rw - tmpfs PRIVATE ro",
        dict(mounts=2, read_only=1),
    ),
    "get_md_redundancy": (
        "/proc/mdstat",
        "Personalities : [raid1]\nPRIVATE : active raid1\n  13 blocks [2/1] [U_]\n"
        "  14 blocks [2/2] [UU]\n  11 blocks super 1.2",
        dict(slot_maps=2, maps_missing_members=1),
    ),
    "get_filesystem_errors": (
        "/dev/kmsg", "", dict(records_scanned=5, matches=2, limit_reached=False),
    ),
    "get_block_io_timing": (
        "/proc/diskstats",
        "8 0 PRIVATE 2 0 3 7 4 0 4 10 0 0 0\n8 1 PRIVATE 2 0 3 5 0 0 0 0 0 0 0",
        dict(mean_read_ms=3.0, mean_write_ms=2.5),
    ),
}


@pytest.fixture
def fake(monkeypatch):
    os = MagicMock()
    os.statvfs.return_value = SimpleNamespace(f_files=80, f_ffree=20)
    monkeypatch.setattr(st, "os", os)
    monkeypatch.setattr(st, "open", MagicMock(), raising=False)
    monkeypatch.setattr(st.hardware, "os", os)
    os.open.return_value = 17
    os.read.side_effect = [
        b"3,1,1,-;EXT4-fs error PRIVATE", b"4,2,2,-;XFS metadata corruption PRIVATE",
        b"3,3,3,-;unrelated error", b"3,4,4,-;btrfs mounted",
        b"6,5,5,-;ext4-fs failed", BlockingIOError(),
    ]
    return os


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("cli", [True, False])
def test_entry(name, cli, fake, capsys):
    path, data, expected = CASES[name]
    st.open.return_value = io.BytesIO(data.encode())
    if cli:
        assert st.main([name]) == 0
        result = json.loads(capsys.readouterr().out)
    else:
        result = agent_tools.execute(name, {})
    assert result == {"status": "ok", **expected}
    if path == "/":
        fake.statvfs.assert_called_once_with("/")
    elif path == "/dev/kmsg":
        fake.open.assert_called_once_with(path, st.hardware.FLAGS)
        fake.close.assert_called_once_with(17)
    else:
        assert st.open.call_args.args == (path, "rb")
        assert st.open.return_value.closed


@pytest.mark.parametrize("name", CASES)
def test_contract(name, fake, capsys):
    assert agent_tools._TOOLS[name]["parameters"] == {
        "type": "object", "properties": {}, "additionalProperties": False,
    }
    for args in (None, [], {"path": "PRIVATE"}, {"device": "PRIVATE"}):
        assert agent_tools.execute(name, args) == {"error": "Expected an empty object"}
    for argv in ([], [name, "PRIVATE"], ["PRIVATE"]):
        assert st.main(argv) == 2
    assert "PRIVATE" not in capsys.readouterr().err
    fake.statvfs.assert_not_called()
    fake.open.assert_not_called()
    st.open.assert_not_called()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("err,status", [
    (PermissionError, "permission_denied"),
    (FileNotFoundError, "unavailable"),
    (ValueError, "invalid_or_oversized"),
])
def test_errors(name, fake, err, status, capsys):
    for fn in (fake.statvfs, fake.open, st.open):
        fn.side_effect = err("PRIVATE")
    assert st.main([name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": status}


@pytest.mark.parametrize("total,free", [(0, 0), (2**64-1, 0), (5, -1), (5, 6), (2**64, 0)])
def test_bad_inodes(fake, total, free):
    fake.statvfs.return_value = SimpleNamespace(f_files=total, f_ffree=free)
    assert st.get_root_inodes()["status"] != "ok"


@pytest.mark.parametrize("data", [
    b"", b"x" * 262145, b"\xff", b"PRIVATE", b"a - b", b"a b c d e ro - x",
    b"a b c d e ro,rw - x y z", b"a b c d e nodev - x y z",
])
def test_invalid_mounts(fake, data):
    st.open.return_value = io.BytesIO(data)
    assert st.get_readonly_mounts()["status"] != "ok"


@pytest.mark.parametrize("data", [
    b"", b"PRIVATE", b"Personalities :\n 1 blocks [2/1] [U]",
    b"Personalities :\n 1 blocks [2/1] [UU]", b"Personalities :\n 1 blocks [2/1] [X_]",
])
def test_invalid_md(fake, data):
    st.open.return_value = io.BytesIO(data)
    assert st.get_md_redundancy()["status"] == "invalid_or_oversized"


def test_log_read_failure(fake):
    fake.read.side_effect = OSError("PRIVATE")
    assert st.get_filesystem_errors() == {"status": "unavailable"}
    fake.close.assert_called_once_with(17)


@pytest.mark.parametrize("data", [b"", b"PRIVATE", b"-1", b"18446744073709551616"])
def test_bad_timing(fake, data):
    if data.startswith((b"-", b"1")):
        data = b"8 0 PRIVATE " + data + b" 0" * 10
    st.open.return_value = io.BytesIO(data)
    assert st.get_block_io_timing()["status"] != "ok"


def test_idle(fake):
    st.open.return_value = io.BytesIO(b"8 0 PRIVATE" + b" 0" * 11)
    assert st.get_block_io_timing() == {
        "status": "ok", "mean_read_ms": None, "mean_write_ms": None,
    }

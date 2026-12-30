"""Exercise the one-shot command using synthetic readings only."""

import json
from unittest.mock import AsyncMock

import pytest

from backend import snapshot_cli


@pytest.fixture
def sample(monkeypatch):
    read = AsyncMock(
        return_value={
            "cpu_percent": 15.5,
            "memory_percent": 90,
            "root_disk_percent": 95,
            "uptime_hours": 200.5,
            "private_field": "hidden fixture",
        }
    )
    monkeypatch.setattr(snapshot_cli.snapshot, "get_system_health", read)
    return read


def test_plain_summary_reads_exactly_once(sample, capsys):
    assert snapshot_cli.main([]) == 0
    sample.assert_awaited_once_with()
    output = capsys.readouterr()
    assert output.err == ""
    for field in ("CPU", "15.5%", "Memory", "90.0%", "Root disk", "95.0%", "200.5 h"):
        assert field in output.out
    assert "hidden fixture" not in output.out


def test_json_stays_machine_readable_at_the_threshold(sample, capsys):
    assert snapshot_cli.main(["--json", "--warn-at", "90"]) == 1
    output = capsys.readouterr()
    assert json.loads(output.out) == {
        "cpu_percent": 15.5,
        "memory_percent": 90,
        "root_disk_percent": 95,
        "uptime_hours": 200.5,
    }
    assert output.err.strip() == "At or above 90%: Memory, Root disk"


def test_uptime_never_counts_as_a_percentage(sample, capsys):
    assert snapshot_cli.main(["--warn-at", "100"]) == 0
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("threshold", ["0", "101", "NaN", "9.5"])
def test_bad_threshold_fails_before_sampling(sample, threshold):
    with pytest.raises(SystemExit) as exc:
        snapshot_cli.main(["--warn-at", threshold])
    assert exc.value.code == 2
    sample.assert_not_awaited()


@pytest.mark.parametrize("invalid", [float("nan"), None, True, -1, 101])
def test_invalid_reading_never_prints_partial_json(sample, invalid, capsys):
    sample.return_value["cpu_percent"] = invalid
    assert snapshot_cli.main(["--json"]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "could not read" in output.err


def test_io_failure_does_not_disclose_paths(sample, capsys):
    sample.side_effect = OSError("/private/fixture")
    assert snapshot_cli.main(["--json"]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "/private/fixture" not in output.err

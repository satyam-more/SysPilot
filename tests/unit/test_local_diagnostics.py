"""Fixture-only CLI tests, including every callable and schema."""
import runpy
import sys
import io
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend import local_diagnostics as cli
from backend.mcp_server import agent_tools, diagnostic_tools as registry, diagnostics as d, checked_read
from tests.unit.test_legacy_report import CASES as LEGACY
from tests.unit.test_system_report import CASES as LOCAL

SAMPLES = {name: {"status": "ok", **values} for name, values in LOCAL}
SAMPLES.update({name: data for name, (data, _) in LEGACY.items()})


def test_inventory(capsys):
    assert cli.main(["list"]) == 0
    names = capsys.readouterr().out.splitlines()
    excluded = {"generate_fix_guide", "propose_action", "propose_file_write"}
    assert names == sorted(set(agent_tools._TOOLS) - excluded) == sorted(SAMPLES)
    assert len(names) == 100


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_real_renderer(monkeypatch, capsys, name):
    sample = Mock(return_value=SAMPLES[name])
    monkeypatch.setitem(registry._TOOLS[name], "fn", sample)
    options = ["--name", "example"] if name == "get_process_by_name" else []
    assert cli.main(["run", name, *options]) == 0
    sample.assert_called_once_with(**({"name": "example"} if options else {}))
    out = capsys.readouterr()
    assert not out.err and 0 < len(out.out.encode()) <= 4096
    assert "PRIVATE" not in out.out and "fixture_editor" not in out.out


@pytest.mark.parametrize("argv", [
    [], ["list", "run"], ["run"], ["run", "get_process_by_name"],
    ["run", "get_process_by_name", "--name", "../secret"],
    ["run", "get_process_by_name", "--name", "name;echo"],
    ["run", "get_gpu", "--show-names"], ["run", "get_gpu", "--limit", "2"],
    ["run", "list_running_processes", "--limit", "1", "--limit", "1"],
    ["run", "list_running_processes", "--sort-by", "pid"],
    ["run", "list_running_processes", "--show-names", "--show-names"],
    ["run", "get_top_cpu_processes", "--limit", "31"],
    ["run", "get_top_cpu_processes", "--limit", "1.0"],
    ["run", "get_top_cpu_processes", "--limit"], ["run", "get_gpu", "--foo", "x"],
    ["run", "get_gpu", "--path", "/"], ["run", "propose_action"],
    ["run", "confirm_and_apply"], ["run", "propose_file_write"], ["run", "get_large_files"],
    ["run", "generate_fix_guide"], ["run", "PRIVATE\n"], ["run", "get_gpu"] + ["x"]*6,
])
def test_invalid_never_dispatch(argv, monkeypatch, capsys):
    stub = Mock(side_effect=AssertionError)
    for spec in registry._TOOLS.values():
        monkeypatch.setitem(spec, "fn", stub)
    assert cli.main(argv) == 2
    stub.assert_not_called()
    output = capsys.readouterr()
    assert not output.out and "PRIVATE" not in output.err


def test_opt_in(monkeypatch, capsys):
    rows = [{"name": name, "memory_mb": 500} for name in ("Editor", "secret-key", "a/b", "bad\x1b", "x"*40)]
    stub = Mock(return_value={"processes": rows})
    monkeypatch.setitem(registry._TOOLS["list_running_processes"], "fn", stub)
    args = ["run", "list_running_processes", "--limit", "5", "--sort-by", "memory"]
    assert cli.main(args) == 0
    assert "Editor" not in capsys.readouterr().out
    assert cli.main(args + ["--show-names"]) == 0
    stub.assert_called_with(limit=5, sort_by="memory")
    out = capsys.readouterr().out
    assert "Editor" in out and out.count("name withheld") == 4 and "500 MiB" in out


@pytest.mark.parametrize("bad", [PermissionError("PRIVATE"), {}, {"error": "PRIVATE"}, {"status": "unavailable"}])
def test_generic_error(bad, monkeypatch, capsys):
    stub = Mock(side_effect=bad) if isinstance(bad, Exception) else Mock(return_value=bad)
    monkeypatch.setitem(registry._TOOLS["get_cpu_pressure"], "fn", stub)
    assert cli.main(["run", "get_cpu_pressure"]) == 1
    out = capsys.readouterr()
    assert "PRIVATE" not in out.out + out.err and "unavailable" in out.out + out.err


@pytest.mark.parametrize("bad", ["x"*4096, "PRIVATE\x1b"])
def test_bounded_report(bad, monkeypatch, capsys):
    monkeypatch.setitem(registry._TOOLS["get_gpu"], "fn", lambda: {})
    monkeypatch.setattr(cli.system_report, "render", lambda *args: (bad, True))
    assert cli.main(["run", "get_gpu"]) == 1
    assert not capsys.readouterr().out


def test_entry(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fixture", "--help"])
    monkeypatch.delitem(sys.modules, "backend.local_diagnostics")
    with pytest.raises(SystemExit) as result:
        runpy.run_module("backend.local_diagnostics", run_name="__main__")
    assert result.value.code == 0 and "Usage" in capsys.readouterr().out


def test_fixed_commands(monkeypatch):
    launch = Mock(side_effect=FileNotFoundError)
    monkeypatch.setattr(checked_read.subprocess, "Popen", launch)
    for name, argv in checked_read.COMMANDS.items():
        assert checked_read.read(name) is None
        assert launch.call_args.args == (argv,)
        assert argv[0].startswith("/usr/") and "-c" not in argv
        assert not launch.call_args.kwargs.get("shell")
    launch.reset_mock()
    for bad in ("--help", "/tmp/fixture", "battery_0", "/org/freedesktop/UPower/devices/battery_0;other"):
        assert checked_read.read(("battery", bad)) is None
    launch.assert_not_called()
    device = "/org/freedesktop/UPower/devices/battery_BAT0"
    assert checked_read.read(("battery", device)) is None
    launch.assert_called_once()
    assert launch.call_args.args[0] == ("/usr/bin/upower", "-i", device)


def test_gpu_and_utility_keys(monkeypatch):
    fake = Mock(side_effect=["unrelated\n/dev/battery_fixture", """00:00.0 VGA compatible controller: fake
    Kernel driver in use: amdgpu
01:00.0 Other: ignored
    Kernel driver in use: nouveau
02:00.0 Display controller: second
03:00.0 3D controller: third
    Kernel driver in use: xe
"""])
    monkeypatch.setattr(checked_read, "read", fake)
    monkeypatch.setattr(d, "_attributes", lambda *args: ["bad", "1048576"])
    assert d._run("power") == "/dev/battery_fixture"
    assert [g["driver"] for g in d.get_gpu()["gpus"]] == ["amdgpu", None, "xe"]


def test_bounded_attribute_fixtures(monkeypatch):
    fake = Mock()
    fake.iterdir.return_value = [fake, fake]
    fake.name = "card0"
    fake.__truediv__ = Mock(return_value=fake)
    fake.open.side_effect = [io.BytesIO(b"1"), io.BytesIO(b"x"*4097), PermissionError]
    monkeypatch.setattr(d, "Path", lambda *args: fake)
    assert list(d._attributes("drm", "card0", "fixture")) == ["1", ""]
    assert not d._small(fake)
    fake.iterdir.side_effect = OSError
    assert not list(d._attributes("drm", "card0", "fixture"))


def test_fixed_file_samples(monkeypatch):
    fake = Mock()
    fake.open.side_effect = [PermissionError, io.BytesIO(b"ignored\na b install c\na b upgrade d\n")]
    monkeypatch.setattr(d, "Path", lambda *args: fake)
    assert d.get_recent_installs()["status"] == "unavailable"
    assert d.get_recent_installs()["count"] == 2


def test_invalid_dispatch_boundaries():
    assert "error" in agent_tools.execute([], {})
    assert "error" in agent_tools.execute("get_cpu_pressure", [])
    assert "error" in agent_tools.execute("get_cpu_pressure", None)


def test_disk_types(monkeypatch):
    mount = lambda fs, dev: SimpleNamespace(fstype=fs, device=dev, mountpoint=dev)
    usage = Mock(side_effect=[PermissionError, SimpleNamespace(total=2, used=1, free=1, percent=50)])
    monkeypatch.setattr(d, "psutil", SimpleNamespace(disk_usage=usage, disk_partitions=lambda **_: [
        mount("nfs", "remote"), mount("xfs", "hidden"), mount("ext4", "visible"), mount("ext4", "visible")]))
    assert d._get_disks()[0]["percent"] == 50
    assert [x.args[0] for x in usage.call_args_list] == ["hidden", "visible"]


def test_local_inventory(monkeypatch):
    readings = {"usb": "ID 0 Fixture keyboard\nID 1 Root Hub\nother", "fans": "fan1: 1200 RPM\nother",
                "drives": "drive 6G disk\noptical 2G rom", "boot": "first\nsecond", "blame": "entry\n"*10}
    monkeypatch.setattr(d, "_run", readings.get)
    monkeypatch.setattr(d, "_small", lambda path: 'other\nN: Name="keyboard"\nN: Name="fixture"')
    monkeypatch.setattr(d, "_attributes", lambda *args: ["connected", "disconnected"])
    assert d.get_peripherals()["counts"] == {"usb": 1, "inputs": 1, "monitors": 1}
    assert d.get_fan_speed()["count"] == 1
    assert len(d.get_disk_health()["drives"]) == 1
    assert d.get_boot_time_analysis() == {"total": "first", "slowest_services": ["entry"]*8}
    assert d.get_bios_info()["bios_date"]


def test_attribute_samples(monkeypatch):
    monkeypatch.setattr(d, "psutil", SimpleNamespace(sensors_battery=lambda: None))
    monkeypatch.setattr(d, "_attributes", lambda *args: ["30", "invalid"])
    assert d.get_gpu_usage()["gpu_usage_percent"] == [30]
    assert d.get_power_info()["power_draw_watts"] == 0
    monkeypatch.setattr(d, "_attributes", lambda *args: ["invalid"])
    assert "power_draw_watts" not in d.get_power_info()
    monkeypatch.setattr(d, "_attributes", lambda *args: [])
    assert "power_draw_watts" not in d.get_power_info()


def test_local_platform(monkeypatch):
    import platform
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(platform, "release", lambda: "6.1.0")
    assert d.get_os_info() == {"architecture": "x86_64", "kernel": "6.1.0"}
    monkeypatch.setitem(sys.modules, "psutil", SimpleNamespace(cpu_count=lambda **kw: 4,
        cpu_percent=lambda **kw: 40, getloadavg=lambda: (1, 1, 1)))
    monkeypatch.setattr(d, "psutil", d._Metrics())
    assert d.get_cpu_info()["logical_cores"] == 4


def test_empty_attributes(monkeypatch):
    fake = Mock()
    fake.name = "unrelated"
    fake.__truediv__ = Mock(return_value=fake)
    fake.iterdir.return_value = [fake]
    monkeypatch.setattr(d, "Path", lambda *args: fake)
    assert not list(d._attributes("drm", "card0", "fixture"))
    monkeypatch.setattr(d, "_attributes", lambda *args: [])
    monkeypatch.setattr(d, "_run", lambda key: "other\n00:00.0 Display controller: fixture\n00:01.0 3D controller: next\n")
    assert d.get_gpu()["count"] == 2


def test_local_startup_sources(monkeypatch):
    from unittest.mock import MagicMock
    path = MagicMock()
    path.home.return_value = path
    path.__truediv__.return_value = path
    path.return_value = path
    path.is_dir.side_effect = [True, False]
    path.glob.return_value = [SimpleNamespace(name="fixture.desktop")]
    monkeypatch.setattr(d, "Path", path)
    monkeypatch.setattr(checked_read, "read", lambda key: "\nfixture.service enabled\n")
    assert d.list_startup_apps()["counts"] == {"systemd_user": 1, "systemd_system": 1, "autostart": 1}


@pytest.mark.parametrize("journal", ["\n", "\nPRIVATE\n"])
def test_issues_are_aggregate(monkeypatch, capsys, journal):
    high = lambda: SimpleNamespace(percent=96)
    monkeypatch.setattr(d, "psutil", SimpleNamespace(virtual_memory=high, swap_memory=high))
    monkeypatch.setattr(d, "shutil", SimpleNamespace(which=lambda _: True))
    monkeypatch.setattr(d, "_get_disks", lambda: [{"percent": 95, "mount": "PRIVATE", "free_gb": 2},
                                                 {"percent": 20}])
    monkeypatch.setattr(d, "_run", lambda key: journal if key == "journal" else "\nPRIVATE.service\n")
    assert cli.main(["run", "check_system_issues"]) == 0
    text = capsys.readouterr().out
    assert "PRIVATE" not in text and "memory findings: 2" in text and "disk findings: 1" in text


def test_power_failure(monkeypatch):
    monkeypatch.setattr(d, "psutil", SimpleNamespace(sensors_battery=Mock(side_effect=OSError)))
    monkeypatch.setattr(d, "_attributes", lambda *args: [])
    assert d.get_power_info() == {"on_ac_power": None}

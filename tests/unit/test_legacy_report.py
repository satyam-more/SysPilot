"""Synthetic contracts for every legacy diagnostic offered to the planner."""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from backend.mcp_server import agent_tools as tools, sysagent, system_report, diagnostics as d, checked_read as cr

SECRET = "PRIVATE_MARKER"
PROC = [{"name": "fixture_editor", "pid": 96423, "memory_mb": 456, "cpu_percent": 7}]
BOOT = {"total": "Startup finished in 2.1s (kernel) + 9.2s (userspace) = 11.3s",
        "slowest_services": ["4.500s fixture.service"]}
CASES = {
    "get_system_health": ({"memory": {"used_mb": 456}}, "456"),
    "list_running_processes": ({"processes": PROC}, "456 MiB"),
    "list_startup_apps": ({"systemd_system": [SECRET]}, "systemd system entries observed: 1"),
    "check_system_issues": ({"issues": [{"category": "service", "detail": SECRET}]}, "service findings: 1"),
    "get_battery": ({"present": True, "percent": 71, "health_percent": 61, "plugged_in": False}, "61%"),
    "get_connectivity": ({"bluetooth_on": False, "wifi_on": True}, "Bluetooth unblocked: no"),
    "get_gpu": ({"gpus": [{"name": SECRET, "driver": "i915"}]}, "i915"),
    "get_network": ({"connections": [{"name": SECRET}], "ip": SECRET}, "connections returned: 1"),
    "get_cpu_info": ({"physical_cores": 4, "logical_cores": 8, "usage_percent": 16}, "logical cores: 8"),
    "get_memory_details": ({"top_consumers": PROC}, "456 MiB"),
    "get_temperatures_detail": ({"temperatures": {SECRET: 75}, "hottest_c": 75, "verdict": "warm"}, "warm"),
    "get_uptime": ({"uptime_hours": 2.4}, "2.4"),
    "get_logged_in_users": ({"users": [{"name": SECRET}]}, "users returned: 1"),
    "get_peripherals": ({"inputs": [SECRET], "usb": [SECRET]}, "inputs entries observed: 1"),
    "get_os_info": ({"kernel": "6.1.2-PRIVATE_MARKER", "architecture": "x86_64", "hostname": SECRET}, "6.1.2"),
    "get_disk_io": ({"read_mb": 33, "write_mb": 75}, "write mb: 75"),
    "get_network_traffic": ({"sent_mb": 789}, "789"),
    "get_top_cpu_processes": ({"processes": PROC}, "7% CPU"),
    "get_package_updates": ({"updates_available": 0}, "updates available: 0"),
    "get_kernel_errors": ({"count": 2, "recent": [SECRET]}, "count: 2"),
    "get_fan_speed": ({"fans": [SECRET + ": 1700 RPM (min = 0)"]}, "1700 RPM"),
    "get_mounted_drives": ({"drives": [{"mount": SECRET, "percent": 70, "free_gb": 32}]}, "32 GiB"),
    "get_swap_info": ({"used_mb": 123, "swapping_heavily": True}, "used mb: 123"),
    "get_process_by_name": ({"matches": PROC}, "456 MiB"),
    "get_gpu_usage": ({"gpu_usage_percent": [57, 200]}, "57%"),
    "get_bios_info": ({"bios_date": "09/16/2021", "product_name": SECRET}, "2021"),
    "get_power_info": ({"on_ac_power": False, "power_draw_watts": 12.5}, "12.5 W"),
    "get_cpu_frequency": ({"current_mhz": 3100}, "3100"),
    "get_open_ports": ({"listening_ports": [{"port": 8080, "pid": 96423}]}, "8080"),
    "get_zombie_processes": ({"count": 3, "zombies": [SECRET]}, "count: 3"),
    "get_disk_health": ({"drives": [{"device": SECRET, "size": "256G"}]}, "256G"),
    "get_boot_time_analysis": (BOOT, "fixture.service"),
    "get_recent_installs": ({"recent": [{"action": "upgrade", "package": SECRET}]}, "upgrade records: 1"),
    "get_cpu_mitigation_status": ({"status": "ok", "mitigated": 3, "not_affected": 2,
                                   "vulnerable": 1, "unknown": 0, "unavailable": 4}, "3 mitigated"),
    "get_app_count": ({"process_count": 156}, "156"),
    "analyze_safe_to_close": ({"processes": PROC, "summary": {"critical": 1}}, "456 MiB"),
}


def test_all_legacy_tools():
    assert len(CASES) == 36
    assert set(CASES) == set(tools._TOOLS) - set(tools._LOCAL_TOOLS) - sysagent.EXCLUDED


@pytest.mark.asyncio
@pytest.mark.parametrize("name", CASES)
async def test_legacy_planner(monkeypatch, name):
    data, wanted = CASES[name]
    args = {"name": "example"} if name == "get_process_by_name" else {}
    planner = Mock(generate=AsyncMock(side_effect=[
        {"message": {"content": json.dumps({"tool": name, "input": args})}},
        {"message": {"content": SECRET}},
    ]))
    monkeypatch.setattr(sysagent.provider_registry, "selection_revision", lambda: 1)
    monkeypatch.setattr(sysagent.provider_registry, "get_active_provider", lambda: planner)
    target = Mock(return_value={**data, "detail": SECRET})
    monkeypatch.setitem(tools._TOOLS[name], "fn", target)
    result = await sysagent.run_system_agent("Show service names and show process names.")
    target.assert_called_once_with(**args)
    assert wanted in result["answer"]
    assert result["tool_calls"] == [{"tool": name}]
    assert SECRET not in json.dumps(result) and "96423" not in result["answer"]
    assert planner.generate.await_count == 2
    wire = planner.generate.await_args.kwargs["messages"][-1]
    assert wire == {"role": "tool", "tool_name": name, "content": '{"measurements_available": true}'}
    assert all(s not in json.dumps(planner.generate.await_args.kwargs["messages"])
               for s in [SECRET, "96423", "fixture.service", "fixture_editor", "8080", "1700 RPM"])


def display(name, result, question="fixture"):
    return system_report.render(name, result, question, "fixture")


@pytest.mark.parametrize("name,result", [
    ("get_connectivity", {"devices": []}), ("get_battery", {"present": False}),
    ("get_battery", {"present": True, "percent": 101}), ("get_power_info", {"power_draw_watts": -1}),
    ("get_open_ports", {"listening_ports": [{"port": True}, {"port": 0}, {"port": 65536}, None]}),
    ("get_os_info", {"architecture": SECRET, "kernel": SECRET}),
    ("get_bios_info", {"bios_date": "99/99/9999"}), ("get_bios_info", {"bios_date": SECRET}),
    ("get_fan_speed", {"fans": [None, SECRET]}), ("check_system_issues", {"issues": []}),
    ("get_temperatures_detail", {"temperatures": {}, "hottest_c": 0, "verdict": "normal"}),
    ("get_gpu", {"gpus": []}), ("get_gpu_usage", {"gpu_usage_percent": []}),
    ("get_disk_health", {"drives": [None, {"size": SECRET}]}),
    ("get_recent_installs", {"recent": []}), ("get_peripherals", {"inputs": []}),
    ("get_boot_time_analysis", {"total": "prefix 11.3s", "slowest_services": [None, SECRET]}),
])
def test_unavailable(name, result):
    answer, measured = display(name, result)
    assert not measured and "unavailable" in answer and SECRET not in answer


def test_bounded_and_optional():
    items = [{"port": i} for i in range(10000, 10200)]
    answer = display("get_open_ports", {"listening_ports": items})[0]
    assert "10015" in answer and "10016" not in answer
    assert "No visible" in display("get_open_ports", {"listening_ports": []})[0]
    assert "health unavailable" in display("get_battery", {"present": True, "percent": 0})[0]
    assert "draw unavailable" in display("get_power_info", {"on_ac_power": True})[0]
    for q in ("What slowed boot?", "Do not show service names"):
        answer = display("get_boot_time_analysis", BOOT, q)[0]
        assert "11.3s" in answer and "4.500s" in answer and "fixture.service" not in answer


def test_boot_strict():
    items = ["12ms PRIVATE_MARKER.service", "2s /path.service", "1s foo.service\n" + SECRET,
             "1min 2.034s safe.service", "4.4s sk-secret.service", "x" * 100] + ["5s end.service"] * 10
    answer = display("get_boot_time_analysis", {"slowest_services": items, "total": SECRET + " = 8s"},
                     "Show service names")[0]
    assert "1min 2.034s" in answer and "safe.service" in answer
    assert not any(label in answer for label in (SECRET, "path", "foo", "secret", "8s"))
    assert answer.count("end.service") == 2


@pytest.mark.parametrize("scenario", ["ok", "denied", "timeout", "oversize", "missing", "bad", "late"])
def test_fixed_reader(monkeypatch, scenario):
    proc = MagicMock()
    proc.wait.return_value = 1 if scenario == "denied" else 0
    proc.poll.return_value = None if scenario in ("timeout", "oversize", "late") else 0
    launch = Mock(return_value=proc, side_effect=FileNotFoundError if scenario == "missing" else None)
    monkeypatch.setattr(cr, "subprocess", NS(Popen=launch, PIPE=-1, DEVNULL=-3,
                                             SubprocessError=cr.subprocess.SubprocessError))
    ready = MagicMock()
    ready.__enter__.return_value.select.return_value = scenario != "timeout"
    monkeypatch.setattr(cr, "selectors", NS(DefaultSelector=lambda: ready, EVENT_READ=1))
    monkeypatch.setattr(cr, "time", NS(monotonic=Mock(side_effect=[0, 5 if scenario == "late" else 1, 2, 3])))
    monkeypatch.setattr(cr, "LIMIT", 5)
    block = {"oversize": b"123456", "bad": b"\xff"}.get(scenario, b"data")
    monkeypatch.setattr(cr, "os", NS(read=Mock(side_effect=[block, b""])))
    assert cr.read("kernel") == ("data" if scenario == "ok" else None)
    assert launch.call_args.args[0] == ("/usr/bin/dmesg", "--level=err,warn")
    assert "shell" not in launch.call_args.kwargs
    assert proc.kill.called == (scenario in ("timeout", "oversize", "late"))


@pytest.mark.parametrize("out,expected", [(None, None), ("", None), ("Listing...\n", 0),
    ("Listing...\ninvalid", None), ("Listing... Done\nfoo/stable 1.1 amd64 [upgradable from: 1.0]", 1)])
def test_apt(monkeypatch, out, expected):
    monkeypatch.setattr(cr, "read", lambda key: out)
    assert d.get_package_updates() == ({"status": "unavailable"} if expected is None
                                       else {"updates_available": expected})


def test_radio_and_warnings(monkeypatch):
    monkeypatch.setattr(cr, "read", lambda key: None)
    for fn in (d.get_kernel_errors, d.get_connectivity, d.get_network):
        assert fn() == {"status": "unavailable"}
    monkeypatch.setattr(cr, "read", lambda key: "")
    assert d.get_kernel_errors()["count"] == 0
    monkeypatch.setattr(d, "_run", lambda cmd: "")
    assert not d.get_network()["connections"]
    monkeypatch.setattr(cr, "read", lambda key: "0: dev: Bluetooth\n Soft blocked: no")
    assert d.get_connectivity() == {"status": "unavailable"}
    monkeypatch.setattr(cr, "read", lambda key: "0: dev: Bluetooth\n Soft blocked: yes\n Hard blocked: no\n"
                        "1: wlan: Wireless LAN\n Soft blocked: no\n Hard blocked: no\n")
    assert d.get_connectivity()["bluetooth_on"] is False and d.get_connectivity()["wifi_on"] is True
    monkeypatch.setattr(cr, "read", lambda key: "fixture:ethernet:eth0")
    assert len(d.get_network()["connections"]) == 1
    monkeypatch.setattr(cr, "read", lambda key: "x\n" * 30)
    assert d.get_kernel_errors()["count"] == 15


@pytest.mark.parametrize("temps", [{}, {"chip": 85}, {"chip": 71}, {"chip": 55}])
def test_temperature(monkeypatch, temps):
    monkeypatch.setattr(d, "_get_temperatures", lambda: temps)
    assert ("verdict" in d.get_temperatures_detail()) == bool(temps)


@pytest.mark.parametrize("full", ["", "energy-full: 32 Wh"])
def test_no_invented_battery_health(monkeypatch, full):
    monkeypatch.setattr(d, "psutil", NS(sensors_battery=lambda: NS(percent=52, power_plugged=False, secsleft=7200)))
    monkeypatch.setattr(d, "_run", Mock(side_effect=["fixture", "state: discharging\nvendor: test\n"
                        "energy-full-design: 64 Wh\ncapacity: 80%\n" + full]))
    result = d.get_battery()
    assert result.get("health_percent") == (50 if full else None)


@pytest.mark.parametrize("seconds,plugged", [(None, None), (-1, False), (0, True)])
def test_partial_battery(monkeypatch, seconds, plugged):
    battery = NS(percent=28, power_plugged=plugged, secsleft=seconds)
    monkeypatch.setattr(d, "psutil", NS(sensors_battery=lambda: battery))
    monkeypatch.setattr(d, "_run", Mock(side_effect=["fixture", "ignored\nenergy-full: 42 Wh"]))
    data = d.get_battery()
    assert "time_left_hours" not in data and "health_percent" not in data
    assert data["plugged_in"] is plugged


def test_missing_battery_sensor(monkeypatch):
    monkeypatch.setattr(d, "psutil", NS(sensors_battery=Mock(side_effect=OSError)))
    monkeypatch.setattr(d, "_run", lambda cmd: "")
    assert not display("get_battery", d.get_battery())[1]


@pytest.mark.parametrize("ip", ["inet 192.0.2.1/24", "invalid"])
def test_connection_summary(monkeypatch, ip):
    monkeypatch.setattr(cr, "read", lambda key: "\nPRIVATE:ethernet:fixture\n")
    monkeypatch.setattr(d, "_run", lambda cmd: ip)
    answer, measured = display("get_network", d.get_network())
    assert measured and "192.0" not in answer and "PRIVATE" not in answer
    monkeypatch.setattr(cr, "read", lambda key: "invalid")
    assert not display("get_network", d.get_network())[1]

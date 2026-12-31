"""Independent synthetic system-harness regression and usability expectations."""
import json
from unittest.mock import AsyncMock, Mock
import pytest
from backend.mcp_server import sysagent, agent_tools

pytestmark=pytest.mark.asyncio
PRIVATE="SYNTHETIC_PRIVATE"
def native(name,args,cid="fixture-1"):
    return {"choices":[{"message":{"role":"assistant","tool_calls":[{"id":cid,"type":"function","function":{"name":name,"arguments":args}}]}}]}
def text(s="done"):
    return {"choices":[{"message":{"role":"assistant","content":s}}]}
@pytest.fixture
def setup(monkeypatch):
    model=Mock(generate=AsyncMock())
    monkeypatch.setattr(sysagent.provider_registry,"selection_revision",lambda:1)
    monkeypatch.setattr(sysagent.provider_registry,"get_active_provider",Mock(return_value=model))
    monkeypatch.setattr(agent_tools,"execute",Mock(return_value={"status":"ok","cpu_percent":42}))
    return model.generate

async def test_malformed_tool_arguments_must_not_execute(setup):
    setup.side_effect=[native("get_system_health","{broken"),text()]
    await sysagent.run_system_agent("What is my CPU usage?")
    agent_tools.execute.assert_not_called()

async def test_ungrounded_system_claim_must_not_pass(setup):
    claim="Your memory usage is 1%, and your machine is healthy."
    setup.return_value=text(claim)
    result=await sysagent.run_system_agent("Is my machine healthy?")
    assert result["answer"]!=claim and not result["tool_calls"]

async def test_selected_provider_pinned(setup):
    setup.side_effect=[native("get_system_health","{}"),text()]
    await sysagent.run_system_agent("fixture")
    sysagent.provider_registry.get_active_provider.assert_called_once()

async def test_replayed_call_id_not_reexecuted(setup):
    setup.side_effect=[native("get_system_health","{}","same"),native("get_memory_details","{}","same"),text()]
    await sysagent.run_system_agent("fixture")
    assert agent_tools.execute.call_count==1

async def test_raw_diagnostic_private_data_not_transmitted(setup):
    agent_tools.execute.return_value={"status":"ok","cpu_percent":42,"detail":"password="+PRIVATE}
    setup.side_effect=[native("get_system_health","{}"),text()]
    result=await sysagent.run_system_agent("fixture")
    assert PRIVATE not in json.dumps(result)
    assert PRIVATE not in json.dumps(setup.await_args.kwargs["messages"])

async def test_explicit_process_question_retains_useful_local_display(setup):
    agent_tools.execute.return_value={"processes":[{"pid":123,"name":"fixture_browser","memory_mb":512,"cpu_percent":1},{"pid":456,"name":"fixture_editor","memory_mb":100,"cpu_percent":2}],"total_count":2}
    setup.side_effect=[native("list_running_processes",json.dumps({"limit":5,"sort_by":"memory"})),text()]
    result=await sysagent.run_system_agent("Which process is eating my RAM? Show process names.")
    assert "fixture_browser" in result["answer"] and "512" in result["answer"]
    assert "fixture_browser" not in json.dumps(setup.await_args.kwargs["messages"])

async def test_explicit_driver_question_retains_recognized_driver_local(setup):
    agent_tools.execute.return_value={"gpus":[{"name":"synthetic GPU","driver":"amdgpu","vram_gb":8}],"count":1}
    setup.side_effect=[native("get_gpu","{}"),text()]
    result=await sysagent.run_system_agent("Which graphics driver is in use?")
    assert "amdgpu" in result["answer"]
    assert "amdgpu" not in json.dumps(setup.await_args.kwargs["messages"])

async def test_cpu_idle_governor_known_mode_is_displayed(setup):
    agent_tools.execute.return_value={"status":"ok","governor":"menu"}
    setup.side_effect=[native("get_cpu_idle_governor","{}"),text()]
    result=await sysagent.run_system_agent("Which idle governor is configured?")
    assert "menu" in result["answer"]

async def test_unlimited_cgroup_quota_not_silently_omitted(setup):
    agent_tools.execute.return_value={"status":"ok","quota_us":None,"period_us":100000}
    setup.side_effect=[native("get_cgroup_cpu_quota","{}"),text()]
    result=await sysagent.run_system_agent("Is my CPU cgroup quota unlimited?")
    assert "unlimited" in result["answer"].lower() or "no quota" in result["answer"].lower()

@pytest.mark.parametrize("name,data,question,wanted",[
    ("get_connectivity",{"devices":[{"type":"Bluetooth","soft_blocked":True,"hard_blocked":False}],"bluetooth_on":False},"Is my Bluetooth off?",("bluetooth","no")),
    ("get_battery",{"present":True,"percent":72,"health_percent":61,"plugged_in":False},"What is the battery health?",("health","61")),
    ("get_open_ports",{"listening_ports":[{"port":8080,"pid":123}],"count":1},"Which ports are open?",("8080",)),
    ("get_boot_time_analysis",{"total":"Startup finished in 2.1s (kernel) + 9.2s (userspace) = 11.3s","slowest_services":["4.500s fixture.service"]},"What is slowing boot? Show service names.",("4.5","fixture.service")),
    ("get_power_info",{"on_ac_power":True,"power_draw_watts":12.5},"What is the power draw?",("12.5",)),
])
async def test_legacy_diagnostic_contracts_remain_useful(setup,name,data,question,wanted):
    agent_tools.execute.return_value=data
    setup.side_effect=[native(name,"{}"),text()]
    result=await sysagent.run_system_agent(question)
    assert all(word in result["answer"].lower() for word in wanted), result

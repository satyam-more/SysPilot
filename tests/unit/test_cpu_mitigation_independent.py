"""Independent fixture-only registry and result-boundary checks."""
from unittest.mock import Mock, AsyncMock
import json
import pytest
from backend.mcp_server import sysagent,agent_tools,cpu_mitigation as cpu,system_report

def test_replacement_preserves_every_previous_readonly_tool():
    # Baseline tool names extracted from verified parent manifest, not live probes.
    baseline=set("""analyze_safe_to_close check_system_issues get_aio_capacity get_app_count get_aslr_policy get_battery get_bios_info get_block_io_timing get_boot_time_analysis get_cgroup_cpu_quota get_cgroup_cpu_set get_cgroup_io_limits get_cgroup_memory_limits get_cgroup_task_limit get_cgroup_throttling get_connectivity get_cpu_frequency get_cpu_idle_governor get_cpu_info get_cpu_pressure get_cpu_steal get_crash_kernel_status get_dentry_cache get_disk_health get_disk_io get_drm_activation get_fan_speed get_file_handle_use get_file_refaults get_filesystem_errors get_firmware_warnings get_gpu get_gpu_usage get_hibernation_policy get_hugepage_pool get_hung_task_timeout get_inotify_limits get_io_pressure get_ipv4_defaults get_ipv4_reassembly get_kernel_errors get_link_states get_listen_queue get_lockdown_policy get_lockup_watchdog get_logged_in_users get_md_redundancy get_memory_commit get_memory_details get_memory_pressure get_module_states get_mounted_drives get_network get_network_traffic get_oom_kills get_open_ports get_os_info get_package_updates get_packet_faults get_panic_reboot_policy get_pci_binding get_pcie_aspm_policy get_pcm_endpoints get_peripherals get_power_info get_process_by_name get_process_wait_states get_quota_cache get_readonly_mounts get_realtime_budget get_recent_installs get_resolver_config get_root_inodes get_round_robin_slice get_runqueue_delay get_selinux_policy get_slab_usage get_softnet_backlog get_suspend_mode get_suspend_outcomes get_swap_activity get_swap_info get_system_health get_task_churn get_tcp_memory_pressure get_tcp_retransmissions get_temperatures_detail get_time_sync_marker get_top_cpu_processes get_udp_buffer_errors get_unprivileged_bpf_policy get_uptime get_usb_autosuspend get_usb_errors get_writeback_backlog get_yama_policy get_zombie_processes list_running_processes list_startup_apps""".split())
    assert set(agent_tools._TOOLS)-sysagent.EXCLUDED==baseline | {"get_cpu_mitigation_status"}
    assert len(baseline)==99
    assert len(set(agent_tools._TOOLS)-sysagent.EXCLUDED)==100
    assert "get_large_files" not in agent_tools._TOOLS
    assert set(sysagent.EXCLUDED)=={"propose_action","propose_file_write","generate_fix_guide"}

@pytest.mark.asyncio
async def test_cpu_redacts_untrusted_extra_fields_from_trace(monkeypatch):
    provider=Mock(generate=AsyncMock(side_effect=[
        {"choices":[{"message":{"tool_calls":[{"id":"fixture","type":"function","function":{"name":"get_cpu_mitigation_status","arguments":"{}"}}]}}]},
        {"choices":[{"message":{"content":"fixture done"}}]},
    ]))
    monkeypatch.setattr(sysagent.provider_registry,"capture_selection",lambda:(1,provider))
    monkeypatch.setattr(sysagent.provider_registry,"selection_revision",lambda:1)
    monkeypatch.setattr(agent_tools,"execute",Mock(return_value={"status":"ok","mitigated":2,"not_affected":3,"vulnerable":1,"unknown":2,"unavailable":2,"detail":"SYNTHETIC_PRIVATE"}))
    out=await sysagent.run_system_agent("Is my kernel reporting mitigations?")
    assert "1 vulnerable" in out["answer"] and "2 unknown" in out["answer"] and "2 unavailable" in out["answer"]
    assert "SYNTHETIC_PRIVATE" not in json.dumps(out)
    assert "SYNTHETIC_PRIVATE" not in json.dumps(provider.generate.await_args_list[-1].kwargs)
    assert "1 vulnerable" not in json.dumps(provider.generate.await_args_list[-1].kwargs)
    assert out["pending_action"] is None

def test_unavailable_is_not_safe():
    result={"status":"unavailable","mitigated":0,"not_affected":0,"vulnerable":0,"unknown":0,"unavailable":10}
    answer,available=system_report.render("get_cpu_mitigation_status",result,"","")
    assert not available and "10 unavailable" in answer
    assert "cannot establish overall safety" in answer

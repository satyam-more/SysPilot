"""Run from the repository root with python3 -m frontend.demo.fixtures."""
import json
import sys
from types import SimpleNamespace as Record
from unittest.mock import patch


def processes(fields):
    assert set(fields) == {"pid", "name", "cpu_percent", "memory_info"}
    for pid, name, cpu, mib in [
        (81003, "demo-sync", 78, 192),
        (81001, "demo-browser", 9, 2432),
        (81002, "demo-editor", 4, 896),
    ]:
        yield Record(info=dict(pid=pid, name=name, cpu_percent=cpu,
                               memory_info=Record(rss=mib * 1024**2)))


def blocked(event, args):
    if event in {"subprocess.Popen", "os.system", "socket.connect"}:
        raise RuntimeError("External operation blocked")


def generate():
    sys.addaudithook(blocked)
    with patch.dict(sys.modules, {"psutil": Record(process_iter=processes)}):
        from backend.mcp_server import diagnostics as d
        with patch.object(d, "_run", side_effect=[
            "03:00.0 VGA compatible controller: AMD Radeon RX 6600\n"
            "    Kernel driver in use: amdgpu",
            "8589934592",
            "[  42.000] amdgpu 0000:03:00.0: [drm] *ERROR* flip_done timed out",
            "Startup finished in 4s (kernel) + 21s (userspace) = 25s",
            "12s NetworkManager-wait-online.service\n3s demo-index.service",
        ]) as shell:
            results = {
                "ram": d.list_running_processes(limit=3, sort_by="memory"),
                "inspect": d.get_process_by_name(name="demo-sync"),
                "cpu": d.list_running_processes(limit=3, sort_by="cpu"),
                "gpu": d.get_gpu(),
                "kernel": d.get_kernel_errors(),
                "boot": d.get_boot_time_analysis(),
            }
            assert shell.call_count == 5
            return results


if __name__ == "__main__":
    print(json.dumps(generate(), indent=2))

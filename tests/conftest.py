import pytest
from types import SimpleNamespace as NS
from unittest.mock import Mock
@pytest.fixture(autouse=True)
def fixture_legacy_host_calls(request,monkeypatch):
    if request.module.__name__.endswith("test_diagnostics"):
        from backend.mcp_server import diagnostics as d
        m=1024**2
        p=NS(info={"pid":123,"name":"fixture","cpu_percent":1,"memory_info":NS(rss=2*m)})
        monkeypatch.setattr(d,"psutil",NS(virtual_memory=lambda:NS(total=8*m,used=2*m,available=6*m,percent=25),swap_memory=lambda:NS(total=4*m,used=0,percent=0),disk_usage=lambda _:NS(total=8*m,used=2*m,free=6*m,percent=25),boot_time=lambda:1_700_000_000,cpu_percent=lambda **kw:3,cpu_count=lambda **kw:4,getloadavg=lambda:(0,0,0),process_iter=lambda _: [p],NoSuchProcess=LookupError,AccessDenied=PermissionError))
        monkeypatch.setattr(d,"_get_disks",lambda:[])
        monkeypatch.setattr(d,"_get_temperatures",lambda:[])
        monkeypatch.setattr(d,"_run",lambda _: "")
        monkeypatch.setattr(d.shutil,"which",lambda _: None)
        from pathlib import Path
        monkeypatch.setattr(Path,"is_dir",lambda _:False)
    if request.module.__name__.endswith("test_actions"):
        from backend.mcp_server import actions as a
        def fake(command,**kwargs):
            assert command=="echo hi"
            return NS(returncode=0,stdout="hi\n",stderr="")
        monkeypatch.setattr(a.subprocess,"run",fake)

"""Independent fixed-source fixtures for read-only power policy checks."""
import io
import json
import os
from unittest.mock import Mock
import pytest
from backend.mcp_server import agent_tools, power as p

CASES=[
 ("get_suspend_mode","/sys/power/mem_sleep",b"s2idle [shallow] deep \n",{"selected":"shallow","options":3}),
 ("get_hibernation_policy","/sys/power/disk",b"[disabled]\n",{"selected":"disabled","options":1}),
 ("get_pcie_aspm_policy","/sys/module/pcie_aspm/parameters/policy",b"default performance powersave [powersupersave]\n",{"selected":"powersupersave","options":4}),
 ("get_usb_autosuspend","/sys/module/usbcore/parameters/autosuspend",b"-2147483648\n",{"disabled_by_default":True,"delay_seconds":None}),
 ("get_cpu_idle_governor","/sys/devices/system/cpu/cpuidle/current_governor_ro",b"haltpoll\n",{"governor":"haltpoll"}),
]
class Sized(io.BytesIO):
    def read(self,n=-1): assert n==257;return super().read(n)

@pytest.mark.parametrize("name,path,data,expected",CASES)
def test_independent_exact_result(name,path,data,expected,monkeypatch,capsys):
    stream=Sized(data)
    reader=Mock(return_value=stream)
    monkeypatch.setattr(p,"open",reader,raising=False)
    assert p.main([name])==0
    assert json.loads(capsys.readouterr().out)=={"status":"ok",**expected}
    assert reader.call_args.args==(path,"rb") and stream.closed
    fake=Mock(return_value=9)
    monkeypatch.setattr(p.os,"open",fake)
    assert reader.call_args.kwargs["opener"](path,os.O_WRONLY)==9
    fake.assert_called_once_with(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)

@pytest.mark.parametrize("name,path,data,expected",CASES)
@pytest.mark.parametrize("err,status",[(PermissionError,"permission_denied"),(TimeoutError,"unavailable"),(IsADirectoryError,"unavailable")])
def test_independent_failure(name,path,data,expected,err,status,monkeypatch):
    s=io.BytesIO()
    monkeypatch.setattr(s,"read",Mock(side_effect=err("PRIVATE")))
    monkeypatch.setattr(p,"open",Mock(return_value=s),raising=False)
    assert agent_tools.execute(name,{})=={"status":status}
    assert s.closed

@pytest.mark.parametrize("name,path,data,expected",CASES)
@pytest.mark.parametrize("invalid",[None,["private"],{"path":"/etc/shadow"},{"command":"SECRET"}])
def test_independent_no_input_override(name,path,data,expected,invalid,monkeypatch):
    blocker=Mock(side_effect=AssertionError("must not read"))
    monkeypatch.setattr(p,"open",blocker,raising=False)
    assert agent_tools.execute(name,invalid)=={"error":"Expected an empty object"}
    blocker.assert_not_called()

@pytest.mark.parametrize("name,path,data,expected",CASES)
def test_independent_oversize(name,path,data,expected,monkeypatch):
    monkeypatch.setattr(p,"open",Mock(return_value=Sized(data.ljust(257,b" "))),raising=False)
    assert p.TOOLS[name]()=={"status":"invalid_or_oversized"}

@pytest.mark.parametrize("name,data,status,fields",[
 ("get_suspend_mode",b"[deep] shallow shallow","invalid_or_oversized",{}),
 ("get_suspend_mode",b"[deep] [s2idle]","invalid_or_oversized",{}),
 ("get_suspend_mode",b"shallow deep","invalid_or_oversized",{}),
 ("get_suspend_mode",b"[PRIVATE]","invalid_or_oversized",{}),
 ("get_hibernation_policy",b"[test_resume] platform","ok",{"selected":"test_resume","options":2}),
 ("get_hibernation_policy",b"[platform]\nPRIVATE","invalid_or_oversized",{}),
 ("get_pcie_aspm_policy",b"[performance] [default]","invalid_or_oversized",{}),
 ("get_pcie_aspm_policy",b"[default] unknown","invalid_or_oversized",{}),
 ("get_usb_autosuspend",b"2147483647","ok",{"disabled_by_default":False,"delay_seconds":2147483647}),
 ("get_usb_autosuspend",b"2147483648","invalid_or_oversized",{}),
 ("get_usb_autosuspend",b"-2147483649","invalid_or_oversized",{}),
 ("get_usb_autosuspend",b"0","ok",{"disabled_by_default":False,"delay_seconds":0}),
 ("get_usb_autosuspend",b"1e3","invalid_or_oversized",{}),
 ("get_cpu_idle_governor",b"none","unavailable",{}),
 ("get_cpu_idle_governor",b"menu\nPRIVATE","invalid_or_oversized",{}),
 ("get_cpu_idle_governor",b"teo","ok",{"governor":"teo"}),
])
def test_independent_modes(name,data,status,fields,monkeypatch):
    monkeypatch.setattr(p,"open",Mock(return_value=io.BytesIO(data)),raising=False)
    assert p.TOOLS[name]()=={"status":status,**fields}

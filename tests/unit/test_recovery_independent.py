"""Independent fixture-only recovery policy tests."""
import io
import json
import os
from unittest.mock import Mock
import pytest
from backend.mcp_server import agent_tools, recovery as r
K="/proc/sys/kernel/"
CASES=[
 ("get_hung_task_timeout",{K+"hung_task_timeout_secs":b"18446744073709551615\n"},{"timeout_seconds":2**64-1,"disabled":False}),
 ("get_lockup_watchdog",{K+"watchdog":b"1\n",K+"watchdog_thresh":b"0\n"},{"watchdog_switch":True,"threshold_seconds":0}),
 ("get_panic_reboot_policy",{K+"panic":b"-2147483648\n"},{"mode":"immediate","delay_seconds":0}),
 ("get_crash_kernel_status",{"/sys/kernel/kexec_crash_loaded":b"0\n"},{"loaded":False}),
]
class Sized(io.BytesIO):
    def read(self,n=-1):assert n==33;return super().read(n)

@pytest.mark.parametrize("name,inputs,expected",CASES)
def test_independent_exact_result(name,inputs,expected,monkeypatch,capsys):
    streams=[]
    def read(path,mode,**kw):
        assert path in inputs and mode=="rb"
        stream=Sized(inputs[path])
        streams.append(stream)
        return stream
    reader=Mock(side_effect=read)
    monkeypatch.setattr(r,"open",reader,raising=False)
    assert r.main([name])==0
    assert json.loads(capsys.readouterr().out)=={"status":"ok",**expected}
    assert all(s.closed for s in streams)
    assert [call.args[0] for call in reader.call_args_list]==list(inputs)
    fake=Mock(return_value=9)
    monkeypatch.setattr(r.os,"open",fake)
    for call in reader.call_args_list:
        path=call.args[0]
        assert call.kwargs["opener"](path,os.O_WRONLY)==9
        fake.assert_called_with(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("err,status",[(PermissionError,"permission_denied"),(TimeoutError,"unavailable"),(IsADirectoryError,"unavailable")])
def test_independent_failure(name,inputs,expected,err,status,monkeypatch):
    stream=io.BytesIO()
    monkeypatch.setattr(stream,"read",Mock(side_effect=err("PRIVATE")))
    monkeypatch.setattr(r,"open",Mock(return_value=stream),raising=False)
    assert agent_tools.execute(name,{})=={"status":status}
    assert stream.closed

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("invalid",[None,["private"],{"path":"/etc/shadow"},{"command":"SECRET"}])
def test_independent_no_input_override(name,inputs,expected,invalid,monkeypatch):
    blocker=Mock(side_effect=AssertionError("must not read"))
    monkeypatch.setattr(r,"open",blocker,raising=False)
    assert agent_tools.execute(name,invalid)=={"error":"Expected an empty object"}
    blocker.assert_not_called()

@pytest.mark.parametrize("name,inputs,expected",CASES)
def test_independent_oversize(name,inputs,expected,monkeypatch):
    monkeypatch.setattr(r,"open",Mock(return_value=Sized(b"1"*33)),raising=False)
    assert r.TOOLS[name]()=={"status":"invalid_or_oversized"}

@pytest.mark.parametrize("name,data,status,fields",[
 ("get_hung_task_timeout",b"0\n","ok",{"timeout_seconds":0,"disabled":True}),
 ("get_hung_task_timeout",b"18446744073709551616","invalid_or_oversized",{}),
 ("get_hung_task_timeout",b"+10","invalid_or_oversized",{}),
 ("get_panic_reboot_policy",b"-2147483649","invalid_or_oversized",{}),
 ("get_panic_reboot_policy",b"2147483648","invalid_or_oversized",{}),
 ("get_panic_reboot_policy",b"2147483647","ok",{"mode":"delayed","delay_seconds":2147483647}),
 ("get_panic_reboot_policy",b"0","ok",{"mode":"wait_indefinitely","delay_seconds":None}),
 ("get_panic_reboot_policy",b"1e3","invalid_or_oversized",{}),
 ("get_crash_kernel_status",b"1","ok",{"loaded":True}),
 ("get_crash_kernel_status",b"01","invalid_or_oversized",{}),
 ("get_crash_kernel_status",b"2","invalid_or_oversized",{}),
 ("get_crash_kernel_status",b"1\nPRIVATE","invalid_or_oversized",{}),
])
def test_independent_values(name,data,status,fields,monkeypatch):
    monkeypatch.setattr(r,"open",Mock(return_value=io.BytesIO(data)),raising=False)
    assert r.TOOLS[name]()=={"status":status,**fields}

@pytest.mark.parametrize("flag,threshold,status,fields",[
 (b"0",b"10","ok",{"watchdog_switch":False,"threshold_seconds":10}),
 (b"1",b"18446744073709551616","invalid_or_oversized",{}),
 (b"1",b"-1","invalid_or_oversized",{}),
 (b"true",b"10","invalid_or_oversized",{}),
])
def test_independent_watchdog(flag,threshold,status,fields,monkeypatch):
    monkeypatch.setattr(r,"open",Mock(side_effect=[io.BytesIO(flag),io.BytesIO(threshold)]),raising=False)
    assert r.get_lockup_watchdog()=={"status":status,**fields}

def test_registry_milestone_without_invoking_tools():
    names=[s["function"]["name"] for s in agent_tools.tool_schemas()]
    excluded={"propose_file_write","propose_action","generate_fix_guide"}
    assert len(names)==len(set(names))==103
    assert excluded <= set(names)
    assert len(set(names)-excluded)==100
    assert len(agent_tools._LOCAL_TOOLS)==64

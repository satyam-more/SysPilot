"""Independent fixed-source fixture coverage for cgroup tools."""
import contextlib
import io
import json
import os
from unittest.mock import Mock
import pytest
from backend.mcp_server import agent_tools, cgroup as c

ROOT="/sys/fs/cgroup/"
CASES=[
 ("get_cgroup_cpu_quota", {"cpu.max":b"max 50000\n"}, {"quota_us":None,"period_us":50000}),
 ("get_cgroup_memory_limits", {"memory.current":b"18446744073709551615\n","memory.high":b"0\n","memory.max":b"1\n"}, {"current_bytes":2**64-1,"high_bytes":0,"max_bytes":1}),
 ("get_cgroup_task_limit", {"pids.current":b"123\n","pids.max":b"0\n"}, {"current_tasks":123,"max_tasks":0}),
 ("get_cgroup_cpu_set", {"cpuset.cpus.effective":b"2-5,7,4294967295\n"}, {"effective_cpus":6}),
 ("get_cgroup_io_limits", {"io.max":b"8:0 wiops=max wbps=1 riops=42 rbps=max\n179:1 rbps=max wbps=max riops=max wiops=7\n"}, {"device_rows":2,"bandwidth_limited":1,"iops_limited":2}),
]
class Sized(io.BytesIO):
    def __init__(self,data,limit): super().__init__(data);self.limit=limit
    def read(self,n=-1): assert n==self.limit+1;return super().read(n)

@pytest.mark.parametrize("name,inputs,expected",CASES)
def test_independent_result(name,inputs,expected,monkeypatch,capsys):
    streams=[]
    def read(path,mode,**kwargs):
        assert path.startswith(ROOT) and mode=="rb"
        key=path.removeprefix(ROOT)
        f=Sized(inputs[key],65536 if key=="io.max" else 4096 if key=="cpuset.cpus.effective" else 64)
        streams.append(f)
        return f
    opener=Mock(side_effect=read)
    monkeypatch.setattr(c,"open",opener,raising=False)
    assert c.main([name])==0
    assert json.loads(capsys.readouterr().out)=={"status":"ok",**expected}
    assert all(f.closed for f in streams)
    assert [call.args[0] for call in opener.call_args_list]==[ROOT+key for key in inputs]
    fake=Mock(return_value=9)
    monkeypatch.setattr(c.os,"open",fake)
    for call in opener.call_args_list:
        assert call.kwargs["opener"](call.args[0],os.O_RDWR)==9
        fake.assert_called_with(call.args[0],os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("err,status",[(PermissionError,"permission_denied"),(TimeoutError,"unavailable"),(IsADirectoryError,"unavailable")])
def test_independent_failure(name,inputs,expected,err,status,monkeypatch):
    stream=io.BytesIO()
    monkeypatch.setattr(stream,"read",Mock(side_effect=err("PRIVATE")))
    monkeypatch.setattr(c,"open",Mock(return_value=stream),raising=False)
    assert agent_tools.execute(name,{})=={"status":status}
    assert stream.closed

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("invalid",[None,["private"],{"path":"/etc/shadow"},{"command":"SECRET"}])
def test_independent_no_input_override(name,inputs,expected,invalid,monkeypatch):
    blocker=Mock(side_effect=AssertionError("must not read"))
    monkeypatch.setattr(c,"open",blocker,raising=False)
    assert agent_tools.execute(name,invalid)=={"error":"Expected an empty object"}
    blocker.assert_not_called()

@pytest.mark.parametrize("name,data",[
 ("get_cgroup_cpu_quota",b"0 100"),
 ("get_cgroup_cpu_quota",b"max 0"),
 ("get_cgroup_cpu_quota",b"1  100"),
 ("get_cgroup_cpu_quota",b"18446744073709551616 100"),
 ("get_cgroup_cpu_quota",b"max\t100"),
 ("get_cgroup_memory_limits",b"+1"),
 ("get_cgroup_task_limit",b"-1"),
 ("get_cgroup_cpu_set",b"2-5,4-6"),
 ("get_cgroup_cpu_set",b"2-1"),
 ("get_cgroup_cpu_set",b"0,0"),
 ("get_cgroup_cpu_set",b"4294967296"),
 ("get_cgroup_cpu_set",b"7,"),
 ("get_cgroup_cpu_set",b"1-2-3"),
 ("get_cgroup_io_limits",b"8:1 rbps=1 wbps=2 riops=3 wiops=4\n8:1 rbps=1 wbps=2 riops=3 wiops=4\n"),
 ("get_cgroup_io_limits",b"8:1 rbps=1 rbps=2 riops=3 wiops=4"),
 ("get_cgroup_io_limits",b"8:1 rbps=1 wbps=-2 riops=3 wiops=4"),
 ("get_cgroup_io_limits",b"8:1 rbps=1 wbps=max riops=3 secret=4"),
 ("get_cgroup_io_limits",b"device rbps=1 wbps=2 riops=3 wiops=4"),
])
def test_independent_invalid(name,data,monkeypatch):
    monkeypatch.setattr(c,"open",Mock(return_value=io.BytesIO(data)),raising=False)
    assert c.TOOLS[name]() == {"status":"invalid_or_oversized"}

@pytest.mark.parametrize("name,data,expected",[
 ("get_cgroup_cpu_set",b"0-4294967295",{"status":"ok","effective_cpus":2**32}),
 ("get_cgroup_cpu_set",b"",{"status":"unavailable"}),
 ("get_cgroup_io_limits",b"",{"status":"ok","device_rows":0,"bandwidth_limited":0,"iops_limited":0}),
 ("get_cgroup_io_limits",b"0:0 rbps=max wbps=max riops=max wiops=max",{"status":"ok","device_rows":1,"bandwidth_limited":0,"iops_limited":0}),
])
def test_independent_edge(name,data,expected,monkeypatch):
    monkeypatch.setattr(c,"open",Mock(return_value=io.BytesIO(data)),raising=False)
    assert c.TOOLS[name]()==expected

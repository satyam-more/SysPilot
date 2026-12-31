"""Independent fixture-only scheduling tests."""
import io
import json
import os
from unittest.mock import Mock

import pytest
from backend.mcp_server import agent_tools, scheduling as s

P="/proc/stat"
S="/proc/schedstat"
R="/proc/sys/kernel/sched_rt_period_us"
U="/proc/sys/kernel/sched_rt_runtime_us"
Q="/proc/sys/kernel/sched_rr_timeslice_ms"
CASES = [
 ("get_task_churn", {P:b"cpu 0 1\nctxt 18446744073709551615\nPRIVATE owner\nprocesses 0\n"}, {"context_switches":2**64-1,"tasks_created":0}),
 ("get_cpu_steal", {P:b"cpu 0 0 0 0 0 0 0 18446744073709551615 123 456\ncpu1 7 8 9\n"}, {"steal_ticks":2**64-1,"total_ticks":2**64-1}),
 ("get_runqueue_delay", {S:b"version 16\ntimestamp 123\ncpu12 0 0 0 0 0 0 7 18446744073709551615 0\ndomain0 private\ncpu99 0 0 0 0 0 0 8 2 3\n"}, {"queue_wait_ns":2**64+1,"timeslices":3}),
 ("get_realtime_budget", {R:b"1\n",U:b"1\n"}, {"period_us":1,"runtime_us":1}),
 ("get_round_robin_slice", {Q:b"18446744073709551615\n"}, {"timeslice_ms":2**64-1}),
]

class Sized(io.BytesIO):
    def __init__(self, data, limit): super().__init__(data); self.limit=limit
    def read(self, n=-1): assert n==self.limit+1; return super().read(n)

@pytest.mark.parametrize("name,inputs,expected",CASES)
def test_independent_exact_result(name,inputs,expected,monkeypatch,capsys):
    opened=[]
    def source(path,mode,**kwargs):
        assert mode=="rb" and path in inputs
        opened.append(path)
        stream=Sized(inputs[path],32 if path.startswith("/proc/sys/") else 65536)
        return stream
    reader=Mock(side_effect=source)
    monkeypatch.setattr(s,"open",reader,raising=False)
    assert s.main([name]) == 0
    assert json.loads(capsys.readouterr().out)=={"status":"ok",**expected}
    assert opened==list(inputs)
    fake=Mock(return_value=42)
    monkeypatch.setattr(s.os,"open",fake)
    for call in reader.call_args_list:
        assert call.kwargs["opener"](call.args[0],os.O_WRONLY)==42
        fake.assert_called_with(call.args[0],os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("err,status",[(PermissionError,"permission_denied"),(TimeoutError,"unavailable"),(IsADirectoryError,"unavailable")])
def test_independent_read_exception(name,inputs,expected,err,status,monkeypatch):
    stream=io.BytesIO()
    monkeypatch.setattr(stream,"read",Mock(side_effect=err("SECRET")))
    monkeypatch.setattr(s,"open",Mock(return_value=stream),raising=False)
    assert agent_tools.execute(name,{})=={"status":status}
    assert stream.closed

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("invalid", [None, ["x"], {"path":"/etc/shadow"}, {"command":"SECRET"}])
def test_independent_no_overrides(name,inputs,expected,invalid,monkeypatch):
    blocker=Mock(side_effect=AssertionError("must not read"))
    monkeypatch.setattr(s,"open",blocker,raising=False)
    assert agent_tools.execute(name,invalid)=={"error":"Expected an empty object"}
    blocker.assert_not_called()

@pytest.mark.parametrize("name,data",[
 ("get_task_churn",b"ctxt +1\nprocesses 2"),
 ("get_task_churn",b"ctxt 1\nprocesses 2 trailing"),
 ("get_task_churn",b"ctxt 1\nprocesses 1e3"),
 ("get_cpu_steal",b"cpu 0 0 0 0 0 0 0 18446744073709551616"),
 ("get_cpu_steal",b"cpu 0 0 0 0 0 0 0 -1"),
 ("get_cpu_steal",b"cpu 0 0 0 0 0 0 0 0\ncpu 1 2 3 4 5 6 7 8"),
 ("get_runqueue_delay",b"version 15\ncpu0 0 0 0 0 0 0 0 -1 2"),
 ("get_runqueue_delay",b"version 17\ncpu000 0 0 0 0 0 0 0 1 2 extra"),
 ("get_round_robin_slice",b"1.0"),
 ("get_round_robin_slice",b"0x10"),
 ("get_round_robin_slice",b"1 2"),
 ("get_round_robin_slice",b"1"+b" "*32),
])
def test_independent_invalid(name,data,monkeypatch):
    monkeypatch.setattr(s,"open",Mock(return_value=io.BytesIO(data)),raising=False)
    assert s.TOOLS[name]() == {"status":"invalid_or_oversized"}

@pytest.mark.parametrize("period,runtime,status,expected",[
 (b"200",b"0","ok",0),(b"200",b"-1","ok",None),
 (b"1",b"2","invalid_or_oversized",None),(b"0",b"-1","invalid_or_oversized",None),
 (b"1",b"-01","invalid_or_oversized",None),(b"1",b"nan","invalid_or_oversized",None),
])
def test_independent_budget(period,runtime,status,expected,monkeypatch):
    monkeypatch.setattr(s,"open",Mock(side_effect=[io.BytesIO(period),io.BytesIO(runtime)]),raising=False)
    result=s.get_realtime_budget()
    assert result==({"status":"ok","period_us":int(period),"runtime_us":expected} if status=="ok" else {"status":status})

"""Independent fixture-only filesystem accounting checks."""
import io
import json
import os
from unittest.mock import Mock
import pytest
from backend.mcp_server import agent_tools, fs_accounting as f
ROOT="/proc/sys/fs/"
CASES=[
 ("get_dentry_cache",{ROOT+"dentry-state":b"18446744073709551615\t3 45 0 2 0\n"},{"allocated":2**64-1,"unused":3,"negative":2}),
 ("get_aio_capacity",{ROOT+"aio-nr":b"  100\n",ROOT+"aio-max-nr":b"18446744073709551615\n"},{"reserved_events":100,"max_events":2**64-1}),
 ("get_inotify_limits",{ROOT+"inotify/max_user_watches":b"1234\n",ROOT+"inotify/max_user_instances":b"0\n",ROOT+"inotify/max_queued_events":b"33\n"},{"watches_per_user":1234,"instances_per_user":0,"events_per_instance":33}),
 ("get_quota_cache",{ROOT+"quota/allocated_dquots":b"0\n",ROOT+"quota/free_dquots":b"0\n"},{"allocated_records":0,"free_records":0}),
 ("get_file_refaults",{"/proc/vmstat":b"workingset_activate_file 0\nPRIVATE secret\nworkingset_refault_file 18446744073709551615\n"},{"file_refaults":2**64-1,"file_activations":0}),
]
class Sized(io.BytesIO):
    def __init__(self,data,size):super().__init__(data);self.size=size
    def read(self,n=-1):assert n==self.size+1;return super().read(n)

@pytest.mark.parametrize("name,inputs,expected",CASES)
def test_independent_exact_result(name,inputs,expected,monkeypatch,capsys):
    streams=[]
    def read(path,mode,**kw):
        assert path in inputs and mode=="rb"
        stream=Sized(inputs[path],65536 if path=="/proc/vmstat" else 128)
        streams.append(stream)
        return stream
    reader=Mock(side_effect=read)
    monkeypatch.setattr(f,"open",reader,raising=False)
    assert f.main([name])==0
    assert json.loads(capsys.readouterr().out)=={"status":"ok",**expected}
    assert all(s.closed for s in streams)
    assert [call.args[0] for call in reader.call_args_list]==list(inputs)
    fake=Mock(return_value=9)
    monkeypatch.setattr(f.os,"open",fake)
    for call in reader.call_args_list:
        path=call.args[0]
        assert call.kwargs["opener"](path,os.O_WRONLY)==9
        fake.assert_called_with(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("err,status",[(PermissionError,"permission_denied"),(TimeoutError,"unavailable"),(IsADirectoryError,"unavailable")])
def test_independent_failure(name,inputs,expected,err,status,monkeypatch):
    stream=io.BytesIO()
    monkeypatch.setattr(stream,"read",Mock(side_effect=err("PRIVATE")))
    monkeypatch.setattr(f,"open",Mock(return_value=stream),raising=False)
    assert agent_tools.execute(name,{})=={"status":status}
    assert stream.closed

@pytest.mark.parametrize("name,inputs,expected",CASES)
@pytest.mark.parametrize("invalid",[None,["private"],{"path":"/etc/shadow"},{"command":"SECRET"}])
def test_independent_no_input_override(name,inputs,expected,invalid,monkeypatch):
    blocker=Mock(side_effect=AssertionError("must not read"))
    monkeypatch.setattr(f,"open",blocker,raising=False)
    assert agent_tools.execute(name,invalid)=={"error":"Expected an empty object"}
    blocker.assert_not_called()

@pytest.mark.parametrize("name,inputs,expected",CASES)
def test_independent_oversize(name,inputs,expected,monkeypatch):
    path=next(iter(inputs));size=65536 if path=="/proc/vmstat" else 128
    monkeypatch.setattr(f,"open",Mock(return_value=Sized(inputs[path].ljust(size+1,b" "),size)),raising=False)
    assert f.TOOLS[name]()=={"status":"invalid_or_oversized"}

@pytest.mark.parametrize("name,data,status",[
 ("get_dentry_cache",b"1 2 3 4 5","invalid_or_oversized"),
 ("get_dentry_cache",b"1 2 3 4 5 6 7","invalid_or_oversized"),
 ("get_dentry_cache",b"1 2 3 -1 5 6","invalid_or_oversized"),
 ("get_dentry_cache",b"1 2 3 4 18446744073709551616 6","invalid_or_oversized"),
 ("get_aio_capacity",b"+1","invalid_or_oversized"),
 ("get_aio_capacity",b"1.5","invalid_or_oversized"),
 ("get_inotify_limits",b"1e5","invalid_or_oversized"),
 ("get_inotify_limits",b"1 2","invalid_or_oversized"),
 ("get_quota_cache",b"-1","invalid_or_oversized"),
 ("get_quota_cache",b"none","invalid_or_oversized"),
 ("get_file_refaults",b"workingset_refault 5\nworkingset_activate 3","unavailable"),
 ("get_file_refaults",b"workingset_refault_file 5\n","unavailable"),
 ("get_file_refaults",b"workingset_refault_file 5\nworkingset_refault_file 6\n","invalid_or_oversized"),
 ("get_file_refaults",b"workingset_refault_file 5 6\nworkingset_activate_file 3","invalid_or_oversized"),
 ("get_file_refaults",b"workingset_refault_file 5\nworkingset_activate_file -1","invalid_or_oversized"),
])
def test_independent_invalid(name,data,status,monkeypatch):
    monkeypatch.setattr(f,"open",Mock(return_value=io.BytesIO(data)),raising=False)
    assert f.TOOLS[name]()=={"status":status}

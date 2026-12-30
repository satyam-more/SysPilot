"""Independent reliability fixture testing. Never access the running system."""
import contextlib,io,json,stat
from types import SimpleNamespace
from unittest.mock import MagicMock,Mock
import pytest
from backend.mcp_server import reliability as r,agent_tools as a
CASES={
'get_file_handle_use':({'/proc/sys/fs/file-nr':b'100\t20\t1000\n'}, {'in_use':80,'limit':1000}),
'get_oom_kills':({'/proc/vmstat':b'PRIVATE 89\npgpgin 9\noom_kill 7\n'}, {'oom_kills':7}),
'get_time_sync_marker':({}, {'marker_present':True}),
'get_suspend_outcomes':({'/sys/power/suspend_stats/success':b'12\n','/sys/power/suspend_stats/fail':b'2\n'}, {'success':12,'failed':2}),
'get_pcm_endpoints':({'/proc/asound/pcm':b'00-10: PRIVATE LABEL : capture 2\n00-11: SECRET : playback 1 : capture 3\n00-12: PRIVATE : playback 1\n'}, {'pcm_entries':3,'playback_entries':2,'capture_entries':2})}
@pytest.fixture
def fake(monkeypatch):
 o=MagicMock();o.lstat.return_value=SimpleNamespace(st_mode=stat.S_IFREG|0o600);o.open.return_value=17;op=Mock();monkeypatch.setattr(r,'os',o);monkeypatch.setattr(r,'open',op,raising=False);return o,op
@pytest.mark.parametrize('name',CASES)
@pytest.mark.parametrize('cli',[True,False])
def test_independent_entry(name,cli,fake):
 o,op=fake;inputs,expected=CASES[name];streams=[io.BytesIO(x) for x in inputs.values()];op.side_effect=streams
 if cli:
  with contextlib.redirect_stdout(io.StringIO()) as out:assert r.main([name])==0
  result=json.loads(out.getvalue())
 else:result=a.execute(name,{})
 assert result=={'status':'ok',**expected};assert 'PRIVATE' not in str(result) and 'SECRET' not in str(result)
 assert [x.args for x in op.call_args_list]==[(n,'rb') for n in inputs];assert all(s.closed for s in streams)
 for call,path in zip(op.call_args_list,inputs):assert call.kwargs['opener'](path,999)==17;o.open.assert_called_with(path,r.FLAGS)
 if not inputs:o.lstat.assert_called_once_with('/run/systemd/timesync/synchronized');op.assert_not_called()
 else:o.lstat.assert_not_called()
@pytest.mark.parametrize('name',CASES)
@pytest.mark.parametrize('err,status',[(PermissionError,'permission_denied'),(FileNotFoundError,'unavailable'),(OSError,'unavailable'),(ValueError,'invalid_or_oversized')])
def test_independent_errors(name,err,status,fake):
 o,op=fake;o.lstat.side_effect=op.side_effect=err('PRIVATE');assert r.TOOLS[name]()=={'status':status}
@pytest.mark.parametrize('name',CASES)
def test_invalid_arguments(name,fake):
 o,op=fake
 for args in (None,False,[],{'path':'/PRIVATE'},{'command':'SECRET'}):assert a.execute(name,args)=={'error':'Expected an empty object'}
 with contextlib.redirect_stderr(io.StringIO()) as out:assert r.main([name,'SECRET'])==2
 assert 'SECRET' not in out.getvalue();op.assert_not_called();o.lstat.assert_not_called();o.open.assert_not_called()
 schema=[s['function'] for s in a.tool_schemas() if s['function']['name']==name];assert len(schema)==1 and schema[0]['parameters']=={'type':'object','properties':{},'additionalProperties':False}
@pytest.mark.parametrize('raw',[b'10 20 100',b'1 0 0',b'1 0',b'1 0 100 PRIVATE',b'18446744073709551616 0 100',b'-1 0 100',b'x'*129,b'\xff'])
def test_handle_boundary(raw,fake):
 _,op=fake;op.return_value=io.BytesIO(raw);assert r.get_file_handle_use()=={'status':'invalid_or_oversized'}
@pytest.mark.parametrize('raw,status',[(b'pgpgin 4','unavailable'),(b'oom_kill 7\noom_kill 8','invalid_or_oversized'),(b'oom_kill -1','invalid_or_oversized'),(b'oom_kill 1 EXTRA','invalid_or_oversized'),(b'oom_kill 18446744073709551616','invalid_or_oversized'),(b'x'*65537,'invalid_or_oversized')])
def test_oom_counters(raw,status,fake):
 _,op=fake;op.return_value=io.BytesIO(raw);assert r.get_oom_kills()=={'status':status}
@pytest.mark.parametrize('mode',[stat.S_IFDIR|0o700,stat.S_IFLNK|0o777,stat.S_IFIFO|0o600])
def test_marker_non_regular_rejected(mode,fake):
 o,op=fake;o.lstat.return_value=SimpleNamespace(st_mode=mode);assert r.get_time_sync_marker()=={'status':'invalid_or_oversized'};op.assert_not_called()
@pytest.mark.parametrize('first,second',[(b'-1',b'0'),(b'3',b'-1'),(b'18446744073709551616',b'0'),(b'0',b'x'*33),(b'\xff',b'0')])
def test_suspend_no_partial_results(first,second,fake):
 _,op=fake;op.side_effect=[io.BytesIO(first),io.BytesIO(second)];assert r.get_suspend_outcomes()=={'status':'invalid_or_oversized'}
@pytest.mark.parametrize('raw',[b'PRIVATE : playback 1',b'00-01: PRIVATE : playback 0',b'00-01: PRIVATE : playback 1 : playback 2',b'00-01: PRIVATE : neither',b'00-01: PRIVATE : playback 18446744073709551616',b'x'*65537])
def test_pcm_malformed(raw,fake):
 _,op=fake;op.return_value=io.BytesIO(raw);assert r.get_pcm_endpoints()=={'status':'invalid_or_oversized'}
def test_pcm_empty_valid(fake):
 _,op=fake;op.return_value=io.BytesIO(b'');assert r.get_pcm_endpoints()=={'status':'ok','pcm_entries':0,'playback_entries':0,'capture_entries':0}

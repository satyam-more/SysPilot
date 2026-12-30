"""Independent fixture tests for fixed, aggregate policy indicators."""
import io,json,contextlib,os
from unittest.mock import MagicMock,Mock
import pytest
from backend.mcp_server import policy as p,agent_tools as a
CASES={
'get_aslr_policy':('/proc/sys/kernel/randomize_va_space',{'0':'disabled','1':'partial','2':'includes_heap'}),
'get_lockdown_policy':('/sys/kernel/security/lockdown',{'[none] integrity confidentiality':'none','none [integrity] confidentiality':'integrity','none integrity [confidentiality]':'confidentiality'}),
'get_selinux_policy':('/sys/fs/selinux/enforce',{'0':'permissive','1':'enforcing'}),
'get_yama_policy':('/proc/sys/kernel/yama/ptrace_scope',{'0':'classic','1':'restricted','2':'admin_only','3':'no_attach'}),
'get_unprivileged_bpf_policy':('/proc/sys/kernel/unprivileged_bpf_disabled',{'0':'allowed_by_setting','1':'disabled_until_reboot','2':'disabled_reversible'})}
@pytest.fixture
def fake(monkeypatch):
 o=MagicMock();o.open.return_value=17;op=Mock();monkeypatch.setattr(p,'os',o);monkeypatch.setattr(p,'open',op,raising=False);return o,op
@pytest.mark.parametrize('name',CASES)
def test_all_discrete_modes(name,fake):
 o,op=fake;path,modes=CASES[name]
 for raw,mode in modes.items():
  for cli in [True,False]:
   data=(raw+'\n' if cli else raw).encode();stream=io.BytesIO(data);stream.read=Mock(wraps=stream.read);op.return_value=stream
   if cli:
    with contextlib.redirect_stdout(io.StringIO()) as out:assert p.main([name])==0
    result=json.loads(out.getvalue())
   else:result=a.execute(name,{})
   assert result=={'status':'ok','mode':mode};assert stream.closed;stream.read.assert_called_once_with(129)
   assert op.call_args.args==(path,'rb');assert op.call_args.kwargs['opener'](path,os.O_RDWR)==17;o.open.assert_called_with(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
@pytest.mark.parametrize('name',CASES)
@pytest.mark.parametrize('raw',[b'',b'PRIVATE_SECRET',b'\xff',b'x'*129,b'x'*128,b'01\n',b'1\x00',b'1\r\n',b'1\n\n',b' 1',b'1 '])
def test_invalid_fixture(name,raw,fake):
 _,op=fake;stream=io.BytesIO(raw);stream.read=Mock(wraps=stream.read);op.return_value=stream;assert p.TOOLS[name]()=={'status':'invalid_or_oversized'};assert stream.closed;stream.read.assert_called_once_with(129)
@pytest.mark.parametrize('name',CASES)
@pytest.mark.parametrize('err,status',[(PermissionError,'permission_denied'),(FileNotFoundError,'unavailable'),(OSError,'unavailable')])
def test_unavailable_not_disabled(name,err,status,fake):
 _,op=fake;op.side_effect=err('PRIVATE SECRET');assert p.TOOLS[name]()=={'status':status}
@pytest.mark.parametrize('name',CASES)
def test_strict_schema_rejects_extra_arguments(name,fake):
 o,op=fake
 for arg in (None,False,[],{'path':'/private'},{'value':'SECRET'},{'write':True}):assert a.execute(name,arg)=={'error':'Expected an empty object'}
 with contextlib.redirect_stderr(io.StringIO()) as err:assert p.main([name,'SECRET'])==2
 assert 'SECRET' not in err.getvalue();o.open.assert_not_called();op.assert_not_called();schema=[x['function'] for x in a.tool_schemas() if x['function']['name']==name];assert len(schema)==1 and schema[0]['parameters']=={'type':'object','properties':{},'additionalProperties':False}

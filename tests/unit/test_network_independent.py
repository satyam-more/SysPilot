import errno,io,contextlib,json
from types import SimpleNamespace
from unittest.mock import MagicMock,Mock,patch
import pytest
from backend.mcp_server import network as n,agent_tools as a
D='Inter-| Receive | Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed\n'
R='Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\n'
CASES={
'get_link_states':('/sys/class/net/PRIVATE0/operstate','up',dict(up=1,down=0,lowerlayerdown=0,dormant=0,testing=0,unknown=0,notpresent=0)),
'get_packet_faults':('/proc/net/dev',D+' lo: 0 0 99 99 0 0 0 0 0 0 99 99 0 0 0 0\n PRIVATE: 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16\n',dict(rx_errors=3,rx_drops=4,tx_errors=11,tx_drops=12)),
'get_ipv4_defaults':('/proc/net/route',R+' PRIVATE 00000000 01020304 0001 0 0 0 00000000 0 0 0\n PRIVATE 00000000 01020304 0201 0 0 0 00000000 0 0 0\n PRIVATE 00000000 01020304 0000 0 0 0 00000000 0 0 0\n PRIVATE 01000000 01020304 0001 0 0 0 00FFFFFF 0 0 0\n',dict(defaults=3,up_nonreject=1)),
'get_resolver_config':('/etc/resolv.conf','search PRIVATE\nnameserver 127.0.0.53\nnameserver 2001:db8::1\nnameserver fe80::1%private\nnameserver PRIVATE\nnameserver 192.0.2.1 extra\n',dict(literal_entries=2,loopback=1,unsupported=3)),
'get_tcp_retransmissions':('/proc/net/snmp','Ip: PRIVATE SECRET\nTcp: RetransSegs AttemptFails MaxConn\nTcp: 17 2 -1\n',dict(retransmitted_segments=17,failed_attempts=2))}
@pytest.fixture
def fake(monkeypatch):
 o=MagicMock();o.scandir.return_value.__enter__.return_value=[SimpleNamespace(name='lo'),SimpleNamespace(name='PRIVATE0')];o.readlink.side_effect=OSError(errno.EINVAL,'PRIVATE');o.open.return_value=17
 monkeypatch.setattr(n,'os',o);op=Mock();monkeypatch.setattr(n,'open',op,raising=False);return o,op
@pytest.mark.parametrize('name',CASES)
def test_independent_cli_and_registry(name,fake):
 o,op=fake;path,data,exp=CASES[name]
 for cli in [True,False]:
  stream=io.BytesIO(data.encode());op.return_value=stream
  if cli:
   with contextlib.redirect_stdout(io.StringIO()) as out:assert n.main([name])==0
   result=json.loads(out.getvalue())
  else:result=a.execute(name,{})
  assert result=={'status':'ok',**exp};assert stream.closed;assert op.call_args.args==(path,'rb');assert op.call_args.kwargs['opener'](path,123)==17
  o.open.assert_called_with(path,n.FLAGS);assert 'PRIVATE' not in str(result)
@pytest.mark.parametrize('name',CASES)
@pytest.mark.parametrize('data,status',[(PermissionError('SECRET'),'permission_denied'),(FileNotFoundError('SECRET'),'unavailable'),(OSError('SECRET'),'unavailable'),(b'\xff','invalid_or_oversized'),(b'x'*65537,'invalid_or_oversized')])
def test_independent_errors(name,data,status,fake):
 o,op=fake
 if isinstance(data,Exception):op.side_effect=data
 else:op.return_value=io.BytesIO(data)
 assert n.TOOLS[name]()=={'status':status}
@pytest.mark.parametrize('name',CASES)
def test_independent_reject_arguments(name,fake):
 o,op=fake
 for args in (None,[],False,{'path':'/PRIVATE'},{'cmd':'SECRET'}):assert a.execute(name,args)=={'error':'Expected an empty object'}
 with contextlib.redirect_stderr(io.StringIO()) as err:assert n.main([name,'SECRET'])==2
 assert 'SECRET' not in err.getvalue();op.assert_not_called();o.scandir.assert_not_called();o.readlink.assert_not_called()
 s=[x['function'] for x in a.tool_schemas() if x['function']['name']==name];assert len(s)==1 and s[0]['parameters']['additionalProperties'] is False
@pytest.mark.parametrize('entries,content',[(['..'],b'up'),(['bad/name'],b'up'),(['a']*257,b'up'),(['a'],b'PRIVATE')])
def test_link_branches(entries,content,fake):
 o,op=fake;o.scandir.return_value.__enter__.return_value=[SimpleNamespace(name=x) for x in entries];op.side_effect=lambda *a,**k:io.BytesIO(content)
 assert n.get_link_states()=={'status':'invalid_or_oversized'}
@pytest.mark.parametrize('raw',[D.replace('Inter-|','BAD'),D.replace('face','BAD'),D+' : 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n',D+' eth123: 0 0 0 0\n',D+' eth123: 0 0 18446744073709551616 0 0 0 0 0 0 0 0 0 0 0 0 0\n'])
def test_packet_bad_headers_values(raw,fake):
 _,op=fake;op.return_value=io.BytesIO(raw.encode());assert n.get_packet_faults()=={'status':'invalid_or_oversized'}
@pytest.mark.parametrize('raw',[R.replace('Iface','BAD'),R+'bad row\n',R+' x 00000000 00000000 BADFLAG 0 0 0 00000000 0 0 0\n',R+' x 00000000 SECRET 0001 0 0 0 00000000 0 0 0\n'])
def test_route_bad_rows(raw,fake):
 _,op=fake;op.return_value=io.BytesIO(raw.encode());assert n.get_ipv4_defaults()=={'status':'invalid_or_oversized'}
@pytest.mark.parametrize('target,path',[('/run/systemd/resolve/stub-resolv.conf','/run/systemd/resolve/stub-resolv.conf'),('../run/NetworkManager/resolv.conf','/run/NetworkManager/resolv.conf')])
def test_resolver_allowlisted_links(target,path,fake):
 o,op=fake;o.readlink.side_effect=None;o.readlink.return_value=target;op.return_value=io.BytesIO(b'nameserver ::1\n');assert n.get_resolver_config()=={'status':'ok','literal_entries':1,'loopback':1,'unsupported':0};assert op.call_args.args==(path,'rb')
def test_resolver_reject_private_target(fake):
 o,op=fake;o.readlink.side_effect=None;o.readlink.return_value='/PRIVATE/secrets';assert n.get_resolver_config()=={'status':'unavailable'};op.assert_not_called()
def test_resolver_other_readlink_error(fake):
 o,op=fake;o.readlink.side_effect=PermissionError(errno.EACCES,'PRIVATE');assert n.get_resolver_config()=={'status':'permission_denied'};op.assert_not_called()
@pytest.mark.parametrize('raw',['Tcp: RetransSegs AttemptFails\nTcp: 1\n','Tcp: RetransSegs RetransSegs\nTcp: 1 2\n','Tcp: Other AttemptFails\nTcp: 1 2\n','Tcp: RetransSegs AttemptFails\nTcp: 18446744073709551616 2\n','Other: PRIVATE\n'])
def test_tcp_invalid(raw,fake):
 _,op=fake;op.return_value=io.BytesIO(raw.encode());assert n.get_tcp_retransmissions()=={'status':'invalid_or_oversized'}

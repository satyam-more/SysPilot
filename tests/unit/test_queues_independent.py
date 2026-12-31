"""Independent passive network counter fixtures; no live networking."""
import io
import json
import os
from unittest.mock import Mock
import pytest
from backend.mcp_server import agent_tools, queues as q

N="/proc/net/netstat"; S="/proc/net/snmp"; F="/proc/net/softnet_stat"
CASES=[
 ("get_listen_queue",N,b"IpExt: Secret\nIpExt: 123\nTcpExt: ListenDrops Extra ListenOverflows\nTcpExt: 18446744073709551615 PRIVATE 0\n",{"listen_overflows":0,"listen_drops":2**64-1}),
 ("get_udp_buffer_errors",S,b"Udp: SndbufErrors Extra RcvbufErrors\nUdp: 0 -1 18446744073709551615\n",{"receive_buffer_errors":2**64-1,"send_buffer_errors":0}),
 ("get_ipv4_reassembly",S,b"Ip: ReasmFails ReasmReqds ReasmOKs\nIp: 7 18446744073709551615 4\n",{"fragments_received":2**64-1,"datagrams_reassembled":4,"reassembly_failures":7}),
 ("get_tcp_memory_pressure",N,b"TcpExt: TCPRcvQDrop Extra TCPMemoryPressures\nTcpExt: 0 PRIVATE 18446744073709551615\n",{"memory_pressure_events":2**64-1,"receive_queue_drops":0}),
 ("get_softnet_backlog",F,b"ffffffff FFFFFFFF 00000000 PRIVATE\n00000001 00000002 ABCDEF01\n",{"processed":2**32,"backlog_drops":2**32+1,"time_squeeze":0xabcdef01}),
]
class Sized(io.BytesIO):
    def read(self,n=-1): assert n==65537;return super().read(n)

@pytest.mark.parametrize("name,path,data,expected",CASES)
def test_independent_result(name,path,data,expected,monkeypatch,capsys):
    s=Sized(data)
    reader=Mock(return_value=s)
    monkeypatch.setattr(q,"open",reader,raising=False)
    assert q.main([name])==0
    assert json.loads(capsys.readouterr().out)=={"status":"ok",**expected}
    assert reader.call_args.args==(path,"rb") and s.closed
    fake=Mock(return_value=9)
    monkeypatch.setattr(q.os,"open",fake)
    assert reader.call_args.kwargs["opener"](path,os.O_WRONLY)==9
    fake.assert_called_once_with(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)

@pytest.mark.parametrize("name,path,data,expected",CASES)
@pytest.mark.parametrize("err,status",[(PermissionError,"permission_denied"),(TimeoutError,"unavailable"),(IsADirectoryError,"unavailable")])
def test_independent_failures(name,path,data,expected,err,status,monkeypatch):
    s=io.BytesIO()
    monkeypatch.setattr(s,"read",Mock(side_effect=err("PRIVATE")))
    monkeypatch.setattr(q,"open",Mock(return_value=s),raising=False)
    assert agent_tools.execute(name,{})=={"status":status}
    assert s.closed

@pytest.mark.parametrize("name,path,data,expected",CASES)
@pytest.mark.parametrize("invalid",[None,["private"],{"path":"/etc/shadow"},{"command":"SECRET"}])
def test_independent_reject_override(name,path,data,expected,invalid,monkeypatch):
    blocker=Mock(side_effect=AssertionError("must not read"))
    monkeypatch.setattr(q,"open",blocker,raising=False)
    assert agent_tools.execute(name,invalid)=={"error":"Expected an empty object"}
    blocker.assert_not_called()

@pytest.mark.parametrize("name,path,data,expected",CASES)
def test_independent_oversize(name,path,data,expected,monkeypatch):
    monkeypatch.setattr(q,"open",Mock(return_value=Sized(data.ljust(65537,b" "))),raising=False)
    assert q.TOOLS[name]()=={"status":"invalid_or_oversized"}

@pytest.mark.parametrize("name,data,status",[
 ("get_listen_queue",b"TcpExt: ListenDrops ListenOverflows\nTcpExt: -1 0","invalid_or_oversized"),
 ("get_listen_queue",b"TcpExt: ListenDrops ListenOverflows\nTcpExt: 1 0\nTcpExt: 2 4","invalid_or_oversized"),
 ("get_listen_queue",b"TcpExt: ListenDrops ListenDrops\nTcpExt: 1 2","invalid_or_oversized"),
 ("get_udp_buffer_errors",b"UdpLite: RcvbufErrors SndbufErrors\nUdpLite: 1 2","unavailable"),
 ("get_udp_buffer_errors",b"Udp: SndbufErrors\nUdp: 2","unavailable"),
 ("get_udp_buffer_errors",b"Udp: SndbufErrors RcvbufErrors\nUdp: 1e3 0","invalid_or_oversized"),
 ("get_ipv4_reassembly",b"Ip: ReasmReqds ReasmOKs ReasmFails\nIp: 1 2","invalid_or_oversized"),
 ("get_ipv4_reassembly",b"Ip: ReasmReqds ReasmOKs ReasmFails\nIp: 18446744073709551616 2 0","invalid_or_oversized"),
 ("get_tcp_memory_pressure",b"TcpExt: TCPRcvQDrop TCPMemoryPressures\nTcpExt: 0 +1","invalid_or_oversized"),
 ("get_tcp_memory_pressure",b"TcpExt: TCPRcvQDrop\nTcpExt: 1","unavailable"),
 ("get_softnet_backlog",b"","unavailable"),
 ("get_softnet_backlog",b"00000001 00000002","invalid_or_oversized"),
 ("get_softnet_backlog",b"00000001 00000002 0000000g","invalid_or_oversized"),
 ("get_softnet_backlog",b"000000001 00000002 00000003","invalid_or_oversized"),
 ("get_softnet_backlog",b"00000001 00000002 00000003\n\n","invalid_or_oversized"),
])
def test_independent_parse_errors(name,data,status,monkeypatch):
    monkeypatch.setattr(q,"open",Mock(return_value=io.BytesIO(data)),raising=False)
    assert q.TOOLS[name]()=={"status":status}

"""Independent storage QA. All system reads are replaced with fixtures."""
import contextlib,io,json
from types import SimpleNamespace
from unittest.mock import MagicMock,Mock
import pytest
from backend.mcp_server import storage as s, agent_tools as a
MOUNT='1 0 0:1 / /PRIVATE ro,nodev - ext4 SECRET rw\n2 0 0:2 / / rw - tmpfs PRIVATE ro\n3 0 0:3 / /SECRET ro - overlay PRIVATE rw\n'
MD='Personalities : [raid1]\nSECRET : active raid1\n  13 blocks [3/2] [UU_]\n  14 blocks [2/2] [UU]\n unused devices: <none>\n'
DISK='8 0 PRIVATE 4 0 3 20 2 0 4 10 0 0 0\n8 1 SECRET 6 0 0 30 8 0 0 30 0 0 0\n'
LOG=[b'3,1,1,-;BTRFS corruption PRIVATE',b'4,2,2,-;ext3-fs aborted SECRET',b'5,3,3,-;xfs error',b'2,4,4,-;unrelated error',b'3,5,5,-;xfs mounted',BlockingIOError()]
CASES={'get_root_inodes':('/',b'',{'total':100,'free':25,'used_percent':75.0}), 'get_readonly_mounts':('/proc/self/mountinfo',MOUNT.encode(),{'mounts':3,'read_only':2}), 'get_md_redundancy':('/proc/mdstat',MD.encode(),{'slot_maps':2,'maps_missing_members':1}), 'get_filesystem_errors':('/dev/kmsg',b'',{'records_scanned':5,'matches':2,'limit_reached':False}), 'get_block_io_timing':('/proc/diskstats',DISK.encode(),{'mean_read_ms':5.0,'mean_write_ms':4.0})}
@pytest.fixture
def fake(monkeypatch):
 o=MagicMock();o.statvfs.return_value=SimpleNamespace(f_files=100,f_ffree=25);o.open.return_value=17;o.read.side_effect=LOG
 monkeypatch.setattr(s,'os',o);monkeypatch.setattr(s.hardware,'os',o);op=Mock();monkeypatch.setattr(s,'open',op,raising=False);return o,op
@pytest.mark.parametrize('name',CASES)
@pytest.mark.parametrize('cli',[True,False])
def test_separate_entrypoints(name,cli,fake):
 o,op=fake;path,data,expected=CASES[name];f=io.BytesIO(data);op.return_value=f
 if cli:
  with contextlib.redirect_stdout(io.StringIO()) as out:assert s.main([name])==0
  result=json.loads(out.getvalue())
 else:result=a.execute(name,{})
 assert result=={'status':'ok',**expected};assert 'PRIVATE' not in str(result) and 'SECRET' not in str(result)
 if name=='get_root_inodes':o.statvfs.assert_called_once_with('/');op.assert_not_called()
 elif name=='get_filesystem_errors':o.open.assert_called_once_with('/dev/kmsg',s.hardware.FLAGS);o.close.assert_called_once_with(17);assert all(x.args==(17,8192) for x in o.read.call_args_list)
 else:assert op.call_args.args==(path,'rb');assert f.closed;assert op.call_args.kwargs['opener'](path,999)==17;o.open.assert_called_once_with(path,s.FLAGS)
@pytest.mark.parametrize('name',CASES)
@pytest.mark.parametrize('err,status',[(PermissionError,'permission_denied'),(FileNotFoundError,'unavailable'),(ValueError,'invalid_or_oversized'),(OSError,'unavailable')])
def test_independent_failure(name,err,status,fake):
 o,op=fake;o.statvfs.side_effect=o.open.side_effect=op.side_effect=err('SECRET')
 assert s.TOOLS[name]()=={'status':status}
@pytest.mark.parametrize('name',CASES)
def test_agent_rejects_arguments(name,fake):
 o,op=fake
 for args in (None,False,[],{'path':'/PRIVATE'},{'cmd':'SECRET'}):assert a.execute(name,args)=={'error':'Expected an empty object'}
 with contextlib.redirect_stderr(io.StringIO()) as err:assert s.main([name,'SECRET'])==2
 assert 'SECRET' not in err.getvalue();o.open.assert_not_called();o.statvfs.assert_not_called();op.assert_not_called()
 schema=[x['function'] for x in a.tool_schemas() if x['function']['name']==name];assert len(schema)==1 and schema[0]['parameters']['additionalProperties'] is False
@pytest.mark.parametrize('total,free,status',[(0,0,'unavailable'),(2**64-1,0,'unavailable'),(100,101,'invalid_or_oversized'),(100,-1,'invalid_or_oversized'),(2**64,1,'invalid_or_oversized')])
def test_inode_boundaries(total,free,status,fake):
 o,_=fake;o.statvfs.return_value=SimpleNamespace(f_files=total,f_ffree=free);assert s.get_root_inodes()=={'status':status}
@pytest.mark.parametrize('raw,status',[(b'','unavailable'),(b'\xff','invalid_or_oversized'),(b'x'*262145,'invalid_or_oversized'),(b'1 0 0:1 / / ro,rw - ext4 PRIVATE rw','invalid_or_oversized'),(b'bad - ext4','invalid_or_oversized'),(b'1 0 0:1 / / invalid - ext4 PRIVATE rw','invalid_or_oversized')])
def test_mount_boundaries(raw,status,fake):
 _,op=fake;op.return_value=io.BytesIO(raw);assert s.get_readonly_mounts()=={'status':status}
@pytest.mark.parametrize('raw',[b'bad header',b'Personalities : [raid1]\n13 blocks [3/2] [UU]',b'Personalities : [raid1]\n13 blocks [2/2] [U_]',b'Personalities : [raid1]\n13 blocks [2/x] [UU]',b'x'*65537])
def test_md_invalid_slot_maps(raw,fake):
 _,op=fake;op.return_value=io.BytesIO(raw);assert s.get_md_redundancy()=={'status':'invalid_or_oversized'}
def test_md_no_maps_not_failure(fake):
 _,op=fake;op.return_value=io.BytesIO(b'Personalities :\nunused devices: <none>\n');assert s.get_md_redundancy()=={'status':'ok','slot_maps':0,'maps_missing_members':0}
@pytest.mark.parametrize('rec,status',[([b'bad SECRET'],'invalid_or_oversized'),([BlockingIOError()],'unavailable'),([OSError('PRIVATE')],'unavailable')])
def test_filesystem_kernel_cleanup(rec,status,fake):
 o,_=fake;o.read.side_effect=rec;assert s.get_filesystem_errors()=={'status':status};o.close.assert_called_once_with(17)
def test_filesystem_bound(fake):
 o,_=fake;o.read.side_effect=[b'3,1,1,-;ext4-fs error SECRET']*256+[AssertionError('overread')];assert s.get_filesystem_errors()=={'status':'ok','records_scanned':256,'matches':256,'limit_reached':True};assert o.read.call_count==256;o.close.assert_called_once_with(17)
@pytest.mark.parametrize('raw,status',[(b'','unavailable'),(b'bad row','invalid_or_oversized'),(b'8 0 SECRET 18446744073709551616 0 3 20 2 0 4 10 0 0 0','invalid_or_oversized'),(b'8 0 SECRET 4 0 3 -20 2 0 4 10 0 0 0','invalid_or_oversized'),(b'x'*131073,'invalid_or_oversized')])
def test_diskstats_bounds(raw,status,fake):
 _,op=fake;op.return_value=io.BytesIO(raw);assert s.get_block_io_timing()=={'status':status}
def test_disk_no_completions(fake):
 _,op=fake;op.return_value=io.BytesIO(b'8 0 SECRET 0 0 0 0 0 0 0 0 0 0 0');assert s.get_block_io_timing()=={'status':'ok','mean_read_ms':None,'mean_write_ms':None}

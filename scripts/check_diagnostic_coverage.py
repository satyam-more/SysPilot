import sys,os,dis,types,collections,pathlib,json
root=pathlib.Path(__file__).resolve().parents[1];os.chdir(root)
sys.path.insert(0,str(root));target={str(root/'backend/mcp_server'/f'{n}.py'):n for n in ('performance','hardware','network','storage','policy','reliability','memory','scheduling','cgroup','queues','power','fs_accounting','recovery')}
# Block all real collectors and external operations during test execution.
def guard(event,args):
 if event in ('socket.connect','subprocess.Popen','os.system'):raise AssertionError('external operation blocked')
 if event in ('open','os.scandir','os.listdir','os.readlink') and args and isinstance(args[0],(str,bytes)) and os.fsdecode(args[0]).startswith(('/proc/','/sys/','/dev/kmsg','/etc/resolv.conf','/run/systemd/resolve/','/run/NetworkManager/','/run/resolvconf/')):raise AssertionError('real diagnostic read blocked')
sys.addaudithook(guard)
observed_lines=collections.defaultdict(set); observed_branches=collections.defaultdict(set)
def key(c):return (c.co_qualname,c.co_firstlineno,c.co_code)
def line(c,n):
 if c.co_filename in target:observed_lines[c.co_filename].add(n)
def branch(c,src,dst):
 if c.co_filename in target:observed_branches[(c.co_filename,key(c),src)].add(dst)
mon=sys.monitoring;t=mon.COVERAGE_ID;mon.use_tool_id(t,'SysPilot isolated QA');mon.register_callback(t,mon.events.LINE,line);mon.register_callback(t,mon.events.BRANCH,branch);mon.set_events(t,mon.events.LINE|mon.events.BRANCH)
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
from unittest.mock import Mock
os.statvfs=Mock(side_effect=AssertionError('real statvfs blocked'))
import pytest
# Run only the three read-only module suites, with all their collectors mocked.
res=pytest.main(['-o','addopts=','-q','-p','pytest_asyncio.plugin','tests/unit/test_performance.py','tests/unit/test_hardware.py','tests/unit/test_network.py','tests/unit/test_network_independent.py','tests/unit/test_storage.py','tests/unit/test_storage_independent.py','tests/unit/test_policy.py','tests/unit/test_policy_independent.py','tests/unit/test_reliability.py','tests/unit/test_reliability_independent.py','tests/unit/test_memory.py','tests/unit/test_memory_independent.py','tests/unit/test_scheduling.py','tests/unit/test_scheduling_independent.py','tests/unit/test_cgroup.py','tests/unit/test_cgroup_independent.py','tests/unit/test_queues.py','tests/unit/test_queues_independent.py','tests/unit/test_power.py','tests/unit/test_power_independent.py','tests/unit/test_fs_accounting.py','tests/unit/test_fs_accounting_independent.py','tests/unit/test_recovery.py','tests/unit/test_recovery_independent.py'])
# Exercise module __main__ wrapper with invalid argv; no host reads.
import runpy,contextlib,io,warnings
for name in target.values():
 old=sys.argv;sys.argv=[name,'invalid']
 with contextlib.redirect_stderr(io.StringIO()),warnings.catch_warnings():
  warnings.simplefilter('ignore',RuntimeWarning)
  try:runpy.run_module('backend.mcp_server.'+name,run_name='__main__')
  except SystemExit as e:assert e.code==2
 sys.argv=old
mon.set_events(t,0);mon.free_tool_id(t)
def flatten(c):
 yield c
 for x in c.co_consts:
  if isinstance(x,types.CodeType):yield from flatten(x)
report={}
for file,name in target.items():
 src=pathlib.Path(file).read_text();codes=list(flatten(compile(src,file,'exec')));lines=set();sites=[]
 for c in codes:
  for i in dis.get_instructions(c):
   if i.starts_line is not None and i.starts_line>0 and i.opname not in ('RESUME','CACHE','EXTENDED_ARG','NOP','COPY_FREE_VARS','MAKE_CELL','RETURN_GENERATOR'):lines.add(i.starts_line)
   if i.opname=='FOR_ITER' or ('JUMP' in i.opname and 'IF_' in i.opname):sites.append((c,i))
 hit_lines=lines & observed_lines[file];covered=sum(min(2,len(observed_branches[(file,key(c),i.offset)])) for c,i in sites)
 missing=[(c.co_qualname,i.positions.lineno,i.opname,len(observed_branches[(file,key(c),i.offset)])) for c,i in sites if len(observed_branches[(file,key(c),i.offset)])<2]
 report[name]={'executable_lines':len(lines),'lines_hit':len(hit_lines),'line_percent':round(100*len(hit_lines)/len(lines),2),'conditional_branch_outcomes':2*len(sites),'branch_outcomes_hit':covered,'branch_percent':round(100*covered/(2*len(sites)),2),'missing_lines':sorted(lines-hit_lines),'uncovered_branch_sites':missing}
print(json.dumps(report,indent=2));sys.exit(int(res) or (1 if any(v['line_percent'] < 80 or v['branch_percent'] < 80 for v in report.values()) else 0))

import sys,os,dis,types,collections,pathlib,json
root=pathlib.Path(__file__).resolve().parents[1];os.chdir(root)
sys.path.insert(0,str(root));focus={n:None for n in ('local_diagnostics','mcp_server/diagnostic_tools','mcp_server/checked_read','mcp_server/sysagent','mcp_server/agent_tools','mcp_server/system_report')}
focus["mcp_server/diagnostics"]={"__getattr__","_run","_small","_attributes","_get_disks","get_gpu","get_cpu_info","get_peripherals","get_os_info","get_fan_speed","get_gpu_usage","get_bios_info","get_power_info","get_disk_health","get_boot_time_analysis","get_recent_installs","get_network","get_battery","list_startup_apps","check_system_issues"}
target={str(root/'backend'/f'{n}.py'):n for n in focus}
# Block all real collectors and external operations during test execution.
def guard(event,args):
 if event in ('socket.connect','subprocess.Popen','os.system'):raise AssertionError('external operation blocked')
 if event in ('open','os.scandir','os.listdir','os.readlink') and args and isinstance(args[0],(str,bytes)) and os.fsdecode(args[0]).startswith(('/proc/','/sys/','/dev/kmsg','/etc/xdg/autostart','/etc/resolv.conf','/run/systemd/resolve/','/run/NetworkManager/','/run/resolvconf/')):raise AssertionError('real diagnostic read blocked')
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
# Run fixture-only system and provider boundary suites.
res=pytest.main(['-o','addopts=','-q','--tb=short','-p','pytest_asyncio.plugin','tests/unit/test_diagnostics.py','tests/unit/test_local_diagnostics.py','tests/unit/test_system_harness.py','tests/unit/test_system_harness_independent.py','tests/unit/test_legacy_report.py','tests/unit/test_system_report.py'])
mon.set_events(t,0);mon.free_tool_id(t)
def flatten(c):
 yield c
 for x in c.co_consts:
  if isinstance(x,types.CodeType):yield from flatten(x)
report={}
for file,name in target.items():
 src=pathlib.Path(file).read_text();codes=list(flatten(compile(src,file,'exec')));lines=set();sites=[]
 for c in codes:
  if focus[name] and c.co_name not in focus[name]:continue
  for i in dis.get_instructions(c):
   if i.starts_line is not None and i.starts_line>0 and i.opname not in ('RESUME','CACHE','EXTENDED_ARG','NOP','COPY_FREE_VARS','MAKE_CELL','RETURN_GENERATOR'):lines.add(i.starts_line)
   if i.opname=='FOR_ITER' or ('JUMP' in i.opname and 'IF_' in i.opname):sites.append((c,i))
 hit_lines=lines & observed_lines[file];covered=sum(min(2,len(observed_branches[(file,key(c),i.offset)])) for c,i in sites)
 missing=[(c.co_qualname,i.positions.lineno,i.opname,len(observed_branches[(file,key(c),i.offset)])) for c,i in sites if len(observed_branches[(file,key(c),i.offset)])<2]
 report[name]={'executable_lines':len(lines),'lines_hit':len(hit_lines),'line_percent':round(100*len(hit_lines)/len(lines),2),'conditional_branch_outcomes':2*len(sites),'branch_outcomes_hit':covered,'branch_percent':round(100*covered/(2*len(sites)),2) if sites else 100.0,'missing_lines':sorted(lines-hit_lines),'uncovered_branch_sites':missing}
print(json.dumps(report,indent=2));sys.exit(int(res) or (1 if any(v['line_percent'] < 80 or v['branch_percent'] < 80 for v in report.values()) else 0))

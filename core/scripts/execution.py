"""RC2 delegated execution. No provider calls. Host execution is explicit and opt-in."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from uuid import uuid4

from evidence import need,nonempty as text
from storage import role_key,digest as sha,unique_fields as unique


def require_project(plan):
    base = Path(plan['learning']['project']).resolve(strict=True)
    need(base == Path.cwd().resolve(), 'wrong working directory for this dispatch')
    return base


def source(base, name, expected):
    need(text(name) and not Path(name).is_absolute() and ':' not in name
         and '..' not in Path(name).parts, 'relative project input required')
    path = (base / name).resolve(strict=True)
    need(path.is_relative_to(base) and path.is_file(), 'input outside project')
    raw = path.read_bytes()
    need(sha(raw) == expected, 'input changed: ' + name)
    return raw


def workspace(plan):
    base = require_project(plan)
    name = plan['execution'].get('workspace', '.')
    need(text(name) and not Path(name).is_absolute() and ':' not in name
         and '..' not in Path(name).parts, 'relative workspace required')
    path = (base / name).resolve(strict=True)
    need(path == base / name and path.is_dir(), 'workspace must be a real project directory')
    return path


def validate(plan):
    cfg = plan.get('execution')
    need(isinstance(cfg, dict), 'declare execution.runner and inputs before dispatch')
    need(cfg.get('runner') in ('worker','host') and isinstance(cfg.get('inputs'),dict)
         and cfg['inputs'], 'missing runner or locked inputs')
    need(all(text(k) and text(v) and re.fullmatch('[0-9a-f]{64}',v)
             for k,v in cfg['inputs'].items()), 'use SHA256 for locked inputs')
    workspace(plan)
    need(set(cfg) - {'workspace'} == ({'runner','inputs','host'} if cfg['runner']=='host'
                      else {'runner','inputs'}), 'unexpected execution fields')
    require_project(plan)
    if cfg['runner']=='host':
        need(isinstance(cfg.get('host'),dict),'missing host settings')
    if 'salvage' in cfg.get('host',{}):
        names = cfg['host']['salvage']
        need(isinstance(names,list) and names and all(text(n) and
             re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]*[.]py',n) for n in names)
             and len(set(names))==len(names), 'lock salvage filenames')
    if cfg['runner']=='host':
        spec = cfg['host']
        need(set(spec)-{'salvage'}=={'approved','authorization','entry','case','tests','timeout'}
             and spec['approved'] is True and text(spec['authorization']),
             'explicit host testing authorization required')
        rule = plan.get('contracts',{}).get(spec['case'],{})
        need(rule.get('kind')=='tests' and rule.get('env')=='local'
             and set(rule)=={'kind','env','target'}, 'host suite requires local tests contract')
        tests=spec['tests']
        need(type(tests) is list and len(tests)>=rule['target'] and all(map(text,tests))
             and len(set(tests))==len(tests), 'lock distinct test names')
        need(spec['entry'] in cfg['inputs'] and type(spec['timeout']) is int
             and 1<=spec['timeout']<=300, 'lock test driver and timeout')


def probe(plan,pin):
    """Run in the chosen runner context. Never run project code in this step."""
    base=require_project(plan)
    cfg=plan['execution']
    for name,expected in cfg['inputs'].items():
        source(base,name,expected)
    with tempfile.TemporaryDirectory(prefix='.mission-probe-',dir=base) as tmp:
        script="from pathlib import Path; p=Path('probe'); p.write_bytes(b'rc2'); print(p.read_bytes().decode())"
        try:
            p=subprocess.run([sys.executable,'-I','-B','-c',script],cwd=tmp,stdin=subprocess.DEVNULL,
                             timeout=10,capture_output=True)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('preflight timed out') from exc
        need(p.returncode==0 and p.stdout.strip()==b'rc2' and
             (Path(tmp)/'probe').read_bytes()==b'rc2', 'Python child read/write failed')
    return dict(pin=pin,runner=cfg['runner'],project=str(base),host=plan['learning']['host'],
                executable=str(Path(sys.executable).resolve()),version=list(sys.version_info[:3]),
                at=datetime.now(timezone.utc).isoformat())


def prechecked(plan,pin,receipt,runner,live=False):
    base=require_project(plan)
    cfg=plan['execution']
    need(receipt['pin']==pin and receipt['runner']==cfg['runner']==runner
         and receipt['project']==str(base) and receipt['host']==plan['learning']['host'],
         'preflight does not match plan or runner')
    seconds=(datetime.now(timezone.utc)-datetime.fromisoformat(receipt['at'])).total_seconds()
    need(0<=seconds<=900,'preflight expired, probe again')
    for name,expected in cfg['inputs'].items():
        source(base,name,expected)
    if live:
        need(receipt['executable']==str(Path(sys.executable).resolve())
             and receipt['version']==list(sys.version_info[:3]), 'runtime changed')


def role_ticket(state,role):
    return state['ticket'] if role=='builder' else state.get('review_ticket',state['ticket'])


def role_host(plan,role):
    return (plan.get('blind',{}).get('host') if role in ('draft','reviewer') else None) or plan['learning']['host']


def codex_error(plan,state):
    for entry in state.get('history',()):
        if entry.get('native',{}).get('state')!='errored':
            continue
        old=entry['child']
        role=old['role']
        current=state.get('children',{}).get(role)
        if current and role_host(plan,role)=='codex' and all(
                old[k]==current[k] for k in ('pin','round','ticket','parent','agent','role')):
            return f"Codex errored ({role} {old['agent']}), preserve evidence and pause or stop"


def child(state,doc):
    """Only accept explicit native handoffs. A successful launcher is never delivery."""
    role=doc['role']
    need(role in ('builder','reviewer') and state['phase']==('A' if role=='builder' else 'C'),
         'wrong phase for this role')
    need(doc['pin']==state['pin'] and doc['ticket']==role_ticket(state,role)
         and type(doc['round']) is int and doc['round']==state['retries']+1, 'stale child event')
    parent,agent=doc['parent'],doc['agent']
    need(all(text(v) and v==v.strip() for v in (parent,agent)) and role_key(parent)!=role_key(agent),
         'distinct native IDs required')
    key='bridge_id' if role=='reviewer' and state.get('bridged') else 'parent_id'
    if key=='bridge_id':
        need(role_key(parent) not in map(role_key,[state['parent_id'],*state['builders']])
             and role_key(agent)!=role_key(state['parent_id']),'invalid bridge identity')
    need(parent==state.setdefault(key,parent),'different parent')
    workers=state.setdefault('children',{})
    current=workers.get(role,{})
    before=current.get('status','pending')
    kind=doc['status']
    allowed={'pending':('started',),'started':('interrupted','delivered','failed'),
             'interrupted':('resumed','failed','delivered'),
             'resumed':('interrupted','delivered','failed')}
    need(kind in allowed.get(before,()), 'invalid child transition')
    need(current.get('agent',agent)==agent, 'resume original child only')
    if role=='builder':
        need(agent==state.setdefault('builder_id',agent), 'different builder without escalation')
        need(role_key(agent) not in map(role_key,state.get('reviewers',[])),'reviewer cannot implement')
    else:
        if 'review_ticket' in state and before=='pending':
            need(role_key(agent) not in map(role_key,state['reviewers']),'replacement needs a new reviewer')
        need(role_key(agent) not in map(role_key,state['builders']),'builder cannot review')
        if agent not in state.setdefault('reviewers',[]):
            state['reviewers'].append(agent)
    if role=='builder' and agent not in state.setdefault('builders',[]):
        state['builders'].append(agent)
    fields={'pin','round','ticket','parent','agent','role','status','evidence'}
    need(text(doc['evidence']),'supply native event reference')
    if kind=='delivered':
        fields.update(('sha256','echo'))
        need(doc['echo']==doc['ticket'] and re.fullmatch('[0-9a-f]{64}',doc['sha256']),
             'need echoed ticket and handoff digest')
    need(set(doc)==fields,'unexpected native event fields')
    workers[role]=doc.copy()


def delivered(state,role,digest):
    record=state.get('children',{}).get(role,{})
    need(record.get('status')=='delivered' and record['sha256']==digest,
         'missing completed '+role+' handoff for this exact file')
    return record['agent']


def ready_for_retry(state):
    for info in state.get('children',{}).values():
        need(info['status'] in ('delivered','failed'),'child still active or interrupted')


def recovery(state):
    if state['phase'] in ('PASS','FAIL','BLOCKED','STOPPED'):
        return 'closed'
    if state['phase']=='PAUSED':
        return 'check native status before resuming the gate'
    for info in state.get('children',{}).values():
        if info['status']=='interrupted':
            return 'reconcile native status; resume same parent then same child, never redispatch'
        if info['status'] in ('started','resumed'):
            return 'wait for the same child'
        if info['status']=='failed':
            return 'record cause before authorized retry'
    return {'A':'submit' if 'builder' in state.get('children',{}) else 'bind builder',
            'B':'verify' if state.get('runner')!='host' or state.get('host_result',{}).get('ok')
            else ('retry or stop' if state.get('host_result') else 'review snapshot before host-run'),
            'C':'review' if 'reviewer' in state.get('children',{}) else 'bind reviewer',
            'READY':'finish'}.get(state['phase'],'inspect')


def salvage(plan,state,root,reviewed,*,begin=None):
    """One diagnostic snapshot. Never issue a delivery or verification receipt."""
    builder = state['children'].get('builder', {})
    need(state['phase']=='A' and builder.get('status')=='failed'
         and state['runner']=='host', 'require failed builder and approved host')
    names = plan['execution']['host'].get('salvage')
    need(names and not state.get('salvage_used') and not state.get('salvage'), 'salvage not authorized or already assessed')
    base = workspace(plan)
    files = {}
    for name in names:
        path = (base/name).resolve(strict=True)
        need(path == base/name and path.is_file(), 'unsafe salvage path')
        files[name] = path.read_text(encoding='utf-8-sig')
    raw = json.dumps(files, sort_keys=True).encode()
    version = sha(raw)
    if not reviewed:
        return dict(sha256=version, files={name:sha(body.encode()) for name,body in files.items()})
    need(reviewed==version, 'review exact salvage snapshot')
    snapshot = root/('salvage-'+uuid4().hex+'.json')
    with snapshot.open('xb') as out:
        out.write(raw)
    state['execution_files'].append(dict(file=str(snapshot.resolve()),sha256=version))
    result = host_run(plan,state,root,version,diagnostic=snapshot,begin=begin)
    state['salvage'] = dict(result,sha256=version,agent=builder['agent'],
                            round=builder['round'],delivery=False)
    return state['salvage']


def named_counts(value):
    if isinstance(value,list) and len(value)==3 and all(type(n) is int and n>=0 for n in value):
        return dict(zip(('passed','skipped','failed'),value))
    return value


def host_summary(result):
    # Old pinned records store lists. Never rewrite the original evidence.
    if result and 'counts' in result:
        return dict(result,counts=named_counts(result['counts']))
    return result


def run_driver(command,cwd,env,timeout,artifact=b''):
    # File handles avoid waiting for inherited output pipes on Windows timeout.
    with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        src.write(artifact)
        src.seek(0)
        result=subprocess.run(command,cwd=cwd,env=env,timeout=timeout,stdin=src,stdout=out,stderr=err)
        out.seek(0)
        err.seek(0)
        result.stdout,result.stderr=out.read(),err.read()
        return result


def driver_result(raw):
    rows=json.loads(raw.decode('utf8'),object_pairs_hook=unique)
    # Reject non-finite values and unpaired surrogates before saving any receipt.
    json.dumps(rows,ensure_ascii=False,allow_nan=False).encode('utf8')
    return rows


def store_receipt(state,path,data):
    raw=json.dumps(data,sort_keys=True,allow_nan=False).encode()
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    need(path.read_bytes()==raw,'receipt changed')
    item=dict(file=str(path.resolve()),sha256=sha(raw))
    state.setdefault('execution_files',[]).append(item)
    return item


def assess(state,reviewed,begin,spec,program,collect,*,bundle=None,artifact=b''):
    # Only immutable inputs and output bytes cross this workspace boundary.
    work=tempfile.TemporaryDirectory(prefix='mission-assess-')
    tmp=work.name
    try:
        entry='_mission_driver.py'
        files={k:v.encode('utf8') for k,v in (bundle or {}).items()}
        files[entry]=program
        for name,raw in files.items():
            (Path(tmp)/name).write_bytes(raw)
        env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','COMSPEC')}
        env.update(TMP=tmp,TEMP=tmp,HOME=tmp,USERPROFILE=tmp)
        for name,raw in files.items():
            need(sha((Path(tmp)/name).read_bytes())==sha(raw),'staged source changed')
        checkpoint=begin(reviewed) if begin else None
        proc=rows=error=None
        try:
            proc=run_driver([sys.executable,'-X','utf8','-I','-B',entry],tmp,env,spec['timeout'],artifact)
            need(len(proc.stdout)<=65536,'oversized output')
            rows=driver_result(proc.stdout)
        except subprocess.TimeoutExpired:
            error='timeout'
        except (ValueError,TypeError,OverflowError,RecursionError,OSError):
            error='invalid driver output' if proc else 'failed execution'
        result=collect(proc,rows,error)
        if checkpoint:
            checkpoint(result)
        return result
    finally:
        try:
            work.cleanup()
        except (OSError,RecursionError) as exc:
            state.setdefault('cleanup_warnings',[]).append(dict(directory=Path(tmp).name,errno=getattr(exc,"errno",None)))
            print('Temporary directory cleanup pending:',Path(tmp).name,file=sys.stderr)


def validate_checkpoint(plan,state,result):
    """Bind recovered summaries to the original immutable on-disk receipts."""
    attempt=state['attempt']
    proof=state['proof']
    files=state['execution_files']
    def saved(item):
        raw=Path(item['file']).read_bytes()
        need(sha(raw)==item['sha256'],'changed execution receipt')
        return json.loads(raw,object_pairs_hook=unique)
    if attempt['action']=='challenge':
        receipt=saved(files[-1])
        need(state['phase']=='CHALLENGE' and receipt['driver']==plan['challenge']['sha256']
             and receipt['review']==proof['review']['sha256'] and result==dict(receipt,receipt=files[-1]),
             'challenge checkpoint mismatch')
    else:
        receipt,full=map(saved,files[-2:])
        name=Path(files[-2]['file'])
        need(state['phase']=='B' and state['runner']=='host' and receipt['source']=='runner'
             and receipt['case']==plan['execution']['host']['case'] and full['receipt']==receipt
             and Path(files[-1]['file'])==name.with_name(name.stem+'-results.json')
             and result==dict(ok=full['ok'],observed=name.name,case=receipt['case'],
                              counts=named_counts(receipt['value']),exit_code=receipt['exit_code']),
             'host checkpoint mismatch')
    need(receipt['pin']==state['pin'] and receipt['round']==attempt['round']
         and receipt['version']==attempt['version']==proof['submit']['sha256'],'stale checkpoint')


def host_run(plan,state,root,reviewed,diagnostic=None,*,begin=None):
    """Trusted Python source bundles only. Temporary cwd is NOT an OS sandbox."""
    spec=plan['execution']['host']
    base=require_project(plan)
    submitted=state['proof']['submit'] if diagnostic is None else dict(file=diagnostic,sha256=reviewed)
    raw=Path(submitted['file']).read_bytes()
    need(reviewed==sha(raw)==submitted['sha256'],'review the exact submitted snapshot first')
    bundle=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
    need(isinstance(bundle,dict) and bundle,'expected a JSON filename to Python source map')
    names=set()
    for name,body in bundle.items():
        need(re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]*[.]py',name) and text(body)
             and name.lower() not in names and name.lower()!='_mission_driver.py'
             and not re.fullmatch(r'(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])[.]py',name),
             'unsafe or duplicate snapshot filename')
        names.add(name.lower())
    driver=source(base,spec['entry'],plan['execution']['inputs'][spec['entry']])
    def collect(proc,rows,error):
        code=proc.returncode if proc else None
        stderr_hash=sha(proc.stderr) if proc else None
        valid=isinstance(rows,dict) and set(rows)==set(spec['tests'])
        passed=sum(isinstance(r,dict) and r.get('ok') is True and not r.get('skipped')
                   for r in rows.values()) if valid else 0
        skipped=sum(isinstance(r,dict) and r.get('skipped') is True
                    for r in rows.values()) if valid else 0
        counts=[passed,skipped,len(spec['tests'])-passed-skipped]
        ok=code==0 and valid and counts[1:]==[0,0]
        receipt=dict(pin=state['pin'],version=reviewed,round=state['retries']+1,case=spec['case'],
                     env='local',source='runner',value=counts,exit_code=code)
        if diagnostic is not None:
            receipt.update(source='diagnostic', delivery=False)
        result=dict(ok=ok,receipt=receipt,tests=rows,stderr_sha256=stderr_hash)
        if error:
            result['error']=error
        name=('host-' if diagnostic is None else 'diagnostic-')+uuid4().hex
        for suffix,data in (('.json',receipt),('-results.json',result)):
            store_receipt(state,root/(name+suffix),data)
        return dict(ok=ok,observed=name+'.json',case=spec['case'],counts=named_counts(counts),exit_code=code)
    return assess(state,reviewed,begin,spec,driver,collect,bundle=bundle)

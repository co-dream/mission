"""Independent post-review check. Execute only a separately approved, pinned local driver."""
import json,re
from pathlib import Path
from uuid import uuid4
from execution import assess,need,sha,text,store_receipt,unique
from evidence import check_rule,compare


def prepare(plan):
    if 'blind' not in plan and plan['risk']!='R3' and 'challenge' not in plan:
        return
    spec=plan.get('challenge')
    need(isinstance(spec,dict) and set(spec)=={'approved','authorization','sha256','timeout','checks'}
         and spec['approved'] is True and text(spec['authorization']),'approved independent challenge required')
    need(re.fullmatch('[0-9a-f]{64}',spec['sha256']) and type(spec['timeout']) is int
         and 1<=spec['timeout']<=300,'pin challenge driver and timeout')
    cfg=plan.get('execution',{})
    inputs=cfg.get('inputs',{})
    need(isinstance(inputs,dict) and spec['sha256'] not in inputs.values(),'challenge must differ from baseline driver and locked inputs')
    checks=spec['checks']
    need(isinstance(checks,dict) and checks and not checks.keys() & plan['cases'].keys(),
         'lock distinct counterexamples')
    for key,rule in checks.items():
        need(text(key) and set(rule)=={'kind','target'} and rule['kind'] in
             ('random','mutation','tests','range','performance'),'independent numeric or test evidence required')
        check_rule(dict(rule,env='local'))
    plan['challenge_protocol']=1


def run(plan,state,root,driver,reviewed,*,begin=None):
    spec=plan['challenge']
    proof=state['proof']
    need(driver and driver.is_file() and driver.resolve()==driver.absolute(),'explicit local driver required')
    program=driver.read_bytes()
    need(sha(program)==spec['sha256'] and program.strip(),'unapproved challenge driver')
    artifact=Path(proof['submit']['file']).read_bytes()
    need(sha(artifact)==reviewed==proof['submit']['sha256'],'review this exact artifact first')
    record=dict(pin=state['pin'],round=state['retries']+1,version=reviewed,driver=spec['sha256'],
                review=proof['review']['sha256'],env='local',ok=False,exit_code=None)
    def collect(proc,values,error):
        if proc:
            record.update(exit_code=proc.returncode,stdout_sha256=sha(proc.stdout),stderr_sha256=sha(proc.stderr))
        try:
            need(not error and record['exit_code']==0,'driver failed')
            rules=spec['checks']
            need(isinstance(values,dict) and values.keys()==rules.keys(),'counterexample set mismatch')
            failed=[key for key,rule in rules.items() if not compare(rule,values[key])]
            record.update(values=values,failed=failed,ok=not failed)
        except (ValueError,TypeError,OverflowError,RecursionError):
            record['error']=error or 'invalid output or failed execution'
        item=store_receipt(state,root/('challenge-'+uuid4().hex+'.json'),record)
        return dict(record,receipt=item)
    return assess(state,reviewed,begin,spec,program,collect,artifact=artifact)


def summary(plan,record):
    if not record or 'values' not in record:
        return record
    from execution import named_counts
    rules=plan['challenge']['checks']
    return dict(record,values={
        k:named_counts(v) if rules[k]['kind'] in ('tests','random','mutation') else v
        for k,v in record['values'].items()})


def require_pass(plan,state):
    if plan.get('challenge_protocol')!=1:
        return
    record=state.get('challenge',{})
    proof=state['proof']
    need(record.get('ok') is True and record['version']==proof['submit']['sha256']
         and record['pin']==state['pin'] and record['round']==state['retries']+1
         and record['review']==proof['review']['sha256'] and record['driver']==plan['challenge']['sha256']
         and record['receipt'] in state['execution_files'],'missing current challenge proof')
    saved=json.loads(Path(record['receipt']['file']).read_bytes(),object_pairs_hook=unique)
    rules=plan['challenge']['checks']
    need(saved=={k:v for k,v in record.items() if k!='receipt'} and saved['exit_code']==0
         and saved['values'].keys()==rules.keys() and all(compare(rule,saved['values'][k])
         for k,rule in rules.items()),'invalid challenge proof')

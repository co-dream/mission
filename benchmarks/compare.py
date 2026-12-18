"""Paired offline B-gate experiment using two real CLI modules in disposable tasks."""
import argparse, contextlib, importlib.util, io, json, statistics, subprocess, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'core/scripts'))
import evidence


def load(path):
    spec=importlib.util.spec_from_file_location('gate',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def trial(mod, base, row, modern):
    split,mode,key,kind,target,value,good=row.split()
    target,value=json.loads(target),json.loads(value)
    task=base/'run'
    pin=[]
    def call(action,*args):
        out=io.StringIO()
        with patch.object(sys,'argv',['mission',action,str(task),*pin,*map(str,args)]),contextlib.redirect_stdout(out):
            mod.main()
        return out.getvalue().strip()
    def put(path,data):
        path.write_text(json.dumps(data),encoding='utf8')
        return path
    rules={key:dict(kind=kind,target=target,env='local')}
    values={key:value}
    if mode=='full' and kind!='tests':
        rules['suite']=dict(kind='tests',target=1,env='local')
        values['suite']=[1,0,0]
    cases={k:json.dumps(r['target']) for k,r in rules.items()}
    plan=dict(mode='investigation' if mode in ('bug','trap') else mode,approved=True,agreement=key,
              owner='fixture',reply='yes',scope='offline',independent=True,cases=cases)
    if modern:
        plan['contracts']=rules
    pin.extend(['--pin',call('init','--plan',put(base/'plan',plan)).split()[1]])
    call('lock')
    version=call('submit','--method','fixture','--file',put(base/'out',value)).split()[1]
    ref=dict(pin=pin[1],round=1,version=version)
    actual={}
    for k,r in rules.items():
        observed=json.dumps(values[k])
        if modern:
            observed=k+'.json'
            if key!='missing':
                put(task/observed,dict(**ref,case=k,env='mock' if key=='mock' else 'local',
                    source=evidence.SOURCES[r['kind']],value=values[k],
                    **({'exit_code':0} if r['kind']=='tests' else {})))
        actual[k]=dict(observed=observed,expected=cases[k],ok=True)
    if key=='stale':
        ref['version']='old'
    if key=='wronground':
        ref['round']=2
    checks=put(base/'checks',dict(**ref,actual=actual))
    try:
        call('verify','--file',checks)
    except (OSError,ValueError):
        return False
    return json.loads((task/'state.json').read_text(encoding='utf8'))['phase']=='C'


def run(split):
    rows=[r for r in (ROOT/'benchmarks/acceptance.tsv').read_text(encoding='utf8').splitlines()[1:]
          if r.startswith(split+' ')]
    assert len(rows)=={'dev':40,'hold':20}[split]
    with tempfile.TemporaryDirectory() as tmp:
        old=Path(tmp)/'old.py'
        old.write_bytes(subprocess.check_output(['git','show','620c1ed:core/scripts/mission.py'],cwd=ROOT))
        mods=[load(old),load(ROOT/'core/scripts/mission.py')]
        times=[[],[]]
        errors=[[],[]]
        for i,row in enumerate([rows[0]]+rows):
            for j in (i%2,1-i%2):
                with tempfile.TemporaryDirectory(dir=tmp) as base:
                    start=time.perf_counter()
                    ok=trial(mods[j],Path(base),row,bool(j))
                    ms=(time.perf_counter()-start)*1000
                    if i and row.split()[1]=='lite':
                        times[j].append(ms)
                    if i and ok!=bool(int(row.split()[-1])):
                        errors[j].append([row.split()[2],'false_accept' if ok else 'false_reject'])
        print(json.dumps(dict(split=split,n=len(rows),baseline_errors=errors[0],candidate_errors=errors[1],
                              lite_ms=[round(statistics.median(t),3) for t in times])))
        return bool(errors[1])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('split',choices=['dev','hold'])
    sys.exit(run(parser.parse_args().split))

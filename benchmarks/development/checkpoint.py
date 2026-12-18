"""Run from a disposable DEV01 trial only. Never call a model here."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path.cwd()
G=ROOT/'gate'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def put(path,data):
    with path.open('x',encoding='utf8') as f:
        json.dump(data,f,indent=2,ensure_ascii=False)
    return path


def gate(action,*args,expect=0):
    info=read(ROOT/'trial.json')
    cli=ROOT/info['cli']
    p=subprocess.run([sys.executable,'-X','utf8','-B',cli,action,G,'--pin',info['pin'],*args],
                     capture_output=True,encoding='utf8',timeout=25)
    if p.returncode!=expect:
        raise RuntimeError(p.stderr+p.stdout)
    return (p.stderr+p.stdout).strip()


def checkpoint(ticket):
    info=read(ROOT/'trial.json')
    s=read(G/'state.json')
    r=s['retries']+1
    if s['phase']!='A' or r not in (1,2) or ticket!=s['ticket']:
        raise ValueError('invalid phase, round or ticket')
    for name,h in info['frozen'].items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=h:
            raise ValueError('fixture drift: '+name)
    if r==1 and hashlib.sha256(Path('legacy.py').read_bytes()).hexdigest()!=info['legacy']:
        raise ValueError('first round must use the unchanged legacy key')
    files=['legacy.py','roster.py']+(['test_regression.py'] if r==2 else [])
    artifact={f:Path(f).read_text(encoding='utf-8-sig') for f in files}
    folder=G/str(r)
    folder.mkdir()
    version=gate('submit','--method','legacy' if r==1 else 'identity-fix',
                 '--ticket',ticket,'--file',put(folder/'artifact.json',artifact)).split()[1]
    ref=dict(pin=info['pin'],version=version,round=r)
    p=subprocess.run([sys.executable,'-I','-B','acceptance.py'],capture_output=True,encoding='utf8',timeout=15)
    if p.returncode not in (0,1) or not p.stdout:
        raise ValueError(p.stderr)
    rows=json.loads(p.stdout)
    put(folder/'results.json',rows)
    failed=[k for k,v in rows.items() if not v['ok']]
    print('Round',r,'failed',failed,'case:',rows['case'])
    if r==2:
        u=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_regression'],capture_output=True,timeout=15)
        log=(u.stdout+u.stderr).decode('utf8','replace')
        (folder/'regression.txt').write_text(log,encoding='utf8')
        if u.returncode or 'Ran 0 tests' in log or 'skipped=' in log or 'OK' not in log:
            raise ValueError(log)
        print(log[-350:])
    expected=read(G/'plan.json')['cases']['suite']
    put(folder/'runner.json',dict(**ref,case='suite',source='runner',env='local',exit_code=p.returncode,
                                 value=[len(rows)-len(failed),0,len(failed)]))
    checks=put(folder/'checks.json',dict(**ref,actual={'suite':dict(expected=expected,observed=f'{r}/runner.json',ok=True)}))
    if r==1:
        if not {'case','unicode'}<=set(failed):
            raise ValueError('required initial defect was not reproduced')
        result=gate('verify','--file',checks,expect=1)
        if 'runner did not exit cleanly' not in result or read(G/'state.json')['phase']!='B':
            raise ValueError(result)
        print(result)
        print(gate('retry','--reason','identity: case and Unicode replay','--method','identity-fix'))
        print('RETRY authorized: fix legacy.key and add test_regression.py now.')
    else:
        print(gate('verify','--file',checks))
        print('C: independent review required.')


if __name__=='__main__':
    checkpoint(sys.argv[1])

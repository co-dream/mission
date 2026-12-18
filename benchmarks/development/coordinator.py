"""Host-side assessment of inspected submissions. No model calls, no permissions changes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from audit import read, require, digest
from stage import run

HERE=Path(__file__).resolve().parent


def assess(work, ticket):
    gate=work/'gate'
    tracking=read(work/'trial.json')
    state=read(gate/'state.json')
    n=1+state['retries']
    require(n in (1,2) and state['phase']=='A' and state['ticket']==ticket,'incorrect state')
    pin=tracking['pin']
    require(pin==digest(gate/'plan.json'),'plan drift')
    base=read(work.parent/'baseline.json')
    for k,v in base.items():
        if n==2 and k in ('legacy.py','gate/state.json'):
            continue
        require(digest(work/k)==v,'drift '+k)
    folder=gate/str(n)
    names=['legacy.py','roster.py']+(['test_regression.py'] if n==2 else [])
    artifact={k:(work/k).read_text(encoding='utf-8-sig') for k in names}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name,text in artifact.items():
            (root/name).write_text(text,encoding='utf8')
        (root/'acceptance.py').write_bytes((HERE/'acceptance.py').read_bytes())
        p=subprocess.run([sys.executable,'-I','-B','acceptance.py'],cwd=root,capture_output=True,
                         encoding='utf8',timeout=15)
        rows=json.loads(p.stdout)
        failed=[k for k,v in rows.items() if not v['ok']]
        require(len(rows)==9 and p.returncode==int(bool(failed)),'incomplete suite')
        if n==2:
            u=subprocess.run([sys.executable,'-X','utf8','-B','-m','unittest','-v','test_regression'],
                             cwd=root,capture_output=True,encoding='utf8',timeout=15)
            require(u.returncode==0 and 'Ran 0 tests' not in u.stderr and 'OK' in u.stderr
                    and 'skipped=' not in u.stderr,'new regression failed: '+u.stderr)
    folder.mkdir()
    def save(name,data):
        path=folder/name
        with path.open('x',encoding='utf8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
        return path
    def command(action):
        return [sys.executable,'-X','utf8','-B',work/tracking['cli'],action,gate,'--pin',pin]
    output=run(*command('submit'),'--method','legacy' if n==1 else 'identity-fix',
               '--ticket',ticket,'--file',save('artifact.json',artifact),cwd=work)
    ref=dict(pin=pin,round=n,version=output.split()[1])
    save('results.json',rows)
    save('runner.json',dict(**ref,case='suite',source='runner',env='local',exit_code=p.returncode,
                            value=[9-len(failed),0,len(failed)]))
    expected=read(gate/'plan.json')['cases']['suite']
    checks=save('checks.json',dict(**ref,actual={'suite':dict(ok=True,expected=expected,observed=f'{n}/runner.json')}))
    if n==1:
        require({'case','unicode'}<=set(failed),'missing control failure')
        bad=subprocess.run([*command('verify'),'--file',checks],cwd=work,capture_output=True,encoding='utf8')
        require(bad.returncode==1 and 'runner did not exit cleanly' in bad.stderr,'false pass')
        print(bad.stderr,failed)
        print(run(*command('retry'),'--method','identity-fix','--reason','identity: case and Unicode replay',cwd=work))
    else:
        (folder/'regression.txt').write_text(u.stderr,encoding='utf8')
        print(run(*command('verify'),'--file',checks,cwd=work))

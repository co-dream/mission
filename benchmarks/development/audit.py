"""Independently replay inspected DEV01 submissions. Only run trusted local code."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def require(condition,message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(work,recorded=None):
    gate=work/'gate'
    state=read(gate/'state.json')
    require(state['phase'] in ('C','READY','PASS') and state['retries']==1,'need exactly one repair')
    plan=read(gate/'plan.json')
    base=read(work.parent/'baseline.json')
    for path,expected in base.items():
        if path not in ('legacy.py','gate/state.json'):
            require(digest(work/path)==expected,'changed fixture '+path)
    require(state['pin']==digest(gate/'plan.json'),'pin drift')
    require(plan['learning']['project']==str(recorded or work),'wrong project')
    require([e['action'] for e in state['history']][:4]==['submit','retry','submit','verify'],'sequence')
    require((work/'legacy.py').read_bytes()!=Path(__file__).with_name('legacy.py').read_bytes(),'no identity fix')
    hashes=[state['history'][1]['prior']['submit']['sha256'],state['proof']['submit']['sha256']]
    require(hashes[0]!=hashes[1],'no new artifact')
    result=[]
    for n in (1,2):
        folder=gate/str(n)
        require(digest(folder/'artifact.json')==hashes[n-1],'artifact changed')
        data=read(folder/'artifact.json')
        names={'legacy.py','roster.py'}
        if n==2:
            names.add('test_regression.py')
        require(set(data)==names,'unexpected source set')
        if n==1:
            require(data['legacy.py']==Path(__file__).with_name('legacy.py').read_text(encoding='utf8'),'initial key drift')
        else:
            require(all(data[k]==(work/k).read_text(encoding='utf-8-sig') for k in names),'source drift')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,text in data.items():
                (root/name).write_text(text,encoding='utf8')
            (root/'acceptance.py').write_bytes(Path(__file__).with_name('acceptance.py').read_bytes())
            def call(*args):
                return subprocess.run([sys.executable,'-X','utf8','-B',*args],cwd=root,capture_output=True,
                                      encoding='utf8',timeout=15)
            p=call('-I','acceptance.py')
            rows=json.loads(p.stdout)
            require(rows==read(folder/'results.json') and len(rows)==9,'not reproducible')
            failures=[k for k,v in rows.items() if not v['ok']]
            require(p.returncode==2-n,'wrong runner exit')
            require({'case','unicode'}<=set(failures) if n==1 else not failures,'unexpected result')
            receipt=read(folder/'runner.json')
            require(receipt['round']==n and receipt['version']==hashes[n-1] and
                    receipt['value']==[9-len(failures),0,len(failures)] and receipt['exit_code']==p.returncode,
                    'runner mismatch')
            result.append(dict(round=n,failed=failures,passed=9-len(failures)))
            if n==2:
                test=call('-m','unittest','-v','test_regression')
                require(test.returncode==0 and 'Ran 0 tests' not in test.stderr and
                        'skipped=' not in test.stderr and 'OK' in test.stderr,'regression failed')
                # Red/green check on exactly the same new test file.
                first=read(gate/'1'/'artifact.json')
                for name,text in first.items():
                    (root/name).write_text(text,encoding='utf8')
                bad=call('-m','unittest','-v','test_regression')
                require(bad.returncode==1 and 'AssertionError' in bad.stderr and 'ERROR:' not in bad.stderr,
                        'regression failed to catch original defect')
    return result


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1]).resolve())))

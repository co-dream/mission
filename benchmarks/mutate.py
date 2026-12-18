"""Run known faults on temporary copies only. Unexpected errors do not count."""
import shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CHANGES=[
    ('evidence.py',"row['observed']==plan['cases'][key]",'True'),
    ('evidence.py','value[0]>=target','value[0]>=0'),
    ('evidence.py','b-a==target','b-a>=target'),
    ('evidence.py',"rec['exit_code']==0","rec['exit_code']>=0"),
    ('evidence.py',"rec['env']==rule['env']","True"),
    ('execution.py',"spec['approved'] is True","True"),
    ('execution.py',"current.get('agent',agent)==agent","True"),
    ('execution.py',"ok=code==0 and valid","ok=valid"),
    ('context_guard.py','peak >= 500000','False'),
    ('identity.py','parent!=ancestor','False'),
    ('execution.py','reviewed==version','True'),
    ('mission.py','if actual!=expected:',"if actual!=expected and message!='attachment changed':"),
    ('mission.py','"features" in plan and action in ("verify","review","finish")','"features" in plan and action in ("verify","review")')
]


EXTRA=[
    ('native_events.py',"and state=='waiting' and relay:", "and state=='waiting':"),
    ('native_events.py',"tool_id==row.get('tool_use_id')", "True"),
    ('identity.py','result.get("is_error",False) is False', "True"),
    ('challenge.py',"if not compare(rule,values[key])", "if False"),
    ('challenge.py',"sha(program)==spec['sha256']", "True")
]


def run(change,extra=False):
    with tempfile.TemporaryDirectory() as d:
        dst=Path(d)
        shutil.copytree(ROOT/'core/scripts',dst/'core/scripts',ignore=shutil.ignore_patterns('__pycache__'))
        (dst/'tests').mkdir()
        suites=('test_handoffs.py','test_challenge.py') if extra else (
            'test_evidence.py','test_reliability.py','test_execution.py','test_rc3.py')
        for name in suites:
            shutil.copy(ROOT/'tests'/name,dst/'tests')
        if change:
            name,a,b=change
            p=dst/'core/scripts'/name
            s=p.read_text(encoding='utf8')
            if s.count(a)!=1:
                raise RuntimeError('mutation target missing or ambiguous '+a)
            p.write_text(s.replace(a,b),encoding='utf8')
        r=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','tests'],
                         cwd=dst,capture_output=True,text=True,timeout=30)
        if change:
            if r.returncode!=1 or 'AssertionError' not in r.stderr or 'ERROR:' in r.stderr:
                raise RuntimeError(str(change)+r.stderr)
            print('caught',change[1])
        elif r.returncode or ('Ran 6 tests' if extra else 'Ran 23 tests') not in r.stderr:
            raise RuntimeError(r.stderr)


if __name__=='__main__':
    run(None)
    run(None,True)
    errors=[]
    for change in CHANGES+EXTRA:
        try:
            run(change,change in EXTRA)
        except (AssertionError,RuntimeError) as exc:
            errors.append(str((change,exc)))
    if errors:
        raise SystemExit('\n'.join(errors))

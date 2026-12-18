"""Two fresh offline gate exercises, never reopen the historical task or start agents."""
import json,sys,tempfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'core/scripts'))
import mission


def probe(raw,expect_pass):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        task=base/'gate'
        auth=[]
        def call(action,*args):
            out=StringIO()
            with patch.object(sys,'argv',['mission',action,str(task),*auth,*map(str,args)]),redirect_stdout(out):
                mission.main()
            return out.getvalue().strip()
        def put(name,x):
            p=base/name
            p.write_bytes(mission.encode(x))
            return p
        driver=HERE/'dual01_counterexample.py'
        checks={'comparisons_'+str(n):dict(kind='range',target=[0,4*n*n.bit_length()]) for n in (256,512,1024)}
        spec=dict(approved=True,authorization='offline DUAL01 control only',sha256=mission.digest(driver.read_bytes()),
                  timeout=10,checks=checks)
        plan=dict(approved=True,reply='yes',agreement='offline gate fixture',scope='temp only',mode='lite',
                  owner='fixture',independent=False,challenge=spec,cases={'fixture':'ready'})
        pin=call('init','--plan',put('plan',plan)).split()[1]
        auth.extend(['--pin',pin])
        call('lock')
        artifact=base/'artifact'
        artifact.write_bytes(raw)
        version=call('submit','--method','offline','--file',artifact).split()[1]
        ref=dict(pin=pin,version=version,round=1)
        v=call('verify','--file',put('verify',dict(ref,actual=dict(fixture=dict(expected='ready',observed='ready',ok=True))))).split()[1]
        review=dict(ref,verification=v,reviewer='fixture',independent=False,verdict='PASS',reproduction='offline test only',
                    unresolved=[],rechecked=dict(fixture='fixture'))
        assert call('review','--file',put('review',review)).startswith('CHALLENGE')
        try:
            call('challenge','--driver',driver,'--reviewed',version)
        except ValueError as err:
            assert not expect_pass and 'counterexample' in str(err)
        receipt=json.loads(call('check'))['challenge']
        assert receipt['ok']==expect_pass and receipt['exit_code']==0 and set(receipt['values'])==set(checks)
        if expect_pass:
            assert call('finish')=='PASS'
        else:
            assert set(receipt['failed'])==set(checks)
            try:
                call('finish')
            except ValueError as err:
                assert 'retry or stop' in str(err)
                assert json.loads(call('status'))['phase']=='CHALLENGE'
            else:
                raise AssertionError('failure bypassed')
        print('control' if expect_pass else 'original',receipt['values'], 'PASS' if expect_pass else 'BLOCKED')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    raw=Path(sys.argv[1]).read_bytes()
    probe(raw,False)
    probe(raw.replace(b'sorted({(start, end) for start, end in blocks if start < end})',
                      b'sorted((start, end) for start, end in blocks if start < end)'),True)

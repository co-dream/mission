"""Nine fresh interpreters per version, no installed profile or provider."""
import hashlib,json,os,statistics,subprocess,sys,tempfile,time,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def probe(scripts,work):
    from contextlib import redirect_stdout
    from io import StringIO
    sys.path.insert(0,str(scripts))
    opens=[]
    sys.addaudithook(lambda event,args:opens.append(str(args[0])) if event=='open' else None)
    start=time.perf_counter()
    import mission
    def put(name,value):
        file=work/name
        file.write_text(json.dumps(value))
        return str(file)
    pin=None
    def call(action,*args):
        out=StringIO()
        sys.argv=['mission',action,str(work/'gate'),*args,*(['--pin',pin] if pin else [])]
        with redirect_stdout(out):
            mission.main()
        return out.getvalue().strip()
    ctx=dict(host='codex',project=str(work),model='gpt-test',runtime='fixture',effort='default',
             category='code',topics=[],public_data=False)
    plan=dict(mode='lite',owner='owner',scope='fixture',cases=dict(x='ok'),learning=ctx,
              approved=True,reply='yes',independent=False,agreement='fixture')
    pin=call('init','--plan',put('plan',plan)).split()[1]
    call('lock')
    version=call('submit','--method','test','--file',put('artifact',42)).split()[1]
    ref=dict(pin=pin,version=version,round=1)
    checks=dict(ref,actual=dict(x=dict(expected='ok',observed='ok',ok=True)))
    verified=call('verify','--file',put('checks',checks)).split()[1]
    review=dict(ref,verification=verified,reviewer='owner',independent=False,verdict='PASS',
                unresolved=[],reproduction='42',rechecked=dict(x='ok'))
    call('review','--file',put('review',review))
    if call('finish')!='PASS':
        raise ValueError('unexpected outcome')
    elapsed=1000*(time.perf_counter()-start)
    count=len(opens)
    files=[p for p in scripts.glob('*.py') if p.stem in sys.modules]
    print(json.dumps(dict(ms=round(elapsed,3),opens=count,modules=sorted(p.stem for p in files),
                          lines=sum(len(p.read_bytes().splitlines()) for p in files),
                          files=sum(p.is_file() for p in work.rglob('*')))))


def measure(root,tmp):
    from rc3_metrics import measure as static
    result=static(root)
    py=list((root/'core/scripts').glob('*.py'))
    result.update(py_chars=sum(len(p.read_text(encoding='utf8')) for p in py),
                  main_lines=len((root/'core/scripts/mission.py').read_bytes().splitlines()))
    samples=[]
    for i in range(9):
        work=tmp/str(i)
        work.mkdir(parents=True)
        samples.append(json.loads(subprocess.check_output([sys.executable,'-I','-B','-X','utf8',
            Path(__file__).resolve(),root/'core/scripts',work],cwd=work,
            env=dict(os.environ,MISSION_HOME=str(work/'profile'),PYTHONUTF8='1'))))
    result['lite_run']={k:statistics.median(s[k] for s in samples) for k in ('ms','opens','lines','files')}
    result['lite_run']['modules']=samples[0]['modules']
    result['lite_run']['timings']=[s['ms'] for s in samples]
    def size(n):
        return len((root/'core'/(n+'.md')).read_text(encoding='utf8'))
    common=['core','risk','routing','modes/lite','learning','verification','feature-map','contracts','learning-fields']
    split=['learning-fields','segments','claude-recovery']
    result['real_docs']=dict(common_lite=size('SKILL')+sum(size('references/'+n) for n in common),
        full_expanded_plus_all_split=result['full_expanded']+sum(size('references/'+n) for n in split))
    return result


if __name__=='__main__':
    if len(sys.argv)==3:
        probe(*map(Path,sys.argv[1:]))
    else:
        package=ROOT/'dist/Mission-2.4.0-rc.3.zip'
        if hashlib.sha256(package.read_bytes()).hexdigest()!='3a0e19b25c3bffaa7b6c9198e5a236de87b24f13a0038a73ff4e02c456d92dc7':
            raise ValueError('RC3 hash')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with zipfile.ZipFile(package) as z:
                z.extractall(root/'old')
            print(json.dumps(dict(rc3=measure(root/'old',root/'a'),rc4=measure(ROOT,root/'b')),indent=2))

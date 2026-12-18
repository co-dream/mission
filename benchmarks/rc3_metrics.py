"""Local before/after measurements. Never import installed skills."""
import ast, collections, hashlib, json, statistics, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PROBE="""
import sys,time,json
sys.path.insert(0,sys.argv[1])
opens=[]
sys.addaudithook(lambda name,args:opens.append(str(args[0])) if name=='open' else None)
before=set(sys.modules)
start=time.perf_counter()
import help
help.render('codex','home')
print(json.dumps([round(1000*(time.perf_counter()-start),3),len(opens),len(set(sys.modules)-before)]))
"""


def measure(root):
    scripts=root/'core/scripts'
    docs=list((root/'core').rglob('*.md'))
    texts=[f.read_text(encoding='utf8') for f in docs]
    counts=collections.Counter(line.strip() for s in texts for line in s.splitlines() if len(line.strip())>=30)
    files=list(scripts.glob('*.py'))
    sources=[p.read_text(encoding='utf8') for p in files]
    paths=json.loads((root/'audit/phase1/BASELINE.json').read_bytes())['prompt_scenarios']
    def chars(mode,extra=()):
        return sum(len((root/n).read_text(encoding='utf8')) for n in paths[mode]['files']+
                   ['core/references/'+x+'.md' for x in extra])
    samples=[json.loads(subprocess.check_output([sys.executable,'-I','-B','-X','utf8','-c',PROBE,scripts]))
             for _ in range(9)]
    return dict(lite=chars('lite'),full=chars('full'),all_docs=sum(map(len,texts)),
                lite_expanded=chars('lite',['feature-map','contracts','receipts']),
                full_expanded=chars('full',['ranking','receipts']),
                repeated_lines=sum(v-1 for v in counts.values()),py_lines=sum(len(s.splitlines()) for s in sources),
                imports=sum(isinstance(n,(ast.Import,ast.ImportFrom)) for s in sources for n in ast.walk(ast.parse(s))),
                help_ms_opens_modules=list(map(statistics.median,zip(*samples))))


if __name__=='__main__':
    package=ROOT/'dist/Mission-2.4.0-rc.2.zip'
    if hashlib.sha256(package.read_bytes()).hexdigest()!='b677563768b29f47aac716eee38a763fca49f97f282e61a9e90cc2fcaaa9fb8a':
        raise ValueError('RC2 hash')
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(package) as z:
            z.extractall(tmp)
        print(json.dumps(dict(rc2=measure(Path(tmp)),candidate=measure(ROOT)),indent=2))

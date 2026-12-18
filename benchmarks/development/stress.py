"""Replay independent, seeded inputs against both inspected source snapshots."""
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

SEED=23012026
N=500


def rows():
    rng=random.Random(SEED)
    variants=['ß','SS','σ','ς','中','ﬁ','FI','Alice','ALICE','a.li','a+tag','ı','i','İ']
    padding=['','\t','  ','\u3000','\u2003','\u00a0']
    for _ in range(N):
        items=[]
        for _ in range(rng.randrange(0,45)):
            user=rng.choice(variants)+rng.choice(['@EXAMPLE.com','@example.COM'])
            items.append((rng.choice(padding)+user+rng.choice(padding),rng.randint(1,500)))
            if rng.random()<.2:
                items.append(items[-1])
        yield items


def probe():
    from roster import summarize
    passed=0
    for source in rows():
        # Reference uses an ordered list and a backwards search for each last count.
        clean=[(email.strip().casefold(),count) for email,count in source]
        first=[]
        for email,count in clean:
            if email not in first:
                first.append(email)
        expected=[(key,next(n for e,n in reversed(clean) if e==key)) for key in first]
        actual=list(source)
        result=summarize(actual)
        passed+=int(result==expected and actual==source and summarize(result)==expected)
    return passed


def assess(work):
    totals=[]
    for n in (1,2):
        files=json.loads((work/'gate'/str(n)/'artifact.json').read_text(encoding='utf8'))
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            for name in ('roster.py','legacy.py'):
                (base/name).write_text(files[name],encoding='utf8')
            (base/'stress.py').write_bytes(Path(__file__).read_bytes())
            out=subprocess.check_output([sys.executable,'-I','-B','stress.py'],cwd=base,timeout=20)
            totals.append(int(out))
    if not totals[0]<N==totals[1]:
        raise ValueError(totals)
    return dict(seed=SEED,total=N,round1=totals[0],round2=totals[1])


if __name__=='__main__':
    if len(sys.argv)==1:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        print(probe())
    else:
        print(json.dumps(assess(Path(sys.argv[1]).resolve())))

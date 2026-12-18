"""Read-only tracked-text inventory for a nominated Mission checkout."""
import argparse,ast,hashlib,json,subprocess
from pathlib import Path


def scan(root):
    def git(*args):
        return subprocess.check_output(['git','--no-optional-locks','-C',root,*args]).decode('utf8').strip('\n')
    if Path(git('rev-parse','--show-toplevel')).resolve()!=root or not (root/'core/SKILL.md').is_file():
        raise ValueError('expected Mission repository root')
    def names(*args):
        return sorted(set(git('ls-files','-z',*args).split('\0'))-{''})
    files={}
    groups={}
    for name in names('--cached'):
        p=root/name
        if p.resolve(strict=True)!=p or p.is_symlink() or not p.is_file() or p.relative_to(root).parts[0] in ('local','dist'):
            raise ValueError('unexpected path '+name)
        raw=p.read_bytes()
        text=raw.decode('utf-8-sig').replace('\r\n','\n')
        if '\0' in text:
            raise ValueError('binary file '+name)
        sha=hashlib.sha256(raw).hexdigest()
        files[name]=dict(sha256=sha,chars=len(text),lines=len(text.splitlines()))
        if name.endswith('.py'):
            files[name]['functions']=[(x.name,x.lineno,x.end_lineno) for x in ast.walk(ast.parse(text))
                                      if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))]
        groups.setdefault(sha,[]).append(name)
    baseline=json.loads((root/'audit/phase1/BASELINE.json').read_bytes())
    reading={}
    for k,b in baseline['prompt_scenarios'].items():
        if k in ('lite','full'):
            reading[k]=sum(files[f]['chars'] for f in b['files'])
    other=names('--others','--exclude-standard')
    return dict(commit=git('rev-parse','HEAD'),tracked=len(files),untracked=other,
                working_changes=git('status','--porcelain','-uno').splitlines(),
                reading=reading,duplicates=[g for g in groups.values() if len(g)>1],files=files,
                decision='DEFER',scope='tracked working text only, semantic review pending')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout',type=Path)
    parser.add_argument('--mode',choices=('audit','simplify','compare'),default='audit')
    parser.add_argument('--baseline',type=Path)
    args=parser.parse_args()
    if (args.mode=='compare')!=bool(args.baseline):
        parser.error('only compare requires --baseline')
    report=scan(args.checkout.resolve(strict=True))
    if args.mode=='simplify':
        report['review']={'alternatives':['remove a redundant step','merge duplicate checks','delegate verified native capability'],
                          'questions':['original failure','native replacement','test that would fail','simpler choice','maintenance cost'],
                          'outcomes':'KEEP SIMPLIFY MERGE REPLACE REMOVE DEFER'.split()}
        report['long_functions']=sorted(
            [(end-start+1,path,name,start) for path,row in report['files'].items()
             for name,start,end in row.get('functions',[]) if end-start>=59],reverse=True)
    elif args.baseline:
        old=json.loads(args.baseline.read_bytes())
        report['delta']={k:report['reading'][k]-old['reading'][k] for k in report['reading']}
        report['changed']=[n for n in sorted(set(old['files'])|set(report['files']))
                           if old['files'].get(n,{}).get('sha256')!=report['files'].get(n,{}).get('sha256')]
    print(json.dumps(report,indent=2))

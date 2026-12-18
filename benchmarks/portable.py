"""Check only the copied historical files against Phase 1. Never reopen a gate."""
import argparse, hashlib, json
from pathlib import Path


def local(root, relative):
    if relative.anchor or '..' in relative.parts or not relative.parts or ':' in str(relative):
        raise ValueError('unsafe relative path')
    p=root
    for part in relative.parts:
        p=p/part
        if getattr(p.lstat(),'st_file_attributes',0)&1024 or p.is_symlink():
            raise ValueError('redirected path')
    if not p.is_file() or p.resolve(strict=True)!=p:
        raise ValueError('missing or redirected')
    return p.read_bytes()


def references(obj):
    if isinstance(obj,dict):
        if 'file' in obj and 'sha256' in obj:
            yield obj['file'],obj['sha256']
        for v in obj.values():
            yield from references(v)
    if isinstance(obj,list):
        for v in obj:
            yield from references(v)


def check(original,copy,rows):
    if not original.is_absolute() or not copy.is_absolute() or original==copy or copy.resolve(strict=True)!=copy:
        raise ValueError('supply distinct absolute physical roots')
    count=0
    errors=[]
    for row in rows:
        base=Path('local')/row['dataset']/row['host']
        try:
            gate=base/'work/gate'
            raw=local(copy,gate/'state.json')
            if hashlib.sha256(raw).hexdigest()!=row['state_sha256']:
                raise ValueError('state fingerprint changed')
            state=json.loads(raw)
            if hashlib.sha256(local(copy,gate/'plan.json')).hexdigest()!=state['pin']:
                raise ValueError('plan pin changed')
            refs=set(references(state))
            if len(refs)!=row['unique_refs']:
                raise ValueError('reference count changed')
        except (OSError,ValueError,KeyError) as e:
            errors.append(f'{base} {e}')
            continue
        for name,sha in sorted(refs):
            try:
                rel=Path(name).relative_to(original/base)
                if hashlib.sha256(local(copy,base/rel)).hexdigest()!=sha:
                    raise ValueError('SHA256 mismatch')
                count+=1
            except (OSError,ValueError) as e:
                errors.append(f'{name} {e}')
    return dict(matched=count,expected=sum(x['unique_refs'] for x in rows),errors=errors)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original',type=Path)
    parser.add_argument('copy',type=Path)
    args=parser.parse_args()
    baseline=Path(__file__).resolve().parents[1]/'audit/phase1/BASELINE.json'
    result=check(args.original,args.copy,json.loads(baseline.read_bytes())['history'])
    print(json.dumps(result))
    raise SystemExit(int(bool(result['errors'] or result['matched']!=42)))

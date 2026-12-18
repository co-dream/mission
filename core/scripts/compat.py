"""Local pstack compatibility probe. No updates, downloads, writes or execution."""
import argparse,json,re,sys
from hosts import CORE, Host, HOSTS, digest, references, require
from preferences import get
from hosts import read
from pathlib import Path


def snapshot(h, aliases=None):
    aliases=aliases or {}
    keys=references()
    require(keys and set(aliases)<=set(keys),'unknown capability')
    names=[aliases.get(k,k) for k in keys]
    require(len(set(names))==len(keys),'ambiguous mapping')
    routes={}
    root=h.root.resolve(strict=True)
    for key,name in zip(keys,names):
        require(re.fullmatch('[a-z][a-z0-9-]*',name),'unsafe alias')
        folder=root/('pstack-'+name) if h.name=='codex' and not h.guide else root/'skills'/name
        path=folder/'SKILL.md'
        require(path.is_file() and path.resolve()==path and path.stat().st_size>0,'missing or redirected '+key)
        routes[key]=dict(name=name,sha256=digest(path))
    return dict(host=h.name,layout='guide' if h.guide else 'native',version=h.version,routes=routes)


def probe(host,mode,manifest=None,required=False,factory=Host):
    require(mode in ('auto','strict','builtin'),'invalid fallback policy')
    fallback='blocked' if required or mode=='strict' else 'builtin'
    if mode=='builtin':
        return dict(status=fallback,reason='disabled by preference')
    try:
        h=factory(host)
        expected=read(manifest or CORE/'compat'/ (host+'.json'))
        require(set(expected['routes'])==set(references()),'capability set changed')
        actual=snapshot(h,{k:v['name'] for k,v in expected['routes'].items()})
        changes=[k for k,v in actual['routes'].items() if expected['routes'][k]!=v]
        require(actual==expected,'unreviewed host/layout/version or routes '+','.join(changes))
        return dict(status='compatible',root=str(h.root),**actual)
    except (ValueError,OSError,TypeError,KeyError,AttributeError,IndexError,RuntimeError) as e:
        return dict(status=fallback,reason=str(e))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('host',choices=HOSTS)
    p.add_argument('--required',action='store_true')
    p.add_argument('--manifest',type=Path)
    p.add_argument('--candidate',action='store_true')
    p.add_argument('--aliases',type=Path)
    args=p.parse_args()
    if args.candidate:
        result=snapshot(Host(args.host),read(args.aliases) if args.aliases else {})
    else:
        if args.aliases:
            p.error('--aliases requires --candidate')
        result=probe(args.host,get(args.host)['pstack_mode'],args.manifest,args.required)
    print(json.dumps(result,indent=2))
    sys.exit(int(result.get('status')=='blocked'))

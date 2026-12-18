"""Read just the selected cards, their neighbours and local regression ids."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from evidence import need


def ident(key):
    need(isinstance(key,str) and re.fullmatch('[A-Za-z0-9_-]{1,80}',key), 'invalid id')
    return key


def inside(base, name):
    path=(base/name).resolve()
    need(path.is_relative_to(base) and not Path(name).is_absolute() and ':' not in name,
         'outside project')
    return path


def impact(project, selected):
    base=Path(project).resolve(strict=True)
    need(base.is_dir() and type(selected) is list and selected, 'specify project and features')
    direct={ident(x) for x in selected}
    hashes={}
    def fetch(name, optional=False):
        path=inside(base,name)
        if optional and not path.exists():
            return {}
        raw=path.read_bytes()
        hashes[name]=hashlib.sha256(raw).hexdigest()
        return json.loads(raw.decode('utf-8-sig'))
    index=fetch('.mission/features/index.json',True)
    deps={}
    for key, item in index.items():
        deps[ident(key)]={ident(x) for x in item['depends']}
        need(deps[key]<=index.keys(), 'unknown dependency')
    # Walk reverse edges transitively. Include direct prerequisites without
    # recursively pulling in every other user of those prerequisites.
    affected=set(direct)
    while True:
        more={k for k,v in deps.items() if v & affected}-affected
        if not more:
            break
        affected.update(more)
    shared=set().union(*(deps.get(k,set()) for k in affected))-affected
    all_keys=affected|shared
    stale=[]
    dependencies={key:sorted(deps[key]) for key in sorted(affected & deps.keys())}
    cards=[]
    for key in sorted(all_keys & index.keys()):
        card='.mission/features/'+key+'.md'
        cards.append(card)
        item=index[key]
        files=item['files']
        if (not inside(base,card).is_file() or item.get('status')!='verified' or not files
            or any(not inside(base,f).is_file() or hashlib.sha256(inside(base,f).read_bytes()).hexdigest()!=h
                   for f,h in files.items())):
            stale.append(key)
    regressions=fetch('.mission/regression/index.json',True)
    tests={ident(k):[v['test'],v['status']] for k,v in regressions.items() if v['feature'] in all_keys}
    need(all(isinstance(v,str) and v.strip() for v,status in tests.values()), 'missing test id')
    return dict(dependencies=dependencies,direct=sorted(direct),indirect=sorted(affected-direct),shared=sorted(shared),
                unknown=sorted(all_keys-index.keys()),stale=stale,cards=cards,tests=tests,index_hashes=hashes)


def chart(data, cases):
    edges=data['edges']
    start=data['start']
    end=set(data['end'])
    need(0<len(edges)<=20 and end and start not in end,'invalid flow')
    seen=set()
    states=set(end)|{start}
    for src,event,dst,case in edges:
        need(all(isinstance(x,str) and x.strip() for x in [src,event,dst]) and
             src not in end and (src,event) not in seen and case in cases,'invalid transition')
        seen.add((src,event))
        states.update([src,dst])
    forward,back={start},set(end)
    for _ in states:
        for src,event,dst,case in edges:
            if src in forward:
                forward.add(dst)
            if dst in back:
                back.add(src)
    need(states==forward==back,'unreachable or trapped state')
    inv=data['invariants']
    need(3<=len(inv)<=5 and all(k.strip() and v in cases for k,v in inv.items()),'uncovered invariant')


def bind(plan, during=False):
    if 'chart' in plan:
        chart(plan['chart'],plan['cases'])
    if 'features' in plan:
        info=impact(Path.cwd(),plan['features'])
        approved=plan.get('impact')
        if during:
            # Source edits are expected, new mandatory tests or dependencies are not.
            need(all(info[k]==approved[k] for k in ('direct','indirect','shared','tests','unknown','dependencies')),
                 'feature dependencies or tests changed')
        else:
            need(info==approved, 'review current impact before locking')
        for key,(name,status) in info['tests'].items():
            rule=plan.get('contracts',{}).get('reg-'+key,{})
            need(rule.get('kind')==('human' if status=='manual' else 'tests') and rule.get('test')==name,'missing regression '+key)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('features',nargs='+')
    print(json.dumps(impact(Path.cwd(),parser.parse_args().features),ensure_ascii=False,indent=2))

"""Append an approved project-local regression or card. Never execute registered text."""
import argparse
import json
from pathlib import Path
from storage import exclusive,save
from features import ident, inside, need


def register(project, group, key, entry):
    base=Path(project).resolve(strict=True)
    ident(key)
    need(group in ('features','regression'),'unknown index')
    path=inside(base,'.mission/'+group+'/index.json')
    if group=='regression':
        ident(entry['feature'])
        for field in ('problem','invariant','test','reproduction','version'):
            need(isinstance(entry[field],str) and entry[field].strip(),'missing '+field)
        need(entry['status'] in ('manual','verified'),'invalid status')
    else:
        need(entry['status'] in ('verified','inferred','stale') and type(entry['files']) is dict
             and type(entry['depends']) is list,'invalid card')
        for dep in entry['depends']:
            ident(dep)
        for name in entry['files']:
            inside(base,name)
        need(inside(base,'.mission/features/'+key+'.md').is_file(),'missing card')
    path.parent.mkdir(parents=True,exist_ok=True)
    with exclusive(path.with_suffix('.writer')):
        need(not path.with_suffix('.lock').exists(),'legacy index.lock present, verify old writer before migration')
        data=json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
        need(key not in data,'id exists, review an explicit diff')
        data[key]=entry
        save(path,data)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('group',choices=['features','regression'])
    p.add_argument('key')
    p.add_argument('entry',type=Path)
    args=p.parse_args()
    register(Path.cwd(),args.group,args.key,json.loads(args.entry.read_text(encoding='utf-8-sig')))

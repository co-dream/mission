"""No network or model calls. Never replace a foreign skill."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from uuid import uuid4

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'core/scripts'))
import preferences as prefs
import hosts

ALIASES={'codex':'codex-mission','cc':'cc-mission','gemini':'gemini-mission'}
BINS={'codex':'codex','cc':'claude','gemini':'agy'}
VERSION=(ROOT/'VERSION').read_text().strip()
MARK='.mission-files.json'


def target(h):
    if h=='codex':
        return Path(os.getenv('CODEX_HOME') or Path.home()/'.codex')/'skills'
    if h=='cc':
        return Path(os.getenv('CLAUDE_CONFIG_DIR') or Path.home()/'.claude')/'skills'
    return Path.home()/'.gemini/config/skills'


def linked(p):
    return p.is_symlink() or bool(getattr(p.lstat(),'st_file_attributes',0) & 1024)


def manifest(path):
    hashes={}
    for p in [path,*path.rglob('*')]:
        if linked(p):
            raise ValueError('linked installation, refusing replacement')
        if p.is_file() and p!=path/MARK and '__pycache__' not in p.parts:
            hashes[p.relative_to(path).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def check(path,h):
    if path.is_symlink() or (path.exists() and linked(path)):
        raise ValueError('keep existing link: '+str(path))
    if not path.exists():
        return False
    if not (path/MARK).is_file() or linked(path/MARK):
        raise ValueError('unmanaged skill at '+str(path))
    old=prefs.load(path/MARK)
    if old['host']!=h or old['files']!=manifest(path):
        raise ValueError('local edits detected: '+str(path))
    return True


def stage(h,folder):
    core=folder/'mission'
    shutil.copytree(ROOT/'core',core,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copy2(ROOT/'config/defaults.json',core/'defaults.json')
    (core/'binding.json').write_text(json.dumps(dict(host=h,version=VERSION)),encoding='utf8')
    shutil.copytree(ROOT/'platforms'/h,folder/ALIASES[h])
    for path in (core,folder/ALIASES[h]):
        (path/MARK).write_text(json.dumps(dict(host=h,version=VERSION,files=manifest(path))),encoding='utf8')


def change(h,action,backup=None):
    root=target(h)
    if not root.is_absolute() or root.resolve()==ROOT or root.resolve().is_relative_to(ROOT):
        raise ValueError('invalid skills directory')
    if root.exists() and linked(root):
        raise ValueError('linked skills directory; use an isolated profile')
    names=('mission',ALIASES[h])
    if h=='codex' and action!='uninstall':
        common=Path.home()/'.agents/skills'
        if common.resolve()!=root.resolve() and any((common/n).exists() for n in names):
            raise ValueError('existing shared Mission detected; keep it or use an isolated profile')
    store=root.parent/'.mission-packages'/h
    store.mkdir(parents=True,exist_ok=True)
    lock=store/'busy'
    with lock.open('x'):
        pass
    try:
        present=[check(root/n,h) for n in names]
        if any(present)!=all(present):
            raise ValueError('incomplete installation, inspect backups')
        if action=='install' and any(present):
            return dict(status='already installed',action='use update')
        if action in ('update','uninstall') and not all(present):
            raise ValueError('no managed installation')
        root.mkdir(parents=True,exist_ok=True)
        job=store/uuid4().hex
        job.mkdir()
        incoming=job/'new'
        if action=='restore':
            import re
            if not re.fullmatch('[0-9a-f]{32}',backup or ''):
                raise ValueError('use the backup ID')
            old=store/backup/'previous'
            if not all(check(old/n,h) for n in names):
                raise ValueError('invalid backup')
            shutil.copytree(old,incoming)
        elif action!='uninstall':
            stage(h,incoming)
        saved=job/'previous'
        saved.mkdir()
        with contextlib.ExitStack() as undo:
            for n in names:
                dst=root/n
                if check(dst,h)!=present[0]:
                    raise ValueError('installation changed')
                if present[0]:
                    dst.rename(saved/n)
                    undo.callback((saved/n).rename,dst)
                if action!='uninstall':
                    (incoming/n).rename(dst)
                    undo.callback(dst.rename,incoming/n)
                    check(dst,h)
            undo.pop_all()
        return dict(status=action,root=str(root),backup=job.name if present[0] else None)
    finally:
        lock.unlink()


def doctor(h):
    root=target(h)
    result=dict(host=h,cli=bool(shutil.which(BINS[h])),target=str(root),mode=prefs.get(h)['mode'])
    try:
        if h=='codex' and (Path.home()/'.agents/skills/mission').exists():
            result['notice']='Shared mission already present. Existing installations are protected.'
        result['installed']=all(check(root/n,h) for n in ('mission',ALIASES[h]))
    except (ValueError,OSError,KeyError) as err:
        result['installed']=False
        result['notice']=str(err)
    try:
        route=hosts.Host(h).routes()
        result['pstack']=route['version']
        result['integration']=route.get('integration','native layout')
    except (KeyError,ValueError,OSError) as err:
        result['pstack']=None
        result['dependency']='See INSTALL.md for official pstack setup. '+str(err)
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['doctor','install','update','uninstall','restore','setup'])
    p.add_argument('host',choices=ALIASES,nargs='?')
    p.add_argument('--backup')
    args=p.parse_args()
    if args.action=='doctor':
        items=[doctor(h) for h in ([args.host] if args.host else ALIASES)]
        print(json.dumps(items,indent=2))
        return
    h=args.host
    if args.action=='setup':
        print(json.dumps([doctor(x) for x in ALIASES],indent=2))
        h=h or input('Select one host (codex/cc/gemini) ').strip()
        if h not in ALIASES:
            p.error('invalid host')
        c=prefs.get(h)
        mode=input('Mode (single/smart/manual/hybrid) ['+c['mode']+'] ').strip() or c['mode']
        manual=input('Worker host/model/effort ') if mode=='manual' else None
        preference=input('Preference (economy/balanced/quality/custom) ['+c['preference']+'] ').strip() or c['preference']
        weights=list(map(int,input('Quality familiarity stability speed economy, total 100 ').split())) if preference=='custom' else c['weights']
        opts=dict(mode=mode,manual=manual or c['manual'],preference=preference,weights=weights)
        for opt in ('learning','share','public_data','updates'):
            ans=input(f'{opt} yes/no [{c[opt]}] ').strip().lower()
            if ans not in ('','yes','no'):
                p.error('use yes/no')
            opts[opt]=ans=='yes' if ans else c[opt]
        prefs.validate(h,c|opts)
        if input('Install Mission and save settings? [yes/no] ')!='yes':
            return
        print(change(h,'install'))
        prefs.configure(h,**opts)
    else:
        if not h:
            p.error('select one host')
        print(json.dumps(change(h,args.action,args.backup)))
    if args.action!='uninstall':
        print(json.dumps(doctor(h),indent=2))


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError) as err:
        sys.exit('BLOCKED: '+str(err))

"""Build candidates outside discovery paths. Journal every file before activation."""
from storage import exclusive
import re, shutil, subprocess
from pathlib import Path
from uuid import uuid4
from hosts import (HOME, MAIN, BASE, Host, blob, cc_entry, compare, digest, git_hash,
                   read, require, save)

def files(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob('*') if p.is_file()}


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def patch(h, src, report, old, new):
    for k in report['changed']:
        if h.name == 'gemini':
            if k.startswith(('automations/', '.cursor-plugin/')) or k == '.gitignore':
                continue
            if k == 'plugin.json':
                meta = read(src/k)
                meta['version'] = report['latest']
                save(src/k, meta)
                continue
        path = src/k
        require(path.resolve().is_relative_to(src.resolve()), 'path escape')
        require((k in old) == path.is_file(), 'local layout differs: '+k)
        data = blob(h,report['revision'],k,new[k]) if k in new else None
        if k in old:
            current = path.read_bytes()
            if old[k] not in (git_hash(current),git_hash(current.replace(b'\r\n',b'\n'))):
                require(h.name == 'gemini' and k.endswith('.md') and data is not None,
                        'local adaptation conflict: '+k)
                base = src.parent/'base'
                incoming = src.parent/'incoming'
                base.write_bytes(blob(h,report['baseline'],k,old[k]))
                incoming.write_bytes(data)
                data = subprocess.run(['git','merge-file','-p',str(path),str(base),str(incoming)],
                                      stdout=subprocess.PIPE,check=True).stdout
        if data is None:
            path.unlink()  # private candidate only
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)


def candidate(h,job,report,old,new):
    require(not report['removed'],'removed skills require migration review')
    if h.name == 'codex':
        raise ValueError('Use your Codex adapter maintainer for pstack updates')
    else:
        dest = job/'candidate'
        shutil.copytree(h.root,dest,ignore=shutil.ignore_patterns('.in_use'))
        patch(h,dest,report,old,new)
        if h.name == 'gemini':
            require(not report['added'],'new Gemini junctions require review')
            require((dest/'skills/pstack-swarm/SKILL.md').is_file(), 'swarm mapping lost')
    require(h.info(dest)['version']==report['latest'],'wrong candidate version')
    h.routes(dest)
    for k in new:
        if re.fullmatch('skills/[^/]+/SKILL.md',k):
            name = k.split('/')[1]
            if h.name == 'gemini' and name=='swarm':
                name='pstack-swarm'
            entry = dest/('pstack-'+name if h.name=='codex' else 'skills/'+name)/'SKILL.md'
            require(entry.is_file() and entry.read_text(encoding='utf8').startswith('---'),'invalid skill '+name)
    return dest


def validate_path(h,path):
    if h.name=='cc':
        require(path==h.registry and path.resolve()==path, 'registry redirected')
    else:
        require('..' not in path.parts and path.resolve()==path and path.is_relative_to(h.root),'redirected path')
        if h.name=='codex':
            require(path.relative_to(h.root).parts[0].startswith('pstack-'),'unrelated skill')


def snapshot(h):
    if h.name=='codex':
        return {p.name:files(p) for p in h.root.glob('pstack-*') if p.is_dir()}
    if h.name=='cc':
        return digest(h.registry),files(h.root)
    return files(h.root)


def prepare(h,job,dest,report):
    if h.name=='cc':
        cache = h.profile/'plugins/cache/cursor-plugins/pstack'/report['latest']
        require(cache.resolve()==cache and (not cache.exists() or files(cache)==files(dest)),
                'different cache exists or redirected')
        reg = read(h.registry)
        entry = cc_entry(reg)
        require(entry==h.entry,'profile changed')
        shutil.copytree(h.root,job/'previous-plugin',ignore=shutil.ignore_patterns('.in_use'))
        entry.update(version=report['latest'],installPath=str(cache),gitCommitSha=report['revision'])
        save(job/'registry.json',reg)
        pairs = [(h.registry,job/'registry.json')]
        if not cache.exists():
            shutil.copytree(dest,cache)
        require(files(dest)==files(cache),'incomplete plugin')
    else:
        pairs = [(h.root/k,dest/k) for k in files(dest)]
        if h.name=='codex':
            current = {e['name'] for e in h.info(h.root)['entries']}
            for folder in dest.iterdir():
                require(folder.name in current or not (h.root/folder.name).exists(),'skill collision')
        for folder in ([h.root/n for n in current] if h.name=='codex' else [h.root]):
            for file in folder.rglob('*'):
                if file.is_file() and not (dest/file.relative_to(h.root)).exists():
                    raise ValueError('file removal needs review: '+str(file))
    changes=[]
    for path,src in pairs:
        validate_path(h,path)
        before = digest(path) if path.is_file() else None
        after = digest(src)
        if before==after:
            continue
        backup = job/'backup'/str(len(changes))
        if before:
            copy(path,backup)
            require(digest(backup)==before,'backup failed')
        changes.append([str(path),str(src),str(backup),before,after])
    require(changes,'no changes')
    return changes


def swap(h,job,changes,undo=False):
    for target,src,bak,old,new in (reversed(changes) if undo else changes):
        path = Path(target)
        validate_path(h,path)
        now = digest(path) if path.exists() else None
        expected, wanted, source = (new,old,Path(bak)) if undo else (old,new,Path(src))
        if now==wanted:
            continue
        require(now==expected,'concurrent edit '+target)
        if wanted is None:
            path.rename(job/uuid4().hex)
        else:
            require(source.resolve().is_relative_to(job.resolve()) and digest(source)==wanted,'snapshot drift')
            tmp = path.with_name(uuid4().hex+'.tmp')
            copy(source,tmp)
            tmp.replace(path)
        require((digest(path) if path.exists() else None)==wanted,'write failed')


def activate(h,job,changes,revision):
    active = h.state/'active.json'
    previous = read(active) if active.exists() else {}
    record = dict(job=job.name,changes=changes,previous=previous,revision=revision)
    save(job/'journal.json',record)
    pending = h.state/'pending.json'
    save(pending,dict(job=job.name))
    try:
        swap(h,job,changes)
        Host(h.name).routes()
        save(active,dict(job=job.name,revision=revision))
        pending.unlink()
    except Exception:
        swap(h,job,changes,True)
        save(active,previous)
        pending.unlink()
        raise
    return dict(installed=revision,backup=job.name)


def manage(h,action,token):
    pending, active = h.state/'pending.json', h.state/'active.json'
    if action=='history':
        return {p.stem:read(p) if p.exists() else {} for p in (pending,active)}
    require(token,'explicit confirmation required')
    h.state.mkdir(parents=True,exist_ok=True)
    with exclusive(h.state/"lock"):
        require(pending.exists()==(action=='recover'),'check pending recovery')
        if action=='apply':
            report,old,new = compare(h)
            require(report['token']==token and report['changed'],'no matching update')
            job = h.state/uuid4().hex[:16]
            job.mkdir()
            save(job/'report.json',report)
            baseline = snapshot(h)
            dest = candidate(h,job,report,old,new)
            require(snapshot(h)==baseline,'concurrent update')
            changes = prepare(h,job,dest,report)
            require(snapshot(h)==baseline,'settings changed during staging')
            return activate(h,job,changes,report['revision'])
        require(re.fullmatch('[a-f0-9]{16}',token) and read(pending if pending.exists() else active).get('job')==token,'wrong backup')
        job=h.state/token
        journal=read(job/'journal.json')
        if h.name=='cc':
            registry_backup=Path(journal['changes'][0][2])
            previous_root=Path(cc_entry(read(registry_backup))['installPath'])
            require(previous_root.is_dir() and files(job/'previous-plugin')==
                    {k:v for k,v in files(previous_root).items() if not k.startswith('.in_use/') and k!='.in_use'},
                    'previous Claude cache absent or changed, keeping current version')
            h.routes(previous_root)
        if action=='rollback':
            for target,src,bak,old,new in journal['changes']:
                validate_path(h,Path(target))
                require(digest(Path(target))==new,'live change since installation')
                require(not old or digest(Path(bak))==old,'damaged backup')
        save(pending,dict(job=token))
        swap(h,job,journal['changes'],True)
        save(active,journal['previous'])
        Host(h.name).routes()
        pending.unlink()
        return dict(restored=token)

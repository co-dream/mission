"""Verify DUAL01 raw events at their original capture boundaries. No inference or old adapters."""
import hashlib,json,os,re,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from contextlib import contextmanager
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'core/scripts'))
import blind,mission


@contextmanager
def chdir(root):
    before=Path.cwd()
    try:
        os.chdir(root)
        yield
    finally:
        os.chdir(before)


def prefix(source,target,expected):
    target.parent.mkdir(parents=True,exist_ok=True)
    h=hashlib.sha256()
    with source.open('rb') as f, target.open('wb') as out:
        for line in f:
            h.update(line)
            out.write(line)
            if h.hexdigest()==expected:
                return
    raise ValueError('capture boundary not found')


def replay(root):
    def load(name):
        return mission.read(root/name)
    for name,checksum in load('manifest.json').items():
        if Path(name).name!=name or mission.digest((root/name).read_bytes())!=checksum:
            raise ValueError('changed capture '+name)
    state=mission.load_state(root/'gate/state.json')
    plan=load('gate/plan.json')
    assert state['pin']==mission.digest((root/'gate/plan.json').read_bytes())
    mission.recheck(state)
    codex=Path(os.getenv('CODEX_HOME') or Path.home()/'.codex')/'sessions'
    cc=Path(os.getenv('CLAUDE_CONFIG_DIR') or Path.home()/'.claude')/'projects'
    project=root/'src'
    folder=Path(re.sub('[^a-zA-Z0-9]','-',str(project)))
    sid=state['bridge_id']
    with tempfile.TemporaryDirectory() as tmp, chdir(root), patch.dict(os.environ,CODEX_HOME=tmp,CLAUDE_CONFIG_DIR=tmp):
        home=Path(tmp)
        sessions=home/'sessions/2026/12/16'
        profiles=home/'projects'/folder
        for name,role,artifact,logs in [
            ('direct1','builder','artifact1','build1 code1 ack1'),
            ('direct2','builder','artifact2','build1 code2 ack2'),
            ('direct-draft','draft','draft','first draftack'),
            ('direct-reviewer','reviewer','review','first final finalack')]:
            record=load(name+'.json')
            event=load('delivered1.json' if name=='direct1' else 'delivered2.json' if role=='builder' else 'reviewdelivered.json')
            key=event['agent']
            assert key==record['native_child'] and event['parent']==record['native_parent']
            if role=='builder':
                path,=codex.glob('????/??/??/*-'+key+'.jsonl')
                target=sessions/path.name
            else:
                target=profiles/sid/'subagents'/('agent-'+key+'.jsonl')
                path=cc/target.relative_to(home/'projects')
            prefix(path,target,record['sha256'])
            current=dict(state,ticket=event['ticket'],retries=event['round']-1)
            digest=mission.digest((root/(artifact+'.json')).read_bytes())
            paths=[root/(k+'.jsonl') for k in logs.split()]
            item=blind.attest(plan,current,event,paths,role,digest)
            assert item['marker']==record['marker']
            # In-memory copy only. Exercise the new close-time recheck with this live parse.
            state['history'].append(dict(attestation=item))
            print(name,item['signal']['source'])
        parent,=codex.glob('????/??/??/*-'+state['parent_id']+'.jsonl')
        (sessions/parent.name).write_bytes(parent.read_bytes())
        (profiles/(sid+'.jsonl')).write_bytes((cc/folder/(sid+'.jsonl')).read_bytes())
        saved=state.pop('verified_usage')
        mission.close_dispatch(plan,state,root/'report.json',True,True,True)
        assert state['verified_usage']==saved
        print('close_dispatch matched all four identities without adapters')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    replay(Path(sys.argv[1]).resolve(strict=True))

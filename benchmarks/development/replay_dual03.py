"""Read only DUAL03 private captures. Replay each pre-ack turn at its native tool receipt."""
import os, re, sys, tempfile
from pathlib import Path
from replay_dual01 import mission, prefix, patch, chdir
import billing, handback, execution


def replay(root):
    with chdir(root):
        files=mission.read(root/'manifest.json')
        assert len(files)==63
        for name,digest in files.items():
            assert Path(name).name==name and mission.digest(Path(name).read_bytes())==digest
        s=mission.load_state(root/'gate/state.json')
        plan=mission.read(root/'gate/plan.json')
        assert s['phase']=='PASS' and s['pin']==mission.digest(Path('gate/plan.json').read_bytes())
        mission.recheck(s)
        path=billing.claude_child(execution.workspace(plan),s['parent_id'],s['builder_id'])
        for n,digest in enumerate(['4be676ff8ec8d9e5e1ee97e175cdebf95bfb8a22e9c3f10934a427e2a88d2055',
                                   'a77c468a3108f758dfd6c766afe017a8c24ecabf2cc076463dbe44bcc6642964'],1):
            start=mission.read(Path(f'start{n}.json'))
            assert any(e.get('child')==start for e in s['history'])
            active=dict(s,phase='A',children={'builder':start},ticket=start['ticket'],retries=n-1)
            logs=[root/f'code{n}.jsonl']
            with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,CLAUDE_CONFIG_DIR=tmp):
                dest=Path(tmp).resolve()/'projects'/Path(*path.parts[-4:])
                prefix(path,dest,digest)
                result=handback.recover(plan,active,logs)
                body=re.fullmatch(r'\x60{3}(?:python|py)?\n(.*\n)\x60{3}',result['message'].strip(),re.S)[1]
                assert not result['delivery'] and {'quota.py':body}==mission.read(Path(f'artifact{n}.json'))
            try:
                handback.recover(plan,active,logs)
            except ValueError as e:
                assert 'stale' in str(e)
            else:
                raise AssertionError('superseded native handback accepted')
            print(n,'body matches, later transcript rejected')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    replay(Path(sys.argv[1]).resolve(strict=True))

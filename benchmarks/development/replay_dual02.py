"""Replay trusted DUAL02 private receipts and pinned driver offline, without editing the gate."""
import sys, tempfile
from pathlib import Path
from replay_dual01 import blind, mission, chdir
import challenge, billing, execution, os
from replay_dual01 import prefix, patch


def replay(root):
    with chdir(root):
        files=mission.read(root/'manifest.json')
        assert len(files)==50
        for name,sha in files.items():
            assert Path(name).name==name and mission.digest(Path(name).read_bytes())==sha
        plan=mission.read(root/'gate/plan.json')
        state=mission.load_state(root/'gate/state.json')
        assert state['pin']==mission.digest(Path('gate/plan.json').read_bytes())
        mission.recheck(state)
        challenge.require_pass(plan,state)
        assert state['phase']=='PASS'
        view=mission.summary(plan,state,True)
        assert view['host_result']['counts']==dict(passed=10,skipped=0,failed=0)
        assert state['host_result']['counts']==[10,0,0]
        for role,event,artifact,logs in [
                ('builder','delivered1','artifact1','code1 ack1'),
                ('draft','reviewdelivered','draft','first draftack'),
                ('reviewer','reviewdelivered','review','first final finalack')]:
            paths=[root/(k+'.jsonl') for k in logs.split()]
            digest=mission.digest(Path(artifact+'.json').read_bytes())
            data=mission.read(Path(event+'.json'))
            if role=='draft':
                # The same Claude child continued to final review. Replay through
                # the matching tool_result only, then check the entire log at close.
                src=billing.claude_child(execution.workspace(plan),data['parent'],data['agent'])
                with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,CLAUDE_CONFIG_DIR=tmp):
                    dest=Path(tmp).resolve()/'projects'/Path(*src.parts[-4:])
                    prefix(src,dest,'90d631e7f8220c8d603b4145ed517ebdc98c23f913318e5f801e0ccdd4c90a70')
                    item=blind.attest(plan,state,data,paths,role,digest)
            else:
                item=blind.attest(plan,state,data,paths,role,digest)
            assert any(e.get('attestation')==item for e in state['history'])
            print(role,item['signal']['source'])
        saved=state.pop('verified_usage')
        mission.close_dispatch(plan,state,root/'report.json',True,True,True)
        assert state['verified_usage']==saved
        with tempfile.TemporaryDirectory() as tmp:
            assert plan['challenge']['sha256']=='1def019318f2a25e1ee65f1dacdc141ea938637da8a16c97bdbdfceb723c03f7'
            assert view['version']=='4a96a709291e630fe699c6ae8aef838cb849b3dae1a623599f90a53b2d5a2ab1'
            result=challenge.run(plan,state,Path(tmp),root/'challenge.py',view['version'])
            assert result['ok'] and result['values']==state['challenge']['values']
            print(view['host_result']['counts'],view['challenge']['values'])


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    replay(Path(sys.argv[1]).resolve(strict=True))

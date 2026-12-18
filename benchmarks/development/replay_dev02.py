"""Only use previously reviewed private DEV02 captures. No provider calls."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

scripts=Path(__file__).resolve().parents[2]/'core/scripts'
sys.path.insert(0,str(scripts))
from billing import verify_usage
from context_guard import inspect
from native_events import observe


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def replay(base):
    for name,digest in read(base/'freeze.json').items():
        check(hashlib.sha256((base/name).read_bytes()).hexdigest()==digest,'frozen file drift')
    for h in ('codex','gemini','cc'):
        b=base/h
        state=read(b/'work/gate/state.json')
        data=read(b/'usage.json')
        # Recorded cwd is only a lookup key for host logs. Never dereference original gate evidence.
        recorded=Path(read(b/'work/gate/plan.json')['learning']['project'])
        ctx=dict(host=h,project=str(recorded/'src'),check_review=True)
        for row in data['usage']:
            row['models']=['unknown']
        if h=='cc':
            check(state['phase']=='BLOCKED','unexpected historical state')
            try:
                verify_usage(ctx,data,state)
            except ValueError as e:
                check('did not echo' in str(e),'unexpected failure '+str(e))
            else:
                raise ValueError('stale Claude echo accepted')
            # Identify models only. This interrupted repair never counts as a delivery.
            verify_usage(ctx,data,dict(state,ticket=None))
            print('cc latest delivery rejected as expected')
        else:
            verify_usage(ctx,data,state)
        if h=='gemini':
            verify_usage(ctx,dict(usage=[data['usage'][0],data['usage'][2]]),state)
        check(all(row['models']==[state['selected'].split('/')[1]] for row in data['usage']),h)
        print(h,'native identities',len(data['usage']))
    parent,child=state['parent_id'],state['builder_id']
    for name in ('build','repair'):
        result=inspect([b/(name+'.jsonl')],parent,child)
        print(name,result)
        check(result['decision']=='STOP','missed context pressure')
    log=b/'repair.jsonl'
    check(observe('cc',parent,child,state['ticket'],[log])['state']=='failed','missing failure')
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        src=work/'src'
        src.mkdir()
        bundle=read(b/'round2.json')
        check(set(bundle)=={'peak.py','legacy.py','test_regression.py'},'unexpected files')
        for name,body in bundle.items():
            check((b/'work/src'/name).read_text(encoding='utf-8-sig')==body,'source drift')
            (src/name).write_text(body,encoding='utf8')
        plan=read(b/'work/input.json')
        plan['learning']['project']=str(work)
        plan['reviewer_model']='claude-test'  # offline fixture, never dispatched
        plan['limits']=dict(parents=1,builders=1,reviewers=1,source='fixture',unit='offline')
        cfg=plan['execution']
        cfg['workspace']='src'
        cfg['host'].update(salvage=list(bundle),authorization='offline diagnostic fixture only')
        cfg['inputs']={k:v for k,v in cfg['inputs'].items() if k in ('TASK.md','rules.txt','acceptance.py')}
        for name in cfg['inputs']:
            shutil.copy2(base/name,work/name)
        (work/'input.json').write_text(json.dumps(plan))
        env=dict(os.environ,MISSION_HOME=str(work/'settings'))
        env.pop('CODEX_THREAD_ID',None)
        pin=None

        def cli(action,*args,reject=None):
            cmd=[sys.executable,'-X','utf8','-B',scripts/'mission.py',action,'gate']
            p=subprocess.run(cmd+(['--pin',pin] if pin else [])+list(args),
                             env=env,cwd=work,capture_output=True,encoding='utf8',timeout=30)
            check(p.returncode==(1 if reject else 0) and (not reject or reject in p.stderr),
                  action+': '+p.stderr)
            return p.stdout

        pin=cli('init','--plan','input.json').split()[1]
        cli('preflight','--runner','host')
        cli('lock')
        ticket=read(work/'gate/advice.json')['ticket']
        # Isolated single-round failure fixture bound to the original native IDs.
        for status in ('started','failed'):
            event=dict(pin=pin,ticket=ticket,round=1,role='builder',status=status,
                       parent=parent,agent=child,evidence='offline repair interruption fixture')
            (work/'event.json').write_text(json.dumps(event))
            cli('child','--file','event.json','--native-log',log)
        cli('retry','--reason','context','--method','again','--native-log',b/'build.jsonl',
            reject='Claude context risk')
        digest=json.loads(cli('salvage'))['sha256']
        cli('salvage','--reviewed','0'*64,reject='review exact')
        result=json.JSONDecoder().raw_decode(cli('salvage','--reviewed',digest))[0]
        check(result['counts']==dict(passed=9,skipped=0,failed=0) and result['ok'] and not result['delivery'],'diagnostics')
        cli('finish',reject='verification or review missing')
        cli('blocked')
        final=json.loads(cli('check'))
        check(final['phase']=='BLOCKED' and final['version'] is None and not final['host_result'],'false pass')
        print('diagnostic',result['counts'],final['phase'])
        (work/'gate'/result['observed']).write_bytes(b'{}')
        cli('check',reject='execution evidence changed')


if __name__=='__main__':
    replay(Path(sys.argv[1]).resolve())

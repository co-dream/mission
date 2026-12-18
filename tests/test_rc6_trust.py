import json,tempfile,unittest
from pathlib import Path
import test_challenge as tc
import mission,native_events


class Trust(unittest.TestCase):
    def owner(self,i):
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        prev={}
        for n in range(1+i//6):
            old=q.base/str(n)
            old.mkdir()
            mission.save(old/'plan.json',dict(q.plan,owner='Alice' if not n else 'other',**prev))
            pin=mission.digest((old/'plan.json').read_bytes())
            item=mission.fileproof(q.put('old',1))
            mission.save(old/'state.json',mission.sealed(dict(pin=pin,proof=dict(submit=item),retries=0,phase='PASS')))
            prev=dict(previous=dict(dir=str(old),pin=pin,version=item['sha256']))
        q.plan.update(owner='Bob',independent=True,**prev)
        q.start()
        reviewer=['alice','Alice',' ALICE ','aLiCe','fresh','AgentB'][i%6]
        if i%6<4:
            with self.assertRaisesRegex(ValueError,'past owner'):
                q.evidence(1,1,reviewer)
        else:
            q.call('challenge',*q.evidence(1,1,reviewer))
            self.assertEqual(q.call('finish'),'PASS')

    def timeline(self,h,i):
        def make(kind,a='a'):
            if h=='codex':
                item=dict(type='collab_tool_call',sender_thread_id='p',status='completed',tool='wait',
                          agents_states={a:dict(status=kind,message='t')})
                if kind=='start':
                    item.update(tool='spawn_agent',receiver_thread_ids=[a],agents_states={})
                return dict(type='item.completed',item=item)
            if h=='cc':
                return dict(session_id='p',task_id=a,tool_use_id='id',summary='t',status=kind,
                            subtype={'start':'task_started','running':'task_progress','pending_init':'task_progress'}.get(kind,'task_notification'))
            if kind=='start':
                return dict(step_update=dict(conversation_id='p',tool_name='invoke_subagent',state='DONE',
                             subagent_info=dict(subagents=[dict(conversation_id=a)])))
            if kind in ('running','pending_init'):
                return dict(step_update=dict(conversation_id=a,state=kind))
            return dict(event='result',result=dict(conversation_id=a,status=kind.upper(),response='t'))
        events=[make('start'),make('failed')]
        if i==9:events.append(dict(make('running'),type='item.started'))
        elif i==8:events.insert(1,make('unknown'))
        elif i==0:events.insert(1,make('running'))
        elif i==1:events.append(make('running','other'))
        else:events.append(make(['running','pending_init','unknown','start','completed','failed'][i-2]))
        raw=''.join(json.dumps(e)+chr(10) for e in events).encode()
        args=h,dict(parent='p',agent='a',ticket='t'),raw
        if i<2 and h=='codex':
            with self.assertRaisesRegex(ValueError,'legacy Codex failed'):
                native_events.confirm_exit(*args)
        elif i<2:
            native_events.confirm_exit(*args)
        else:
            with self.assertRaises(ValueError) as caught:
                native_events.confirm_exit(*args)
            self.assertNotIn('legacy Codex failed',str(caught.exception))


for i in range(12):
    setattr(Trust,'test_owner_'+str(i),lambda self,i=i:self.owner(i))
for h in ('cc','codex','gemini'):
    for i in range(10 if h=="codex" else 9):
        setattr(Trust,'test_'+h+'_'+str(i),lambda self,h=h,i=i:self.timeline(h,i))

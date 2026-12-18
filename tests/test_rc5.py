import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import native_events as native,mission


class Trust(unittest.TestCase):
    def exit_case(self,host,case):
        p='other' if case=='parent' else 'p'
        a='new' if case=='agent' else 'a'
        t='old' if case=='stale' else 'ticket'
        if host=='cc':
            pair=dict(session_id=p,task_id=a,tool_use_id='u')
            start=dict(pair,subtype='task_started')
            end=dict(pair,subtype='task_notification',status='failed',summary=t)
            done=dict(end,status='completed')
        elif host=='gemini':
            start=dict(step_update=dict(conversation_id=p,tool_name='invoke_subagent',state='DONE',
                       subagent_info=dict(subagents=[dict(conversation_id=a)])))
            end=dict(event='result',result=dict(conversation_id=a,status='FAILED',response=t))
            done=dict(end,result=dict(end['result'],status='SUCCESS'))
        else:
            def item(tool,**kw):
                return dict(type='item.completed',item=dict(type='collab_tool_call',sender_thread_id=p,
                            status='completed',tool=tool,**kw))
            start=item('spawn_agent',receiver_thread_ids=[a])
            end=item('wait',agents_states={a:dict(status='failed',message=t)})
            done=item('wait',agents_states={a:dict(status='completed',message=t)})
        stream=dict(wait=[start],conflict=[start,done,end],late=[start,end,done],
                    reversed=[end,start],duplicate=[start,end,end],success=[start,done]).get(case,[start,end])
        if case=='mismatch':
            end['tool_use_id']='other'
        raw=''.join(json.dumps(e)+chr(10) for e in stream).encode()
        args=host,dict(agent='a',parent='p',ticket='ticket'),raw
        if case=='ok' and host=='codex':
            with self.assertRaisesRegex(ValueError,'legacy Codex failed'):
                native.confirm_exit(*args)
        elif case=='ok':
            native.confirm_exit(*args)
        else:
            with self.assertRaises(ValueError) as caught:
                native.confirm_exit(*args)
            self.assertNotIn('legacy Codex failed',str(caught.exception))

    def test_cc_mismatch(self):
        self.exit_case('cc','mismatch')

    def test_attest_continuation(self):
        import blind
        plan=dict(learning=dict(host='gemini',project=str(Path.cwd())),execution={},
                  blind=dict(host='gemini',model='gemini-test'))
        for role in ('builder','reviewer','draft'):
            agent='reviewer' if role=='draft' else role
            old=dict(parent='p',agent='a',ticket='T1',role=agent,status='started',round=1)
            state=dict(ticket='T2',retries=1,selected='gemini/gemini-test/default',history=[dict(child=old)])
            event=dict(old,ticket='T2',round=2)
            proof=blind.marker(state,role,'a'*64)
            events=[dict(step_update=dict(conversation_id='p',tool_name='invoke_subagent',state='DONE',
                         subagent_info=dict(subagents=[dict(conversation_id='a',initial_prompt='T1')]))),
                    dict(event='result',result=dict(conversation_id='a',status='SUCCESS',response=proof))]
            with tempfile.TemporaryDirectory() as tmp:
                f=Path(tmp)/'log'
                f.write_text(''.join(json.dumps(e)+chr(10) for e in events))
                self.assertEqual(blind.attest(plan,state,event,[f],role,'a'*64)['marker'],proof)
                for change in (dict(agent='b'),dict(parent='z'),dict(ticket='stale'),dict(round=2),dict(role='other')):
                    wrong=dict(state,history=[dict(child=dict(old,**change))])
                    with self.assertRaises(ValueError):
                        blind.attest(plan,wrong,event,[f],role,'a'*64)

    def continuation(self,i):
        proof='T2/2/builder/'+'a'*64
        prompt=['T1','T2','bad','T1'][i%4]
        result=[proof,'T1/1/builder/'+'a'*64,proof+'x'][i//4]
        events=[dict(step_update=dict(conversation_id='p',tool_name='invoke_subagent',state='DONE',
                     subagent_info=dict(subagents=[dict(conversation_id='b',initial_prompt=prompt)]))),
                dict(event='result',result=dict(conversation_id='b',status='SUCCESS',response=result))]
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'stream'
            f.write_text(''.join(json.dumps(e)+chr(10) for e in events))
            signal=native.observe('gemini','p','b','T2',[f],proof,origin=None if i%4==3 else 'T1')
            self.assertEqual(signal['state']=='reported',i in (0,1))


for host in ('cc','codex','gemini'):
    for case in ('ok','parent','agent','stale','wait','conflict','late','reversed','duplicate','success'):
        setattr(Trust,'test_'+host+'_'+case,lambda self,h=host,c=case:self.exit_case(h,c))
for i in range(12):
    setattr(Trust,'test_continue_'+str(i),lambda self,i=i:self.continuation(i))

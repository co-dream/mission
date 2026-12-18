"""Offline RC4 matrix. Each generated method has one stable scenario ID."""
from pathlib import Path
from unittest.mock import patch
import json,sys,unittest,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import mission,execution,identity,coach,billing,ranking,preferences,compat,blind
import help as guide
import test_prices as tp

HOSTS=('codex','cc','gemini')


class Matrix(unittest.TestCase):
    def marker(self,i):
        role=('builder','reviewer','draft')[i//8]
        proof=role+'/2/'+role+'/'+'a'*64
        bad=['REJECTED '+proof,proof+'0',proof[:-1],proof.replace('/2/','/1/'),
             proof.upper(),proof+'!',proof+' '+proof,'x'+proof][i%8]
        self.assertTrue(identity.matches(proof,proof))
        self.assertFalse(identity.matches(bad,proof))

    def recovery(self,i):
        owner,peer=HOSTS[i//15],HOSTS[i//5%3]
        plan=dict(learning=dict(host=owner),blind=dict(host=peer))
        self.assertEqual(execution.role_host(plan,'builder'),owner)
        for role in ('reviewer','draft'):
            self.assertEqual(execution.role_host(plan,role),peer)
        state=dict(pin='pin',phase='C',builders=['worker'],parent_id='main',bridged=owner!=peer,
                   ticket='code',retries=0)
        event=dict(pin='pin',role='reviewer',round=1,parent='main' if owner==peer else 'bridge',
                   ticket='code',agent='review',evidence='log')
        for status in ('started','interrupted'):
            execution.child(state,dict(event,status=status))
        event['status']='resumed'
        change=[{},dict(agent='other'),dict(parent='other'),dict(round=2),dict(ticket='old')][i%5]
        import native_events
        parent=event['parent']
        if peer=='cc':
            rows=[dict(subtype='init',session_id=parent,tools=[]),
                  dict(subtype='task_started',session_id=parent,task_id='review')]
        elif peer=='codex':
            rows=[dict(type='item.completed',item=dict(type='collab_tool_call',tool='spawn_agent',
                       status='completed',sender_thread_id=parent,receiver_thread_ids=['review']))]
        else:
            rows=[dict(step_update=dict(conversation_id=parent,tool_name='invoke_subagent',state='DONE',
                       subagent_info=dict(subagents=[dict(conversation_id='review',initial_prompt='code')])))]
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'log'
            file.write_text(''.join(json.dumps(row)+chr(10) for row in rows))
            host=execution.role_host(plan,'reviewer')
            signal=native_events.observe(host,parent,'review','code',[file])
            self.assertTrue(signal['started'])
            if host=='cc':
                from context_guard import inspect
                self.assertNotEqual(inspect([file],parent,'review')['decision'],'STOP')
            self.assertFalse(native_events.observe(host,parent,'different','code',[file])['started'])
        if change:
            with self.assertRaises(ValueError):
                execution.child(state,event|change)
        else:
            execution.child(state,event)
            self.assertEqual(state['children']['reviewer']['status'],'resumed')
        self.assertEqual(state['retries'],0)

    def terminal(self,i):
        phase=mission.CLOSED[i//3]
        state=dict(phase=phase,proof={},attempt=dict(status=['RUNNING','INTERRUPTED','FAILED'][i%3]),
                   inherited=0,retries=0)
        self.assertEqual(mission.summary(dict(mode='lite'),state,False)['next_step'],'closed')
        self.assertEqual(execution.recovery(state),'closed')

    def report(self,i):
        data=[dict(cause='typo'),dict(actual={'host':'codex'}),dict(actual=[]),dict(actual='x'),
              dict(verified_model=True),dict(cause=42),dict(actual={'model':'unknown'}),dict(actual=True)][i%8]
        ctx=dict(model='gpt-test',host=('cc','codex')[i//8])
        with self.assertRaises(ValueError):
            coach.validate_report(ctx,data,dict(models=['unknown']))
        coach.validate_report(ctx,{},dict(models=['unknown']))

    def routing(self,i):
        q=tp.Prices()
        q.setUp()
        self.addCleanup(q.doCleanups)
        mode=('off','on-demand','detailed','always')[i%4]
        a=dict(host='codex',model='gpt-test',effort='low',permitted=True,available=True,
               budget_ok=True,quota_ok=True,tools=[],runtime='test')
        b=dict(a,host='cc',model='claude-test')
        history={}
        if i//4==1:
            a['quota_ok']=False
        if i//4==2:
            for candidate,usd in [(a,'5'),(b,'1')]:
                bill=billing.receipt(dict(complete=True,usage=[dict(id='parent',models=[candidate['model']],
                                     kind='reported',usd=usd)]),mode='off')
                history[ranking.worker(candidate)]=[dict(runtime='test',cause='none',outcome='PASS',
                                      seconds=1,cost=json.dumps(bill),retries=0)]*3
        ctx=dict(q.ctx,candidates=[b,a],policy='economy',cross_host=True,cost_display=mode)
        result=ranking.rank(ctx,dict(measured={}),history,{},{} if i//4==3 else q.table)
        self.assertEqual(result['selected'],ranking.worker(a if i<4 else b))
        if i//4==2:
            self.assertEqual(result['cost_basis'],'platform-history')

    def coverage(self,i):
        old=('prior','retired','earlier','bridge')[i//3]
        s=dict(parent_id='p',builders=['b'],reviewers=['r'])
        prior={}
        if i//3==0:s['builders'].append(old)
        if i//3==1:s['reviewers'].append(old)
        if i//3==2:prior={'parents':{old}}
        if i//3==3:s['bridge_id']=old
        rows=[dict(id=k,source_id=k) for k in ('p','b','r')]
        if i%3:
            rows.append(dict(id='previous',source_id=old))
            if i%3==2:rows[-1]['included_in']='p'
        mission.mark_coverage(s,rows,prior,True)
        self.assertEqual(s.get('missing_sources',[]),[] if i%3 else [old])
        self.assertEqual(bool(s.get('partial_cost')),not i%3)

    def replace(self,i):
        plan=dict(learning=dict(host='cc'),limits=dict(parents=1,builders=1,reviewers=2))
        state=dict(phase='C',proof={},children=dict(reviewer=dict(status='failed')),ticket='a',
                   parent_id='p',builders=['b'],reviewers=['r'],retries=0)
        item=mission.fileproof(Path(__file__))
        state.update(exit_proof=item,execution_files=[item])
        valid=i in (0,1)
        if i==1:state['draft']=dict(content=dict(issues=[]))
        if i in (2,3,4,5):state['children']['reviewer']['status']=('started','resumed','interrupted','delivered')[i-2]
        if i==6:plan['limits']['reviewers']=1
        if i==7:state['draft']=dict(content=dict(issues=['unresolved']))
        if i==8:state['phase']='B'
        if i==9:state['children']={}
        args=(plan,state,{},i!=10,'' if i==11 else 'tool failure',{})
        if valid:
            mission.replace_reviewer(*args)
            self.assertNotEqual(blind.marker(state,'reviewer','v'), 'a/1/reviewer/v')
            self.assertEqual(execution.role_ticket(state,'builder'),'a')
            self.assertEqual(state['retries'],0)
        else:
            with self.assertRaises(ValueError):mission.replace_reviewer(*args)

    def interrupted(self,i):
        action=('challenge','host-run','salvage','challenge')[i//4]
        state=dict(phase=('CHALLENGE','B','A','READY')[i//4],inherited=0,retries=i%2,
                   proof={},attempt=dict(action=action,status='RUNNING' if i%4<2 else 'INTERRUPTED'))
        result=mission.summary(dict(mode='full'),state,False)
        self.assertEqual(result.get('next_step'),'wait' if i%4<2 else 'inspect then retry or stop')
        self.assertEqual(result['total'],i%2)

    def learning(self,i):
        ctx=dict(host='codex',category='code',model='gpt-test',effort='low',runtime='test',enable_share=False)
        note=dict(topic='unit',problem='edge',remedy='fix',verdict='worked')
        def fingerprint(c,p):
            return coach.lesson(note,c,p,'task','PASS',coach.iso())[1]
        changes=[dict(host='cc',model='claude-test'),dict(host='gemini',model='gemini-test'),dict(model='gpt-other'),dict(effort='high'),dict(runtime='new'),
                 dict(category='writing'),dict(category='research'),dict(runtime='other'),dict(model='gpt-2'),{}]
        self.assertNotEqual(fingerprint(ctx,'p'),fingerprint(ctx|changes[i],'p' if i<9 else 'another'))

    def fallback(self,i):
        host=HOSTS[i//4]
        def missing(h):raise OSError('unavailable')
        mode,required,expected=[('auto',False,'builtin'),('auto',True,'blocked'),
                                ('strict',False,'blocked'),('builtin',False,'builtin')][i%4]
        self.assertEqual(compat.probe(host,mode,required=required,factory=missing)['status'],expected)
        self.assertEqual(len(compat.references()),17)

    def help(self,i):
        topic=['start','recovery','learning','review','models','cost','evolve','pstack','settings','faq'][i]
        for host in HOSTS:
            self.assertIn('mission help '+topic,guide.render(host,'topics'))
            self.assertTrue(guide.render(host,topic))


SIZES=dict(marker=24,recovery=45,terminal=12,report=16,routing=16,coverage=12,replace=12,
           interrupted=16,learning=10,fallback=12,help=10)
for group,count in SIZES.items():
    for index in range(count):
        setattr(Matrix,f'test_{group}_{index:02}',lambda self,g=group,i=index:getattr(self,g)(i))

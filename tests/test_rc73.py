"""Cross-command error history on disposable RC3 dispatches. No model calls."""
import hashlib,json,sys,unittest
from pathlib import Path
import test_rc24
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import execution,mission

class HistoryCLI(unittest.TestCase):
    def setUp(self):
        q=self.q=test_rc24.Candidate()
        self.addCleanup(q.doCleanups)
        q.setUp()
        sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
        q.plan.update(independent=True,limits=dict(parents=1,builders=1,reviewers=2,source='fixture',unit='IDs'),
                      execution=dict(runner='worker',inputs=dict(spec=sha(q.put('spec','count')))))
        q.plan['learning'].update(dispatch=True,local=True,candidates=[dict(host='codex',model='gpt-test',
            effort='default',tools=['read'],available=True,permitted=True,budget_ok=True,quota_ok=True)])
        q.pin=q.cli('init','--plan',q.put('plan',q.plan)).split()[1]
        q.cli('preflight','--runner','worker')
        self.ticket=t=q.cli('lock').split()[-1]
        self.state=q.gate/'state.json'
        self.event=dict(pin=q.pin,round=1,role='builder',status='started',parent='p',agent='b',ticket=t,evidence='fixture')
        self.child('started')
        artifact=q.put('answer',42)
        self.child('delivered',echo=t,sha256=sha(artifact))
        q.cli('submit','--ticket',t,'--method','fixture','--file',artifact)
        check=dict(pin=q.pin,round=1,version=sha(artifact),actual=dict(x=dict(expected='ok',observed='ok',ok=True)))
        q.cli('verify','--file',q.put('verify',check))
        self.event.update(role='reviewer',agent='a')
        self.child('started')

    def log(self,status):
        def event(tool,signal):
            return dict(type='item.completed',item=dict(type='collab_tool_call',sender_thread_id='p',
                receiver_thread_ids=['a'],status='completed',tool=tool,agents_states={'a':dict(status=signal,message=self.ticket)}))
        p=self.q.root/(status+'.jsonl')
        p.write_text(''.join(json.dumps(row)+'\n' for row in [event('spawn_agent','running'),event('wait',status)]))
        return ['--native-log',p]

    def child(self,status,*args,error=None,**kw):
        return self.q.cli('child','--file',self.q.put('event',dict(self.event,status=status,**kw)),*args,error=error)

    def blocked(self,kind,logs=False):
        self.child('interrupted',*self.log('errored'))
        before=self.state.read_bytes()
        extra=dict(echo=self.ticket,sha256='0'*64) if kind=='delivered' else {}
        self.child(kind,*(self.log('completed') if logs else []),error='Codex errored',**extra)
        self.assertEqual(before,self.state.read_bytes())

    def test_delivery(self):self.blocked('delivered')
    def test_resume(self):self.blocked('resumed')
    def test_partial_delivery(self):self.blocked('delivered',True)
    def test_partial_resume(self):self.blocked('resumed',True)

    def test_control(self):
        self.child('interrupted')
        self.child('resumed')
        self.child('delivered',*self.log('completed'),echo=self.ticket,sha256='0'*64)
        self.assertEqual(mission.load_state(self.state)['children']['reviewer']['status'],'delivered')

    def test_pause_and_stop(self):
        self.child('interrupted',*self.log('errored'))
        for action in ('status','check'):
            self.assertIn('Codex errored (reviewer a)',json.loads(self.q.cli(action))['next_step'])
        self.assertEqual(json.loads(self.q.cli('audit'))['history'][-1]['native']['state'],'errored')
        self.q.cli('pause')
        self.q.cli('resume',error='Codex errored')
        self.q.cli('stop')
        self.assertEqual(mission.load_state(self.state)['phase'],'STOPPED')

    def test_old_pending(self):
        self.child('interrupted',*self.log('errored'))
        state=mission.load_state(self.state)
        old=dict(self.event,status='delivered',echo=self.ticket,sha256='0'*64)
        state['children']['reviewer']=old
        state['history'].append(dict(action='child',child=old))
        for phase,actions in [('C',['review','retry','replace-reviewer']),('READY',['finish']),('CHALLENGE',['challenge'])]:
            state['phase']=phase
            mission.save(self.state,mission.sealed(state))
            before=self.state.read_bytes()
            for action in actions:
                self.q.cli(action,error='Codex errored')
                self.assertEqual(before,self.state.read_bytes())

    def test_failed_close(self):
        self.child('interrupted',*self.log('errored'))
        self.q.cli('blocked')
        self.assertEqual(mission.load_state(self.state)['phase'],'BLOCKED')

class Binding(unittest.TestCase):
    def setUp(self):
        self.plan=dict(learning=dict(host='codex'))
        self.old=dict(pin='v',round=1,ticket='t',agent='a',parent='p',role='reviewer',status='interrupted')
        self.current=dict(self.old)
        self.record=dict(action='child',child=self.old,native=dict(started=True,state='errored'))
        self.state=dict(children=dict(reviewer=self.current),history=[self.record])

    def check(self,blocked):
        reason=execution.codex_error(self.plan,self.state)
        self.assertEqual(bool(reason),blocked)
        if blocked:self.assertIn('Codex errored',reason)

    def mismatch(self,key):
        self.current[key]=2 if key=='round' else 'different'
        self.check(False)

    def neutral(self,value):
        self.record['native']['state']=value
        self.check(False)

    def host(self,h,b):
        self.plan['learning']['host']=h
        if b:self.plan['blind']=dict(host=b)
        self.check((b or h)=='codex')

    def current_status(self,status):
        self.current['status']=status
        self.check(True)

    def test_builder(self):
        self.old['role']=self.current['role']='builder'
        self.state['children']={'builder':self.current}
        self.plan['blind']=dict(host='cc')
        self.check(True)

    def test_non_codex_builder(self):
        self.old['role']=self.current['role']='builder'
        self.state['children']={'builder':self.current}
        self.plan.update(learning=dict(host='cc'),blind=dict(host='codex'))
        self.check(False)

    def test_history_not_last(self):
        self.state['history'].append(dict(action='pause'))
        self.state['history'].append(dict(self.record,native=dict(state='reported')))
        self.check(True)

    def test_other_role(self):
        self.state['children']={'builder':dict(self.current,role='builder')}
        self.check(False)

    def test_no_signal(self):
        self.record.pop('native')
        self.check(False)

    def test_no_history(self):
        self.state.pop('history')
        self.check(False)

    def test_empty_children(self):
        self.state['children']={}
        self.check(False)

    def test_same_ticket_different_agent(self):
        self.old['agent']='old'
        self.state['history'].append(dict(self.record,child=self.current,native=dict(state='reported')))
        self.check(False)

for method,values in [
        ('mismatch','pin round ticket agent parent role'.split()),
        ('neutral','waiting unverified reported incomplete unknown failed'.split()),
        ('current_status','started resumed interrupted delivered failed'.split())]:
    for value in values:
        setattr(Binding,'test_'+method+'_'+value,lambda self,m=method,v=value:getattr(self,m)(v))
for host in ('cc','gemini','codex'):
    for bridge in (None,'cc','gemini','codex'):
        setattr(Binding,f'test_host_{host}_{bridge}',lambda self,h=host,b=bridge:self.host(h,b))

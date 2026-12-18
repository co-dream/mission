"""Offline Codex CLI 0.177.4 boundary, never open a provider."""
import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import execution,mission,native_events as native

P,A,T='parent','reviewer','ticket'
DOC=dict(parent=P,agent=A,ticket=T)
STATES='pending_init running interrupted completed errored shutdown not_found'.split()

def item(tool='wait',status='errored',sender=P,target=A,tool_status='completed',msg='error',kind='completed'):
    states={} if not status else {target:dict(status=status,message=msg)}
    return dict(type='item.'+kind,item=dict(type='collab_tool_call',sender_thread_id=sender,tool=tool,
                status=tool_status,receiver_thread_ids=[target],agents_states=states))

def stream(*events):
    return b''.join(json.dumps(e).encode()+b'\n' for e in events)

START=item('spawn_agent','running')
END=item()

class Exit(unittest.TestCase):
    def reject(self,raw,reason='unconfirmed',**override):
        with self.assertRaisesRegex(ValueError,reason):
            native.confirm_exit('codex',dict(DOC,**override),raw)

    def test_legacy(self):
        self.reject(stream(START,item(status='failed',msg=T)),'legacy Codex failed')

    def test_truncated(self):
        self.reject(stream(START,END)[:-1],'incomplete')

    def test_order(self):
        self.reject(stream(END,START),'unlinked')

    def test_two_starts(self):
        self.reject(stream(START,START,END),'unlinked')

    def test_wrong_parent(self):
        self.reject(stream(START,END),parent='other')

    def test_wrong_child(self):
        self.reject(stream(START,END),agent='other')

    def test_duplicate_key(self):
        self.reject(stream(START,END).replace(b'"errored"',b'"completed","status":"errored"'),'duplicate')

    def test_other_activity(self):
        self.reject(stream(START,END,item(target='other')),'Codex errored')

    def test_late_handoff(self):
        with tempfile.TemporaryDirectory() as root:
            log=Path(root)/'log'
            for extra in ([],[START]):
                log.write_bytes(stream(START,END,*extra,item(status='completed',msg=T)))
                self.assertEqual(native.observe('codex',P,A,T,[log])['state'],'errored')

    def test_empty_wait(self):
        self.reject(stream(START,item(status=None)))

    def test_message_absent(self):
        end=item()
        del end['item']['agents_states'][A]['message']
        self.reject(stream(START,end),'Codex errored')

    def test_incomplete_spawn(self):
        self.reject(stream(item('spawn_agent','running',tool_status='failed'),END),'unlinked')

    def test_mismatched_wait(self):
        self.reject(stream(START,item(target='other')))

    def test_wrong_sender(self):
        self.reject(stream(START,item(sender='other')))

    def test_failed_tool(self):
        self.reject(stream(START,item(tool_status='failed')),'unlinked')

    def test_non_wait(self):
        self.reject(stream(START,item('send_input')),'unlinked')

    def test_double_error(self):
        self.reject(stream(START,END,END),'activity after')

    def test_unrelated_thread(self):
        self.reject(stream(item('spawn_agent','running',sender='other'),END),'unlinked')

    def test_prior_completion(self):
        self.reject(stream(START,item(status='completed'),END),'activity after')

    def status(self,state):
        raw=stream(START,item(status=state,msg=T))
        self.reject(raw,'Codex errored' if state=='errored' else 'unconfirmed')
        with tempfile.TemporaryDirectory() as root:
            file=Path(root)/'log'
            file.write_bytes(raw)
            signal=native.observe('codex',P,A,T,[file])
            self.assertEqual(signal['state'],dict(errored='errored',completed='reported').get(state,'unverified'))

    def message(self,msg):
        self.reject(stream(START,item(msg=msg)),'Codex errored')

    def late(self,kind,tool):
        self.reject(stream(START,END,item(tool,'running',kind=kind)),'activity after')

class Seats(unittest.TestCase):
    def setUp(self):
        self.plan=dict(learning=dict(host='codex'),limits=dict(parents=1,builders=1,reviewers=2))
        self.state=dict(pin='pin',phase='C',parent_id=P,builders=['b'],reviewers=[A],retries=0,
                        ticket=T,review_ticket='new',proof={},children={})
        self.event=dict(DOC,pin='pin',ticket='new',round=1,role='reviewer',status='started',evidence='ref',agent='new-seat')

    def history(self,field,host,bridge):
        s=self.state
        s.pop('review_ticket')
        if field in ('failed_reviewer','exit_proof_history'):
            s['history']=[{field.split('_history')[0]:dict(agent=A)}]
        else:s[field]='saved'
        self.plan['learning']['host']=host
        if bridge:self.plan['blind']=dict(host=bridge)
        if (bridge or host)=='codex':
            with self.assertRaisesRegex(ValueError,'legacy Codex exit'):
                mission.check_roles(self.plan,s,{})
        else:self.assertEqual(mission.check_roles(self.plan,s,{})['reviewers'],{A})

    def test_locked_exit(self):
        s=self.state
        s.pop('review_ticket')
        proof=mission.fileproof(Path(__file__))
        s.update(exit_proof=proof,execution_files=[proof],children=dict(reviewer=dict(status='failed')))
        before=json.dumps(s)
        with self.assertRaisesRegex(ValueError,'legacy Codex exit'):
            mission.replace_reviewer(self.plan,s,{},True,'lost',{})
        self.assertEqual(before,json.dumps(s))

    def test_repeat(self):
        with self.assertRaisesRegex(ValueError,'missing verified exit'):
            mission.replace_reviewer(self.plan,self.state,{},True,'again',{})

    def test_late_delivery(self):
        execution.child(self.state,self.event)
        late=dict(self.event,agent=A,status='delivered',echo='new',sha256='0'*64)
        with self.assertRaisesRegex(ValueError,'resume original'):
            execution.child(self.state,late)

    def invalid(self,field,value):
        with self.assertRaises(ValueError):
            execution.child(self.state,dict(self.event,**{field:value}))
        self.assertFalse(self.state['children'])

def case(cls,name,method,*args):
    setattr(cls,'test_'+name,lambda self:method(self,*args))

for state in STATES+['unknown','cancelled','ERROR']:
    case(Exit,'state_'+state,Exit.status,state)
for i,msg in enumerate([None,'','old','ticket/1/reviewer','quota','error\nticket',' shutdown ']):
    case(Exit,'message_'+str(i),Exit.message,msg)
for kind in ('started','updated','completed'):
    for tool in ('wait','spawn_agent','send_input','resume_agent'):
        case(Exit,'late_'+kind+'_'+tool,Exit.late,kind,tool)
for field in ('exit_proof','review_ticket','failed_reviewer','exit_proof_history'):
    for h,b in [('codex',None),('cc','codex'),('codex','cc'),('gemini',None),('codex','gemini')]:
        case(Seats,field+'_'+h+'_'+str(b),Seats.history,field,h,b)
for k,values in dict(ticket=[T,'other'],pin=['old'],round=[0,2,True],parent=['other'],
                     agent=[A,'b',P],status=['resumed','delivered','failed'],role=['builder']).items():
    for i,v in enumerate(values):case(Seats,'invalid_'+k+str(i),Seats.invalid,k,v)

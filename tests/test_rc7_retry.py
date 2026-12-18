"""Recovery must never use changed evidence as a passing receipt."""
import os,unittest
from pathlib import Path
from unittest.mock import patch
import test_challenge as tc
import test_rc24 as host
import mission,execution,challenge


class Retry(unittest.TestCase):
    def checkpoint(self,q,action,args):
        save=mission.save
        def interrupt(path,s):
            if s['attempt']['status']!='RUNNING':
                raise KeyboardInterrupt
            save(path,s)
        with patch('mission.save',interrupt),self.assertRaises(KeyboardInterrupt):
            q.call(action,*args)
        self.path=q.task/'state.json'
        self.state=mission.load_state(self.path)
        self.assertIn('pending',self.state)

    def setup_case(self,i):
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        if i<14:
            q.plan['max_retries']=int(i!=3)
            q.start()
            self.checkpoint(q,'challenge',q.evidence(1,1))
        else:
            h=host.Candidate()
            self.addCleanup(h.doCleanups)
            h.setUp()
            h.plan['max_retries']=int(i!=15)
            env=patch.dict(os.environ,h.env)
            env.start()
            self.addCleanup(env.stop)
            self.addCleanup(os.chdir,Path.cwd())
            os.chdir(h.root)
            cli=h.cli
            def intercept(action,*args,**kw):
                if action=='host-run':
                    q.task=h.gate
                    q.auth=['--pin',h.pin]
                    self.checkpoint(q,action,args)
                    raise StopIteration
                return cli(action,*args,**kw)
            with patch.object(h,'cli',intercept),self.assertRaises(StopIteration):
                h.driver('NaN')
        return q

    def recovery(self,i):
        q=self.setup_case(i)
        s=self.state
        pending=s['pending']
        if i in (4,16):pending['id']='wrong'
        if i in (5,17):pending['event']['round']=5
        if i==6:pending['result']['version']='old'
        if i==7:pending['result']['pin']='old'
        if i==8:pending['result']['review']='old'
        if i==9:pending['result']['driver']='old'
        if i in (10,18):Path(s['execution_files'][-1]['file']).write_bytes(b'changed')
        if i==11:pending['result']['ok']=False
        if i==19:pending['result']['observed']='other.json'
        if i==20:pending['result']['case']='other'
        if i==21:pending['result']['ok']=True
        if i==22:Path(s['execution_files'][-2]['file']).write_bytes(b'changed')
        mission.save(self.path,mission.sealed(s))
        before=self.path.read_bytes()
        key={1:'verify',2:'review'}.get(i,'submit')
        Path(s['proof'][key]['file']).write_bytes(b'changed')
        args=('retry','--reason','changed','--method','new')
        with patch.object(execution,'run_driver') as run:
            with self.assertRaises(ValueError):q.call('finish')
            if i in (0,1,2,14):
                q.call(*args)
                after=mission.load_state(self.path)
                self.assertEqual((after['phase'],after['retries']),('A',1))
                self.assertNotIn('pending',after)
                self.assertFalse(after['proof'])
                last=after['history'][-1]
                self.assertEqual(last['discarded'],pending)
                self.assertEqual(last['prior_attempt']['status'],'INTERRUPTED')
                self.assertIn('changed',last['drift'])
                with self.assertRaises(ValueError):q.call(*args)
            else:
                if i==12:args=('retry','--reason','changed')
                if i==13:
                    with patch('mission.save',side_effect=OSError('disk full')),self.assertRaises(OSError):
                        q.call(*args)
                else:
                    with self.assertRaises(ValueError):q.call(*args)
                self.assertEqual(self.path.read_bytes(),before)
            run.assert_not_called()

    def test_gemini_interrupted(self):
        import json,blind,native_events
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        plan=dict(learning=dict(host='gemini',project=str(Path.cwd())),execution={})
        old=dict(parent='p',agent='a',ticket='T1',role='builder',status='started',round=1)
        cur=dict(old,pin='pin',round=2,ticket='T2',status='interrupted',evidence='log')
        state=dict(ticket='T2',pin='pin',phase='A',children=dict(builder=cur),retries=1,
                   selected='gemini/gemini-test/default',history=[dict(child=old)])
        launch=dict(step_update=dict(conversation_id='p',tool_name='invoke_subagent',state='DONE',
                    subagent_info=dict(subagents=[dict(conversation_id='a',initial_prompt='T1')])))
        f=q.base/'log'
        f.write_text(json.dumps(launch)+'\n')
        self.assertFalse(native_events.observe('gemini','p','a','T2',[f])['started'])
        doc=dict(cur,status='delivered',sha256='b'*64,echo='T2')
        proof=blind.marker(state,'builder',doc['sha256'])
        for value in ['T1/1/builder/'+'b'*64,proof]:
            result=dict(event='result',result=dict(conversation_id='a',status='SUCCESS',response=value))
            f.write_text(json.dumps(launch)+'\n'+json.dumps(result)+'\n')
            if value!=proof:
                with self.assertRaises(ValueError):blind.attest(plan,state,doc,[f],'builder',doc['sha256'])
            else:
                self.assertEqual(blind.attest(plan,state,doc,[f],'builder',doc['sha256'])['marker'],proof)
                execution.child(state,doc)
                self.assertEqual(state['children']['builder']['status'],'delivered')

    def test_public_driver(self):
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        for runner in ('worker','host'):
            cfg=dict(runner=runner,inputs={'public.py':q.spec['sha256'],'main.py':'0'*64})
            if runner=='host':cfg['host']=dict(entry='main.py')
            with self.assertRaises(ValueError):
                challenge.prepare(dict(q.plan,risk='R3',execution=cfg))
            cfg['inputs']['public.py']='1'*64
            challenge.prepare(dict(q.plan,risk='R3',execution=cfg))

for i in range(23):
    setattr(Retry,'test_recovery_'+str(i),lambda self,i=i:self.recovery(i))

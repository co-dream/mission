"""Direct review limits, normalized UUID roles and frozen Codex exits."""
import json,unittest
from pathlib import Path
import test_challenge as tc
import mission,native_events

U='745a902b-5d35-456a-b37e-ed51e71a5097'
class Trust(unittest.TestCase):
    def start(self,limit,**extra):
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        q.plan.update(independent=True,limits=dict(parents=1,builders=1,reviewers=limit,
                      source='approved',unit='id'),**extra)
        q.start()
        return q

    def seats(self,i):
        pair=i%6
        limit=2 if pair==2 else 1
        q=self.start(limit)
        first=U if pair==4 else 'peerA'
        q.call('challenge',*q.evidence(1,1,first))
        n=2
        if i>=6:
            self.assertEqual(q.call('finish'),'PASS')
            path=q.task/'state.json'
            s=mission.load_state(path)
            if i>=12:
                for e in s['history']:
                    e.pop('direct_reviewer',None)
                mission.save(path,mission.sealed(s))
            raw=path.read_bytes()
            q=self.start(limit,previous=dict(dir=str(q.task),pin=q.pin,version=s['proof']['submit']['sha256']))
            self.assertEqual(raw,path.read_bytes())
            n=1
        else:
            q.call('retry','--reason','changed','--method','probe')
        name=['peerB','peerA','peerB',' peerA ',U.upper(),'peerC'][pair]
        if pair in (0,5):
            with self.assertRaisesRegex(ValueError,'reviewers limit'):
                q.evidence(n,1,name)
            s=mission.load_state(q.task/'state.json')
            self.assertEqual(s['phase'],'C')
            self.assertNotIn('review',s['proof'])
        else:
            q.call('challenge',*q.evidence(n,1,name))
            self.assertEqual(q.call('finish'),'PASS')

    def identity(self,i):
        key=['parents','builders','reviewers'][i%3]
        original=[U,U.upper(),'opaque-A','opaque-A'][i//3]
        other=[U.upper(),U,'opaque-a','opaque-A'][i//3]
        plan=dict(limits=dict(parents=1,builders=1,reviewers=1))
        def check():
            return mission.check_roles(plan,dict(reviewers=[other]),{key:{original}})
        if (i//3==2)==(key=='reviewers'):
            with self.assertRaises(ValueError):check()
        else:
            self.assertEqual(len(check()['reviewers']),1)

    def test_native(self):
        import execution
        s=dict(pin='pin',phase='C',ticket='t',review_ticket='t',retries=0,builders=['b'],reviewers=[U])
        e=dict(role='reviewer',pin='pin',status='started',ticket='t',round=1,
               agent=U.upper(),parent='p',evidence='log')
        for change in ({},dict(reviewers=[],builders=[U]),dict(reviewers=[],parent_id=U)):
            with self.assertRaises(ValueError):
                execution.child(dict(s,**change),dict(e,parent=change.get('parent_id','p')))

    def test_cost(self):
        s=dict(history=[dict(action='review',direct_reviewer='local')])
        mission.mark_coverage(s,[],dict(direct={'old'}),True)
        self.assertNotIn('missing_sources',s)

    def test_old_missing(self):
        q=self.start(1)
        q.call('challenge',*q.evidence(1,1,'peerA'))
        q.call('retry','--reason','changed','--method','probe')
        path=q.task/'state.json'
        s=mission.load_state(path)
        for e in s['history']:e.pop('direct_reviewer',None)
        mission.save(path,mission.sealed(s))
        q.put('r1',dict(independent=True,reviewer='peerB'))
        with self.assertRaises(ValueError):q.evidence(2,1,'peerB')

    def timeline(self,i):
        def ev(sender,tool,targets,states,kind='completed'):
            return dict(type='item.'+kind,item=dict(type='collab_tool_call',sender_thread_id=sender,
                status='completed' if kind=='completed' else 'in_progress',tool=tool,
                receiver_thread_ids=targets,agents_states=states))
        sender,target,states=[(U,'third',{}),('other',U,{}),('other','third',{U:{}}),
                              ('other','third',{}),(U.upper(),'other',{})][i//3]
        events=[ev('p','spawn_agent',[U],{}),ev('p','wait',[U],{U:dict(status='failed',message='t')}),
                ev(sender,'wait',[target],states,['started','updated','completed'][i%3])]
        args='codex',dict(parent='p',agent=U,ticket='t'),b''.join(json.dumps(e).encode()+b'\n' for e in events)
        if i//3==3:
            with self.assertRaisesRegex(ValueError,'legacy Codex failed'):
                native_events.confirm_exit(*args)
        else:
            with self.assertRaisesRegex(ValueError,'activity after'):native_events.confirm_exit(*args)

for name,count in [('seats',18),('identity',12),('timeline',15)]:
    for i in range(count):
        setattr(Trust,'test_'+name+'_'+str(i),lambda self,n=name,i=i:getattr(self,n)(i))

"""Migration fixtures for 2.4 RC7.1. Never start a provider."""
import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
import test_rc24 as fixture
from unittest.mock import patch
import test_challenge as tc
import mission


class Finish(unittest.TestCase):
    def ready(self,prior=None,limit=1):
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        q.plan.update(independent=True,limits=dict(parents=1,builders=1,reviewers=limit,unit='id',source='fixture'))
        if prior:
            s=mission.load_state(prior.task/'state.json')
            q.plan.update(previous=dict(dir=str(prior.task),pin=prior.pin,version=s['proof']['submit']['sha256']))
        q.start()
        return q

    def legacy(self,i):
        prior=None
        if i in (3,4):
            prior=self.ready()
            prior.call('challenge',*prior.evidence(1,1,'first'))
            self.assertEqual(prior.call('finish'),'PASS')
        q=self.ready(prior,2 if i==5 else 1)
        if not prior:
            q.call('challenge',*q.evidence(1,1,'first'))
            q.call('retry','--reason','changed','--method','probe')
        # Model the earlier writer accepting an extra seat. No patch during finish.
        with patch.object(mission,'check_roles'):
            args=q.evidence(1 if prior else 2,1,'second' if i in (0,3,5) else 'first')
        q.call('challenge',*args)
        path=q.task/'state.json'
        s=mission.load_state(path)
        for e in s['history']:
            e.pop('direct_reviewer',None)
        if i==2:q.put('r1',dict(independent=True,reviewer='first'))
        if i==6:s['builders']=['first']
        if i==7:s['parent_id']='first'
        if i==8:s['reviewers']=['native']
        mission.save(path,mission.sealed(s))
        before=path.read_bytes()
        if i in (1,4,5):
            self.assertEqual(q.call('finish'),'PASS')
        else:
            reason={2:'unverified prior reviewer',6:'past builder',7:'past parent'}.get(i,'reviewers limit')
            with self.assertRaisesRegex(ValueError,reason):q.call('finish')
            self.assertEqual(before,path.read_bytes())

for i in range(9):
    setattr(Finish,'test_legacy_'+str(i),lambda self,i=i:self.legacy(i))


class Dispatch(unittest.TestCase):
    def route(self,host,builders,legacy=False):
        q=fixture.Candidate()
        self.addCleanup(q.doCleanups)
        q.setUp()
        q.put(host+'.json',dict(mode='hybrid',cost_display='on-demand'))
        models=dict(cc='claude-test',codex='gpt-test',gemini='gemini-test')
        def candidate(h):
            return dict(host=h,model=models[h],effort='default',tools=['read'],available=True,
                        permitted=True,budget_ok=True,quota_ok=True)
        ctx=q.plan['learning']
        ctx.update(host=host,model=models[host],cross_host=True,hybrid_approved=True,dispatch=True,
                   local=True,candidates=[candidate(h) for h in builders])
        q.plan.update(limits=dict(parents=2,builders=1,reviewers=0,source='fixture',unit='id'),
                      execution=dict(runner='worker',inputs=dict(spec=mission.digest(q.put('spec',42).read_bytes()))))
        denied=host=='cc' and any(h!='cc' for h in builders)
        if denied and not legacy:
            q.cli('init','--plan',q.put('in',q.plan),error='same-host Claude builder')
            self.assertFalse(q.gate.exists())
            return
        if legacy:ctx['candidates']=[candidate(host)]
        q.pin=q.cli('init','--plan',q.put('in',q.plan)).split()[1]
        if legacy:
            # Reconstruct a pre-fix pin, without a state or issued ticket.
            path=q.gate/'plan.json'
            old=mission.read(path)
            old['learning']['candidates']=[candidate(h) for h in builders]
            mission.save(path,old)
            q.pin=mission.digest(path.read_bytes())
        q.cli('preflight','--runner','worker')
        if legacy:
            self.assertNotIn('DISPATCH',q.cli('lock',error='same-host Claude builder'))
            self.assertFalse((q.gate/'state.json').exists())
        else:
            self.assertIn('DISPATCH '+host+'/',q.cli('lock'))
            self.assertEqual(bool(mission.read(q.gate/'plan.json').get('native_receipts')),host=='cc')

    def test_cc(self):self.route('cc',['cc'])
    def test_codex(self):self.route('codex',['codex'])
    def test_other(self):self.route('cc',['codex'])
    def test_gemini(self):self.route('cc',['gemini'])
    def test_mixed(self):self.route('cc',['cc','gemini'])
    def test_legacy_lock(self):self.route('cc',['codex'],True)

    def retry(self,escalate):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            local='cc/claude-test/default'
            foreign='codex/gpt-test/default'
            mission.save(root/'advice.json',dict(routing=dict(ranked=[dict(worker=foreign)])))
            options=[dict(host=h,model=m,effort=e,tier=i) for i,(h,m,e) in
                     enumerate(w.split('/') for w in (local,foreign))]
            ctx=dict(routing_mode='hybrid',escalate=True,candidates=options)
            plan=dict(protocol='2.4',learning=ctx,native_receipts=1,max_retries=1)
            state=dict(phase='A',ticket='old',retries=0,children={},proof={},inherited=0,
                       failed={},selected=local if escalate else foreign)
            args=SimpleNamespace(action='retry',reason='quality: x' if escalate else 'x',method='new')
            with self.assertRaisesRegex(ValueError,'same-host Claude builder'):
                mission.repair(plan,state,args,{},root,{},True,False)
            self.assertEqual(state['ticket'],'old')
            self.assertEqual(state['retries'],0)

    def test_retry(self):self.retry(False)
    def test_tier(self):self.retry(True)

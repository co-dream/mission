"""Candidate regression tests run under isolated profiles, without providers."""
import json,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import test_rc24 as rc,test_prices as tp
import mission,execution,native_events,identity,ranking


class RC4(unittest.TestCase):
    def gate(self,lock=True):
        q=rc.Candidate()
        q.setUp()
        self.addCleanup(q.doCleanups)
        q.pin=q.cli('init','--plan',q.put('plan',q.plan)).split()[1]
        if lock:q.cli('lock')
        return q

    def test_marker(self):
        q=self.gate(False)
        for role in ('builder','draft','reviewer'):
            proof='token/1/'+role+'/'+'a'*64
            for bad in ['REJECTED '+proof,proof+'0','x'+proof,proof+' no',proof+proof,proof+'!',proof+'?','FAIL: '+proof]:
                with self.subTest(bad=bad):
                    log=q.root/'cc'
                    rows=[dict(session_id='p',task_id='r',subtype='task_started'),
                          dict(session_id='p',task_id='r',subtype='task_notification',status='completed',summary=bad)]
                    log.write_text(''.join(json.dumps(row)+chr(10) for row in rows))
                    self.assertNotEqual(native_events.observe('cc','p','r','token',[log],proof,project=q.root,model='claude-test')['state'],'reported')

    def test_stop(self):
        q=self.gate()
        q.cli('stop')
        q.cli('sync','--report',q.put('new',{}),error='BLOCKED')
        self.assertFalse((q.gate/'cost.json').exists())

    def test_invalid(self):
        for action in ('blocked','fail'):
            for bad in [dict(usage=[dict(id='parent',models=['gpt-test'],kind='reported',usd='2,30')]),dict(cause='typo'),dict(actual=dict(host='codex'))]:
                with self.subTest(action=action,bad=bad):
                    q=self.gate()
                    f=q.gate/'state.json'
                    before=f.read_bytes()
                    q.cli(action,'--report',q.put('bad',bad),error='BLOCKED')
                    self.assertEqual(f.read_bytes(),before)
                    q.cli(action,'--report',q.put('ok',{}))

    def test_lock(self):
        q=self.gate(False)
        (q.gate/'.locking').touch()
        q.cli('lock')
        self.assertEqual(json.loads(q.cli('check'))['phase'],'A')

    def test_route(self):
        q=tp.Prices()
        q.setUp()
        self.addCleanup(q.doCleanups)
        a=dict(host='codex',model='gpt-test',effort='low',permitted=True,available=True,budget_ok=True,quota_ok=True,tools=[])
        b=dict(a,host='cc',model='claude-test')
        for mode in ('off','on-demand','always','detailed'):
            ctx=dict(q.ctx,candidates=[b,a],policy='economy',cross_host=True,cost_display=mode)
            self.assertEqual(ranking.rank(ctx,dict(measured={}),{},{},q.table)['selected'],'codex/gpt-test/low')

    def test_terminal(self):
        plan=dict(mode='lite')
        for phase in mission.CLOSED:
            s=dict(inherited=0,retries=0,phase=phase,proof={},attempt=dict(status='INTERRUPTED'))
            self.assertEqual(mission.summary(plan,s,False)['next_step'],'closed')

    def test_salvage(self):
        s=dict(phase='A',children=dict(builder=dict(status='failed')),runner='host',salvage_used=True)
        with self.assertRaisesRegex(ValueError,'already assessed'):
            execution.salvage(dict(execution=dict(host=dict(salvage=['x.py']))),s,None,None)

    def test_timeout(self):
        import time,subprocess
        # A child keeps inherited standard handles after its parent times out.
        cmd=[sys.executable,'-B','-c',"import subprocess,sys,time;subprocess.Popen([sys.executable,'-B','-c','import time;time.sleep(3)']);time.sleep(5)"]
        t=time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            execution.run_driver(cmd,Path.cwd(),dict(__import__('os').environ),.6)
        self.assertLess(time.monotonic()-t,2.5)

    def test_release_lock_after_exit(self):
        import subprocess
        q=self.gate(False)
        code='''import os,sys
sys.path.insert(0,sys.argv.pop(1))
import mission
mission.lock_task=lambda *args:os._exit(17)
mission.main()'''
        r=subprocess.run([sys.executable,'-B','-c',code,str(rc.CLI.parent),'lock',q.gate,'--pin',q.pin],
                         cwd=q.root,env=q.env,timeout=10)
        self.assertEqual(r.returncode,17)
        self.assertFalse((q.gate/'state.json').exists())
        q.cli('lock')
        self.assertEqual(json.loads(q.cli('status'))['phase'],'A')

    def test_real_salvage_interruption(self):
        import subprocess
        q=rc.Candidate()
        q.setUp()
        self.addCleanup(q.doCleanups)
        src=q.root/'driver.py'
        src.write_text('print(42)')
        spec=dict(approved=True,authorization='isolated',entry='driver.py',tests=['x'],case='x',
                  timeout=3,salvage=['answer.py'])
        q.plan.update(max_retries=1,execution=dict(runner='host',inputs={'driver.py':mission.digest(src.read_bytes())},host=spec),
                      limits=dict(parents=1,builders=1,reviewers=0,source='test',unit='fixture'),
                      contracts=dict(x=dict(kind='tests',target=1,env='local')))
        q.plan['learning'].update(dispatch=True,candidates=[dict(host='codex',model='gpt-test',
            effort='default',tools=[],available=True,permitted=True,quota_ok=True,budget_ok=True)])
        q.pin=q.cli('init','--plan',q.put('plan',q.plan)).split()[1]
        q.cli('preflight','--runner','host')
        def failed(ticket,n):
            for status in ('started','failed'):
                doc=dict(pin=q.pin,round=n,role='builder',status=status,parent='p',agent='a',ticket=ticket,evidence='fixture')
                q.cli('child','--file',q.put('event',doc))
        failed(q.cli('lock').split()[-1],1)
        (q.root/'answer.py').write_text('pass')
        version=json.loads(q.cli('salvage'))['sha256']
        code='''import os,sys
sys.path.insert(0,sys.argv.pop(1))
import mission
save=mission.save
def interrupt(path,value):
    save(path,value)
    if value.get('attempt',{}).get('status')=='RUNNING':
        os._exit(18)
mission.save=interrupt
mission.main()'''
        r=subprocess.run([sys.executable,'-B','-c',code,str(rc.CLI.parent),'salvage',q.gate,
                          '--pin',q.pin,'--reviewed',version],cwd=q.root,env=q.env,timeout=10)
        self.assertEqual(r.returncode,18)
        self.assertEqual(json.loads(q.cli('check'))['attempt']['status'],'INTERRUPTED')
        ticket=q.cli('retry','--method','retry','--reason','interruption').splitlines()[0].split()[-1]
        failed(ticket,2)
        q.cli('salvage',error='already assessed')

    def test_default_off(self):
        q=self.gate()
        q.cli('blocked')
        for name in ('prices.json','cost.json'):
            self.assertFalse((q.gate/name).exists())
        self.assertTrue((q.root/'learning/mission.db').exists())

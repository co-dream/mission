"""Offline CLI scenarios for the two RC1 review findings."""
import hashlib,json,os,sqlite3,subprocess,sys,tempfile,unittest
from contextlib import closing
from pathlib import Path

CLI=Path(__file__).resolve().parents[1]/'core/scripts/mission.py'


class Candidate(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.gate=self.root/'gate'
        self.env=dict(os.environ,MISSION_HOME=tmp.name,PYTHONUTF8='1')
        self.pin=None
        ctx=dict(host='codex',project=str(self.root),model='gpt-test',runtime='fixture',
                 effort='default',category='code',topics=[],public_data=False)
        self.plan=dict(learning=ctx,mode='lite',agreement='fixture',approved=True,reply='yes',
                       owner='owner',independent=False,scope='local',cases={'x':'ok'})

    def put(self,name,obj):
        path=self.root/name
        path.write_text(json.dumps(obj))
        return path

    def cli(self,action,*args,error=None):
        cmd=[sys.executable,'-X','utf8','-B',CLI,action,self.gate,*args]
        if self.pin:
            cmd+=['--pin',self.pin]
        r=subprocess.run(cmd,cwd=self.root,env=self.env,capture_output=True,encoding='utf8')
        self.assertEqual(r.returncode,int(bool(error)),r.stderr)
        self.stderr=r.stderr
        if error:
            self.assertIn(error,r.stderr)
        return r.stdout.strip()

    def driver(self,number,salvage=False):
        src=self.root/'driver.py'
        src.write_text("print('"+'{"x":{"ok":true,"extra":['+number+']}}'+"')")
        inputs={'driver.py':hashlib.sha256(src.read_bytes()).hexdigest()}
        host=dict(approved=True,authorization='fixture',entry='driver.py',tests=['x'],case='x',
                  timeout=5,salvage=['answer.py'])
        self.plan.update(execution=dict(runner='host',inputs=inputs,host=host),
                         limits=dict(parents=1,builders=1,reviewers=0,source='test',unit='offline'),
                         contracts=dict(x=dict(kind='tests',target=1,env='local')))
        self.plan['learning'].update(dispatch=True,candidates=[dict(host='codex',model='gpt-test',
            effort='default',tools=['read'],available=True,permitted=True,budget_ok=True,quota_ok=True)])
        self.pin=self.cli('init','--plan',self.put('plan',self.plan)).split()[1]
        self.cli('preflight','--runner','host')
        ticket=self.cli('lock').split()[-1]
        event=dict(pin=self.pin,round=1,role='builder',status='started',parent='p',agent='a',
                   ticket=ticket,evidence='fixture')
        self.cli('child','--file',self.put('start',event))
        if salvage:
            self.cli('child','--file',self.put('failed',dict(event,status='failed')))
            (self.root/'answer.py').write_text('pass')
            version=json.loads(self.cli('salvage'))['sha256']
            self.cli('salvage','--reviewed',version)
            key='salvage'
            self.cli('salvage','--reviewed',version,error='already assessed')
        else:
            file=self.put('artifact',{'answer.py':'pass'})
            version=hashlib.sha256(file.read_bytes()).hexdigest()
            event.update(status='delivered',sha256=version,echo=ticket)
            self.cli('child','--file',self.put('delivery',event))
            self.cli('submit','--file',file,'--ticket',ticket,'--method','test')
            self.cli('host-run','--reviewed',version,error='host suite failed')
            self.cli('host-run','--reviewed',version,error='already attempted')
            key='host_result'
        summary=json.loads(self.cli('check'))
        self.assertEqual(summary['phase'],'A' if salvage else 'B')
        item=summary[key]
        self.assertFalse(item['ok'])
        self.assertEqual(item['counts'],dict(passed=0,skipped=0,failed=1))
        saved=json.loads((self.gate/item['observed'].replace('.json','-results.json')).read_bytes())
        self.assertIsNone(saved['tests'])
        self.assertEqual(saved['error'],'invalid driver output')
        self.assertEqual(len(list(self.gate.glob('*-results.json'))),1)

    def test_nan(self):
        self.driver('NaN')

    def test_infinity(self):
        self.driver('Infinity')

    def test_overflow_salvage(self):
        self.driver('1e999',True)

    def test_negative_infinity_salvage(self):
        self.driver('-Infinity',True)

    def test_receipt(self):
        self.plan['cost_display']='on-demand'
        self.pin=self.cli('init','--plan',self.put('plan',self.plan)).split()[1]
        self.cli('lock')
        version=self.cli('submit','--method','test','--file',self.put('artifact',42)).split()[1]
        ref=dict(pin=self.pin,version=version,round=1)
        checks=dict(ref,actual=dict(x=dict(expected='ok',observed='ok',ok=True)))
        v=self.cli('verify','--file',self.put('checks',checks)).split()[1]
        review=dict(ref,verification=v,reviewer='owner',independent=False,verdict='PASS',
                    unresolved=[],reproduction='42',rechecked=dict(x='ok'))
        self.cli('review','--file',self.put('review',review))
        note=dict(topic='runtime-check',problem='read/write mismatch',remedy='retry',verdict='worked')
        usage=dict(id='parent',models=['gpt-test'],usd='2.30',kind='reported')
        data=dict(usage=[usage],complete=True,lessons=[note,dict(note,problem='valid')])
        report=self.put('report',data)
        self.cli('finish','--report',report)
        self.assertEqual(json.loads(self.cli('check'))['phase'],'PASS')
        cost=self.gate/'cost.json'
        self.assertTrue(cost.is_file())
        before=cost.read_bytes()
        self.assertEqual(json.loads(before)['usd'],'2.30')
        self.cli('sync','--report',report)
        self.assertIn('LESSON SKIPPED',self.stderr)
        self.assertNotIn(note['problem'],self.stderr)
        usage['usd']='999'
        self.cli('sync','--report',self.put('other',data),error='use original report')
        self.assertEqual(cost.read_bytes(),before)
        with closing(sqlite3.connect(self.root/'learning/mission.db')) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM runs').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT problem FROM lessons').fetchall(),[('valid',)])

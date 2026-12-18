"""Offline RC2 review regressions, synthetic identities only."""
import json,hashlib,sqlite3,unittest,sys,subprocess
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from contextlib import closing
from pathlib import Path
import test_challenge as tc, test_handback as th, test_rc24 as tr, test_prices as tp
import mission,coach,prices,execution


class Release(unittest.TestCase):
    def fixture(self,cls,**kw):
        q=cls()
        self.addCleanup(q.doCleanups)
        vars(q).update(kw)
        q.setUp()
        return q

    def test_peer(self):
        q=self.fixture(th.Handback,independent=True)
        q.test_acknowledge()
        def put(n,data):
            (q.root/n).write_text(json.dumps(data))
            return n
        ref=dict(pin=q.pin,round=1,version=mission.digest(b'answer'))
        v=q.cli('verify','--file',put('v',dict(ref,actual=dict(x=dict(ok=True,expected='42',observed='42'))))).split()[1]
        peer='fedcba12'
        start=dict(json.loads((q.root/'event').read_bytes()),role='reviewer',agent=peer)
        q.cli('child','--file',put('start',start))
        review=dict(ref,verification=v,reviewer=peer,independent=True,verdict='PASS',unresolved=[],
                    reproduction='42',rechecked=dict(x='ok'))
        put('review',review)
        sha=mission.digest((q.root/'review').read_bytes())
        put('done',dict(start,status='delivered',sha256=sha,echo=q.ticket))
        marker=q.ticket+'/1/reviewer/'+sha
        path=q.native.with_name('agent-'+peer+'.jsonl')
        def send(body,model='claude-peer',bad=True):
            msg=q.stream[2]['message']
            msg['model']=model
            msg['content'][0]['input']['message']=body
            q.stream[3]['summary']=q.ticket if bad else 'see handback'
            for target,rows in [(q.log,q.stream[:4]),(path,q.child)]:
                target.write_text(''.join(json.dumps(r).replace('abcdef12',peer)+'\n' for r in rows))
            q.cli('child','--file','done','--native-log',q.log,bad=bad)
        q.cli('child','--file','done',bad=True)
        for bad in [q.ticket,marker+'x',marker.replace('reviewer','builder'),marker.replace('/1/','/2/'),
                    marker.replace(sha,'0'*64),'x'+marker,marker.upper(),marker+'!',marker.replace(q.ticket,'other'),marker.replace('reviewer','owner')]:
            with self.subTest(body=bad):send(bad)
        send(marker,'claude-test')
        send(marker,bad=False)
        q.cli('review','--file','review')
        parent=q.native.parents[1].with_suffix('.jsonl')
        parent.write_text(json.dumps(dict(type='assistant',message=dict(model='claude-test',
                          content=[dict(type='text',text='ok')])))+'\n')
        report=put('report',dict(usage=[dict(id=k,source_id=v,models=['unknown']) for k,v in
                   [('parent','parent'),('worker','abcdef12'),('review',peer)]]))
        raw=path.read_bytes()
        path.write_bytes(raw.replace(sha.encode(),b'0'*64))
        q.cli('finish','--report',report,bad=True)
        path.write_bytes(raw)
        self.assertIn('PASS',q.cli('finish','--report',report))

    def test_invalid_challenge(self):
        for value in [chr(0xd800),chr(0xdc00),[1,0,0,chr(0xdfff)],float('inf'),float('nan')]:
            with self.subTest(value=value):
                q=self.fixture(tc.Challenge)
                q.driver.write_text('print('+repr(json.dumps(dict(edge=value)))+')')
                q.spec['sha256']=mission.digest(q.driver.read_bytes())
                q.start()
                args=q.evidence(1)
                with self.assertRaisesRegex(ValueError,'counterexample'):q.call('challenge',*args)
                self.assertEqual(json.loads(q.call('check'))['attempt']['status'],'FAILED')
                with self.assertRaisesRegex(ValueError,'fresh'):q.call('challenge',*args)

    def test_interruption(self):
        for point in ['before_process','after_receipt']:
            q=self.fixture(tc.Challenge)
            q.start()
            args=q.evidence(1)
            original=mission.save
            def save(p,state):
                if state['attempt']['status']!='RUNNING':
                    raise KeyboardInterrupt
                original(p,state)
            stop=patch('execution.subprocess.run',side_effect=KeyboardInterrupt) if point=='before_process' else patch('mission.save',save)
            with stop,self.assertRaises(KeyboardInterrupt):
                q.call('challenge',*args)
            if point=='after_receipt':
                self.assertEqual(json.loads(q.call('check'))['attempt']['status'],'FAILED')
                with self.assertRaises(ValueError):
                    q.call('challenge',*args)
                q.call('retry','--method','probe','--reason','failed receipt')
                q.call('challenge',*q.evidence(2))
                self.assertEqual(q.call('finish'),'PASS')
                continue
            self.assertEqual(json.loads(q.call('check'))['attempt']['status'],'INTERRUPTED')
            for action,opts in [('challenge',args),('finish',[]),('resume',[]),('pause',[]),('submit',[])]:
                with self.assertRaisesRegex(ValueError,'interrupted'):q.call(action,*opts)
            q.call('retry','--method','probe','--reason','interruption')
            q.call('challenge',*q.evidence(2))
            self.assertEqual(q.call('finish'),'PASS')

    def test_receipt_age(self):
        for mode in ('detailed','on-demand'):
            with self.subTest(mode=mode),patch('builtins.print'):
                self.check_age(mode)

    def check_age(self,mode):
        q=self.fixture(tp.Prices)
        q.ctx['cost_display']=mode
        q.table['updated']=(datetime.now(timezone.utc)-timedelta(days=29)).isoformat()
        coach.opening(q.root,q.ctx,q.table)
        report=q.root/'report'
        report.write_text(json.dumps(dict(usage=[q.row],complete=True)))
        args=(q.root,dict(protocol='2.4',learning=q.ctx,task_id='age'),
              dict(history=[],retries=0,pin='pin',proof={}), 'PASS',report)
        coach.closing_report(*args)
        saved=(q.root/'cost.json').read_bytes()
        for offset in (0,2,31,336):
            class Later(datetime):
                @classmethod
                def now(cls,tz=None):return datetime.now(tz)+timedelta(days=offset)
            with self.subTest(days=offset+29),patch.object(prices,'datetime',Later):
                coach.closing_report(*args)
                self.assertEqual((q.root/'cost.json').read_bytes(),saved)

        report.write_text(json.dumps(dict(usage=[dict(q.row,tokens=[tp.usage(prompt=102)])],complete=True)))
        with self.assertRaisesRegex(ValueError,'conflicting cost'):
            coach.closing_report(*args)

    def test_reports(self):
        q=self.fixture(tr.Candidate)
        q.plan['max_retries']=1
        q.pin=q.cli('init','--plan',q.put('plan',q.plan)).split()[1]
        q.cli('lock')
        q.cli('retry','--reason','python-runtime: fixture','--method','test')
        v=q.cli('submit','--method','test','--file',q.put('artifact',42)).split()[1]
        ref=dict(pin=q.pin,version=v,round=2)
        ver=q.cli('verify','--file',q.put('checks',dict(ref,actual=dict(x=dict(expected='ok',observed='ok',ok=True))))).split()[1]
        q.cli('review','--file',q.put('review',dict(ref,verification=ver,reviewer='owner',independent=False,
              verdict='PASS',unresolved=[],reproduction='42',rechecked=dict(x='ok'))))
        row=dict(id='parent',models=['gpt-test'],kind='reported',usd='2.30')
        for money in ['2,30','Infinity','NaN',-1,True,1000001]:
            with self.subTest(money=money):
                report=q.put('bad',dict(usage=[dict(row,usd=money)]))
                q.cli('finish','--report',report,error='BLOCKED')
                self.assertEqual(json.loads(q.cli('check'))['phase'],'READY')
        notes=[dict(topic='edge-'+str(i),problem='normal',remedy='fix',verdict='worked') for i in range(12)]
        report=q.put('report',dict(usage=[row],complete=True,lessons=notes))
        q.cli('finish','--report',report)
        q.cli('sync','--report',report)
        with closing(sqlite3.connect(q.root/'learning/mission.db')) as db:
            self.assertEqual(db.execute('select count(*) from lessons').fetchone()[0],12)

    def test_limits(self):
        import test_learning as tl
        for size in (0,1,11,12,13,100):
            q=self.fixture(tl.Learning)
            notes=[dict(q.note,problem='測試🙂'+str(i)) for i in range(size)]
            for key in ['problem','remedy']:
                notes.insert(0,dict(q.note,**{key:chr(0xd83d)}))
            f=q.base/'report'
            f.write_text(json.dumps(dict(q.data,lessons=notes)))
            with patch.object(coach,'HOME',q.home),patch('builtins.print'):
                for _ in range(2):
                    coach.closing_report(q.base,dict(protocol='2.4',learning=q.ctx,task_id='test'),
                        dict(history=[],retries=0,pin='pin',proof={}), 'PASS',f)
            with self.subTest(size=size),closing(coach.db(q.home)) as con:
                self.assertEqual(con.execute('select count(*) from lessons').fetchone()[0],min(12,size))
                self.assertEqual(con.execute('select count(*) from runs').fetchone()[0],1)

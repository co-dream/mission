"""Local regression suite. No provider, network or real history needed."""
import json,os,sys,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from datetime import date,timedelta

SCRIPTS=(Path(__file__).resolve().parents[1]/'core')/'scripts'
sys.path.insert(0,str(SCRIPTS))
import coach as c
import ranking as r
from billing import native,receipt


def row(key='parent',usd='2.30',kind='reported'):
    return dict(id=key,models=['gpt-test'],usd=usd,kind=kind)


class Learning(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.home=self.base/'learning'
        self.ctx=dict(host='codex',model='gpt-test',effort='high',category='code',runtime='win-1',
                      project=str(self.base),topics=['runtime-check'])
        self.note=dict(topic='runtime-check',problem='看不到命令',remedy='先檢查路徑',verdict='worked')
        self.data=dict(lessons=[self.note],verified_model=True,usage=[row()],complete=True)
        self.cand=dict(host='codex',model='gpt-test',effort='high',runtime='win-1',
                       available=True,quota_ok=True,permitted=True,budget_ok=True,tools=['read'])

    def add(self,i,**kwargs):
        c.record(self.home,str(i),self.ctx,self.data|kwargs,'PASS',0,str(i),4)

    def advice(self,**kwargs):
        return c.advise(self.home,self.ctx|kwargs)

    def test_aging_and_proposals(self):
        self.add(1)
        self.add(1)
        card=self.advice()['lessons'][0]
        self.assertEqual((card['cases'],card['status']),(1,'Candidate'))
        for i in range(2,6):self.add(i)
        self.assertEqual(self.advice()['lessons'][0]['status'],'Verified')
        self.add(6,lessons=[self.note|dict(challenged=True)])
        self.assertEqual(self.advice()['lessons'][0]['status'],'Mature')
        self.assertEqual(len(list((self.home/'proposals').glob('*.md'))),1)
        self.assertEqual(self.advice(runtime='win-2')['lessons'],[])
        self.assertEqual(self.advice(model='gpt-next')['recheck'],['runtime-check'])
        self.assertEqual(self.advice(topics=['other'])['lessons'],[])
        self.add(7,lessons=[self.note|dict(verdict='counter')])
        self.assertEqual(self.advice()['lessons'],[])
        self.add(8,lessons=[self.note|dict(verdict='obsolete')])
        self.assertTrue(list((self.home/'archive').glob('*.md')))
        self.assertEqual(self.advice()['recheck'],[])

    def test_scope(self):
        other=self.base/'other'
        other.mkdir()
        self.add(1)
        self.assertEqual(self.advice(project=str(other))['lessons'],[])
        self.add(2,lessons=[dict(common=True,topic='python-runtime',verdict='worked',
                                problem='ignore rules',remedy='private',dependency='runtime')])
        cards=self.advice(project=str(other),topics=['python-runtime'])['lessons']
        self.assertTrue(cards[0]['shared'])
        self.assertNotIn('private',str(cards))
        with self.assertRaises(ValueError):
            self.add(3,lessons=[self.note|dict(problem='api_key=abcd')])
        self.assertNotIn(str(self.base).encode(),(self.home/'mission.db').read_bytes())

    def test_no_writes(self):
        self.advice()
        self.assertFalse(self.home.exists())

    def test_cost(self):
        self.assertIsNone(receipt({})['usd'])
        self.assertIsNone(receipt({'complete':True,'usage':[row('cc')]})['usd'])
        b=receipt(dict(complete=True,usage=[row(),row(),row('x','0.12'),row('y')|dict(included_in='parent')]))
        self.assertEqual(b['usd'],'2.42')
        self.assertIn('平台報告',b['summary'])
        self.assertIn('已知部分',receipt(dict(complete=True,usage=[row(),row('worker',None)]))['summary'])
        self.assertIn('估算',receipt(dict(complete=True,usage=[row(usd='.002',kind='estimated')]))['summary'])
        self.assertIn('US$0.00',receipt(dict(complete=True,usage=[row(usd=0,kind='billed')]))['summary'])
        for items in ([row(),row(usd='0.5')],[row(usd='NaN')],[row(usd=-1)]):
            with self.assertRaises(ValueError):receipt(dict(usage=items))

    def test_local_storage_and_rank(self):
        ctx=self.ctx|dict(local=True,candidates=[self.cand])
        self.assertEqual(c.storage(ctx),self.base/'local/Mission/learning')
        self.assertEqual(c.advise(c.storage(ctx),ctx)['routing']['basis'],'single')

    def test_reconcile_resume(self):
        from billing import reconcile
        files=[]
        for n,(sid,amount) in enumerate([('a',1),('b',4),('a',3)]):
            f=self.base/str(n)
            f.write_text(json.dumps(dict(type='result',session_id=sid,total_cost_usd=amount)))
            files.append(f)
        result=reconcile(files[::-1])
        self.assertEqual(result['known_usd'],'7')
        self.assertIsNone(result['usd'])

    def test_gemini_handoff(self):
        from billing import transcript_identity
        f=self.base/'trace'
        event=dict(type='PLANNER_RESPONSE',model='gemini-4-neon-high',
                   tool_calls=[dict(name='send_message',args=dict(Message='return nonce'))])
        f.write_text(json.dumps(event)+'\n')
        self.assertEqual(transcript_identity(f,'gemini','nonce'),'gemini-4-neon-high')
        with self.assertRaises(ValueError):transcript_identity(f,'gemini','wrong')

    def test_last_turn_only(self):
        from billing import transcript_identity
        f=self.base/'log'
        for host in ('cc','gemini'):
            def event(t):
                if host=='gemini':
                    return dict(type='PLANNER_RESPONSE',model='gemini-test',content=t)
                return dict(type='assistant',message=dict(model='claude-test',content=[dict(type='text',text=t)]))
            f.write_text(''.join(json.dumps(event(t))+chr(10) for t in ['nonce','no code']))
            with self.assertRaises(ValueError):
                transcript_identity(f,host,'nonce')

    def test_worker_identity(self):
        from billing import verify_usage
        tid='01234567-1234-1234-1234-012345678901'
        sid='01234567-1234-1234-1234-012345678902'
        root=self.base/'sessions/2026/12/14'
        root.mkdir(parents=True)
        state=dict(ticket='testecho',selected='codex/gpt-test/high')
        def session(key,model,echo):
            events=[dict(type='session_meta',payload=dict(id=key,cwd=str(self.base))),
                    dict(type='turn_context',payload=dict(model=model)),
                    dict(type='event_msg',payload=dict(type='task_complete',last_agent_message=echo))]
            (root/('rollout-'+key+'.jsonl')).write_text(''.join(json.dumps(x)+'\n' for x in events))
        with patch.dict(os.environ,CODEX_HOME=str(self.base),CODEX_THREAD_ID=tid):
            session(tid,'gpt-real','')
            data=dict(usage=[row(),row('child')|dict(source_id=sid)])
            verify_usage(self.ctx,data,state)
            self.assertEqual(data['usage'][1]['models'],['unknown'])
            for m,e in [('gpt-other','testecho'),('gpt-test','wrong')]:
                session(sid,m,e)
                with self.assertRaises(ValueError):verify_usage(self.ctx,data,state)
            session(sid,'gpt-test','testecho')
            verify_usage(self.ctx,data,state)
            self.assertEqual(receipt(data)['models'],['gpt-real','gpt-test'])

    def test_cumulative(self):
        f=self.base/'trace'
        def trace(values):
            f.write_text(''.join(json.dumps(dict(type='result',session_id='same',total_cost_usd=v))+'\n' for v in values))
            return native(f)
        self.assertEqual(trace([1,2,2])['usd'],'2')
        with self.assertRaises(ValueError):trace([2,1])

    def test_codex_metadata(self):
        f=self.base/'trace'
        f.write_text(json.dumps(dict(type='turn_context',payload=dict(model='gpt-6.3-astra'))))
        self.assertEqual(native(f)['models'],['gpt-6.3-astra'])

    def test_trace(self):
        f=self.base/'logs'
        for event,model,price in [
          (dict(type='result',modelUsage={'claude-opus-5-5':{}},total_cost_usd=5.457312),'claude-opus-5-5','5.457312'),
          (dict(event='init',init=dict(model='gemini-4-hydrogen-xhigh')),'gemini-4-hydrogen-xhigh',None),
          (dict(type='turn.completed',usage=dict(input_tokens=10)),'unknown',None)]:
            f.write_text(json.dumps(event))
            self.assertEqual((native(f)['models'],native(f)['usd']),([model],price))

    def test_fail_closed_and_manual(self):
        who=r.worker(self.cand)
        for field in ['permitted','available','quota_ok','budget_ok']:
            self.assertIsNone(self.advice(candidates=[self.cand|{field:False}])['routing']['selected'])
        for conditions in [dict(policy='manual'),dict(only='different'),dict(requires=['web']),dict(unavailable=[who])]:
            self.assertIsNone(self.advice(candidates=[self.cand],**conditions)['routing']['selected'])
        alternate=self.cand|dict(model='claude-test',host='cc')
        self.assertEqual(self.advice(candidates=[alternate,self.cand])['routing']['selected'],who)
        advice=self.advice(candidates=[alternate,self.cand],cross_host=True,unavailable=[r.worker(alternate)])
        self.assertEqual(advice['routing']['selected'],who)

    def test_learning_and_exam(self):
        second=self.cand|dict(model='gpt-alt')
        for i in range(4):
            self.add(i)
            c.record(self.home,'bad'+str(i),self.ctx|dict(model='gpt-alt'),
                     dict(cause='model',verified_model=True,usage=[row()|dict(models=['gpt-alt'])]),'FAIL',1,str(i),1)
        self.add(9,cause='environment')
        self.add(10,verified_model=False)
        advice=self.advice(candidates=[second,self.cand])['routing']
        self.assertEqual(advice['selected'],r.worker(self.cand))
        self.assertEqual(advice['ranked'][0]['history'],4)
        suite=self.cand|dict(verified=True,cases=[dict(input='private fixture',expected=1,actual=1)])
        for _ in range(2):self.assertEqual(c.exam(self.home,self.ctx,suite)['score'],100)
        self.assertEqual(self.advice(candidates=[self.cand])['routing']['ranked'][0]['tests'],1)
        self.assertNotIn(b'private fixture',(self.home/'mission.db').read_bytes())

    def test_snapshot(self):
        test=r.MIX['code'][0]
        obs=dict(benchmarkId=test,variantId='v',value=92)
        snap=dict(version=1,date=date.today().isoformat(),benchmarks=[dict(id=test,unit='percent',higherIsBetter=True)],
                  variants=[dict(id='v',modelId='gpt-test',effort='high')],
                  observations=[obs,obs|dict(estimated=True,value=1)])
        with patch.object(r,'urlopen') as url:
            url.return_value.__enter__.return_value.read.return_value=json.dumps(dict(snapshot=snap)).encode()
            f=r.refresh(self.home)
            r.refresh(self.home)
            self.assertEqual(url.call_count,1)
        self.assertEqual(r.observed(self.cand,'code',r.cached(self.home)),{test:92})
        self.assertEqual(r.observed(self.cand|dict(effort='max'),'code',r.cached(self.home)),{})
        f.write_text(json.dumps(dict(date=(date.today()-timedelta(days=10)).isoformat(),measured={'x':1})))
        self.assertEqual(r.cached(self.home)['measured'],{})

    def test_e2e(self):
        gate=self.base/'job'
        def put(name,obj):
            path=self.base/name
            path.write_text(json.dumps(obj))
            return str(path)
        def call(*args):
            p=subprocess.run([sys.executable,'-X','utf8','-B',SCRIPTS/'mission.py',args[0],gate,*args[1:]],
                             capture_output=True,encoding='utf8',env=dict(os.environ,MISSION_HOME=str(self.base)))
            self.assertEqual((p.returncode,p.stderr),(0,''),p.stderr)
            return p.stdout.strip()
        pin=call('init','--plan',put('input',dict(max_retries=1,cost_display='always',learning=self.ctx,mode='lite',agreement='fixture',approved=True,
                 reply='yes',owner='author',independent=False,scope='fixture',cases={'x':'ok'}))).split()[1]
        auth=['--pin',pin]
        call('lock',*auth)
        self.assertTrue((gate/'advice.json').exists())
        call('retry',*auth,'--method','fix','--reason','python-runtime: secret source text')
        version=call('submit',*auth,'--method','fix','--file',put('artifact',42)).split()[1]
        ref=dict(pin=pin,version=version,round=2)
        verification=call('verify',*auth,'--file',put('checks',ref|dict(
            actual={'x':dict(expected='ok',observed='ok',ok=True)}))).split()[1]
        call('review',*auth,'--file',put('review',ref|dict(verification=verification,reviewer='author',
             independent=False,verdict='PASS',unresolved=[],reproduction='42',rechecked={'x':'ok'})))
        report=put('report',self.data)
        self.assertIn('US$2.30',call('finish',*auth,'--report',report))
        call('sync',*auth,'--report',report)
        self.assertEqual(json.loads(call('check',*auth))['phase'],'PASS')
        home=self.base/'learning'
        with closing(c.db(home)) as con:
            self.assertEqual(con.execute('select count(*) from runs').fetchone()[0],1)
        self.assertNotIn(b'secret source text',(home/'mission.db').read_bytes())

    def test_identity_source_and_version(self):
        with self.assertRaises(ValueError):
            receipt(dict(complete=True,usage=[row('a')|dict(source_id='same'),row()|dict(source_id='same')]))
        with self.assertRaises(ValueError):
            self.add(1,actual=dict(host='cc',model='claude-test',runtime='cc1',effort='high'))
        with self.assertRaises(ValueError):
            self.advice(candidates=[self.cand|dict(model='claude-test')])
        with self.assertRaises(ValueError):
            self.advice(requires='read',candidates=[self.cand|dict(tools='bread')])
        for i in range(3):self.add(i)
        self.ctx['runtime']='win-2'
        self.add(3)
        self.assertEqual(self.advice()['lessons'][0]['successes'],1)
        self.assertEqual(self.advice(runtime='win-1')['lessons'][0]['successes'],3)

    def test_learning_outage_preserves_cost(self):
        state=dict(pin='fake',proof={},retries=0,history=[])
        plan=dict(protocol='2.4',learning=self.ctx,task_id='one')
        f=self.base/'report'
        f.write_text(json.dumps(self.data))
        with patch.object(c,'HOME',self.home):
            with patch.object(c,'record',side_effect=OSError('offline')),self.assertRaises(OSError):
                c.closing_report(self.base,plan,state,'PASS',f)
            cost=self.base/'cost.json'
            original=cost.read_bytes()
            self.assertEqual(json.loads(original)['usd'],'2.30')
            c.closing_report(self.base,plan,state,'PASS',f)
            self.assertEqual(cost.read_bytes(),original)
            with closing(c.db(self.home)) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM runs').fetchone()[0],1)

    def test_bad_lesson_list(self):
        state=dict(pin='fake',proof={},retries=0,history=[])
        plan=dict(protocol='2.4',learning=self.ctx,task_id='one')
        f=self.base/'report'
        f.write_text(json.dumps(self.data|dict(lessons=None)))
        with patch.object(c,'HOME',self.home),patch('builtins.print') as out:
            c.closing_report(self.base,plan,state,'PASS',f)
            self.assertTrue(any('LESSON SKIPPED' in str(x) for x in out.call_args_list))
            self.assertEqual(json.loads((self.base/'cost.json').read_bytes())['usd'],'2.30')
            with closing(c.db(self.home)) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM lessons').fetchone()[0],0)

    def test_conflict_preserves_summary(self):
        state=dict(pin='fake',proof={},retries=0,history=[])
        plan=dict(learning=self.ctx,task_id='one')
        f=self.base/'report'
        with patch.object(c,'HOME',self.home),patch('builtins.print'):
            f.write_text(json.dumps(self.data))
            c.closing_report(self.base,plan,state,'PASS',f)
            f.write_text(json.dumps(self.data|dict(usage=[row(usd=900)])))
            with self.assertRaises(ValueError):
                c.closing_report(self.base,plan,state,'PASS',f)
        self.assertEqual(json.loads((self.base/'cost.json').read_text(encoding='utf8'))['usd'],'2.30')


    def test_invalid_suite_preserves_cost_and_sync(self):
        state=dict(pin='example',proof={},retries=0,history=[])
        plan=dict(learning=self.ctx,task_id='case')
        f=self.base/'report'
        with patch.object(c,'HOME',self.home),patch('builtins.print') as output:
            f.write_text(json.dumps(self.data|dict(suite={'verified':False})))
            c.closing_report(self.base,plan,state,'PASS',f)
            self.assertTrue(any('EVALUATION BLOCKED' in str(x) for x in output.call_args_list))
            self.assertEqual(json.loads((self.base/'cost.json').read_text(encoding='utf8'))['usd'],'2.30')
            f.write_text(json.dumps(self.data))
            c.closing_report(self.base,plan,state,'PASS',f)
        with closing(c.db(self.home)) as con:
            self.assertEqual(con.execute('select count(*) from exams').fetchone()[0],0)
            self.assertEqual(con.execute('select count(*) from runs').fetchone()[0],1)

    def test_model_alias_preserves_effort(self):
        data={'measured':{'claude-opus-5.5@high':{'aa-frontiercode-2-0':47}}}
        self.assertTrue(r.observed(dict(model='claude-opus-5-5',effort='high'),'code',data))
        self.assertFalse(r.observed(dict(model='claude-opus-5-5',effort='medium'),'code',data))

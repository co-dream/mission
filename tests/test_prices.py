import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from datetime import datetime, timezone, timedelta

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import prices
import billing
import coach
import preferences
import ranking


def usage(model='gpt-test', **kw):
    return dict(model=model, prompt=100, completion=20, input_cache_read=30, input_cache_write=10) | kw


class Prices(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        p=patch.object(preferences,'STATE',self.root/'state')
        p.start()
        self.addCleanup(p.stop)
        self.raw=dict(data=[dict(id=name,pricing=dict(prompt=cost,completion='0.00001',
            input_cache_read='0.000001',input_cache_write='0.000003'))
            for name,cost in [('openai/gpt-test','0.000002'),('anthropic/claude-test','0.000004'),
                              ('google/gemini-test','0.000005')]])
        self.table=prices.parse(self.raw)
        self.row=dict(id='parent',models=['gpt-test'],tokens=[usage()])
        self.ctx=dict(host='codex',category='general',model='gpt-test',effort='low',
                      project=str(self.root),runtime='test',enable_learning=False,public_data=False)

    def test_manual_only(self):
        with patch.object(prices,'fetch',side_effect=AssertionError):
            self.assertFalse(prices.status(prices.load())['priced'])
            coach.opening(self.root,self.ctx)
            self.assertFalse(preferences.STATE.exists())
        with patch.object(prices,'fetch',return_value=self.raw):
            prices.update()
        self.assertEqual(prices.load()['rates'],self.table['rates'])
        before=prices.load()
        for bad in ({'data':[]},dict(data=self.raw['data'][:1])):
            with patch.object(prices,'fetch',return_value=bad),self.assertRaises(ValueError):
                prices.update()
        with patch.object(prices,'fetch',side_effect=TimeoutError),self.assertRaises(TimeoutError):
            prices.update()
        self.assertEqual(prices.load(),before)
        old=before|dict(updated=(datetime.now(timezone.utc)-timedelta(days=31)).isoformat())
        self.assertIn('cost-update',prices.status(old)['notice'])

    def test_estimate(self):
        rows=[self.row|dict(kind='reported',usd='5'),dict(id='worker',models=['claude-test'],
              tokens=[usage('claude-test')]),dict(id='retry',models=['gemini-test'],tokens=[usage('gemini-test')])]
        result=billing.receipt(dict(usage=rows,complete=True),self.table)
        self.assertEqual(result['known_usd'],'5')
        self.assertEqual(Decimal(result['openrouter']['usd']),Decimal('.00188'))
        self.assertEqual(result['openrouter']['tokens'],480)
        self.assertIn('OpenRouter',result['summary'])
        self.assertIsNone(billing.receipt(dict(usage=rows),self.table)['openrouter']['usd'])

    def test_missing(self):
        for item in [usage('gpt-test-preview'),usage(prompt=-1),usage(completion=True),{},usage(prompt=None)]:
            row=self.row|dict(tokens=[item])
            self.assertIsNone(billing.receipt(dict(usage=[row],complete=True),self.table)['openrouter']['usd'])
        child=dict(id='worker',models=['gpt-test'],tokens=[usage()],included_in='parent')
        result=billing.receipt(dict(usage=[self.row,child],complete=True),self.table)
        self.assertEqual(result['openrouter']['tokens'],160)
        self.assertIsNone(billing.receipt(dict(usage=[self.row],complete=True),{})['openrouter']['usd'])

    def test_context_and_reasoning(self):
        rates=self.table['rates']['openai/gpt-test']
        rates['tiers']=[dict(minimum=140,prompt='.000006',completion='.000015')]
        self.assertEqual(Decimal(prices.quote(usage(),self.table)['usd']),Decimal('.00096'))
        self.assertIsNone(prices.quote(usage(aggregate=True),self.table))
        rates['internal_reasoning']='.000003'
        self.assertIsNone(prices.quote(usage(),self.table))
        self.assertEqual(Decimal(prices.quote(usage(internal_reasoning=10),self.table)['usd']),Decimal('.00099'))
        del rates['input_cache_read']
        self.assertIsNone(prices.quote(usage(internal_reasoning=10),self.table))

    def test_frozen(self):
        with patch.object(prices,'fetch',return_value=self.raw):
            prices.update()
        coach.opening(self.root,self.ctx)
        self.raw['data'][0]['pricing']['prompt']='0.4'
        with patch.object(prices,'fetch',return_value=self.raw):
            prices.update()
        report=self.root/'report.json'
        report.write_text(json.dumps(dict(usage=[self.row],complete=True)))
        plan=dict(learning=self.ctx,task_id='demo')
        state=dict(history=[],retries=0,pin='a',proof={})
        for _ in range(2):
            coach.closing_report(self.root,plan,state,'PASS',report)
            bill=json.loads((self.root/'cost.json').read_text(encoding='utf8'))
            self.assertEqual(Decimal(bill['openrouter']['usd']),Decimal('.00046'))

    def test_native_sources(self):
        f=self.root/'trace'
        def read(*events):
            f.write_text('\n'.join(map(json.dumps,events)))
            return billing.native(f)['tokens']
        ctx=dict(type='turn_context',payload=dict(model='gpt-test'))
        event=dict(type='event_msg',payload=dict(type='token_count',info=dict(total_token_usage=dict(
                   input_tokens=130,cached_input_tokens=30,output_tokens=20,reasoning_output_tokens=5))))
        self.assertEqual(read(ctx,event,event),[usage(input_cache_write=0,aggregate=True)])
        cc=dict(type='result',modelUsage={'claude-test':dict(inputTokens=100,outputTokens=20,
                cacheReadInputTokens=30,cacheCreationInputTokens=10)})
        self.assertEqual(read(cc),[usage('claude-test',aggregate=True)])
        gem=dict(model='gemini-test',responseId='r1',usageMetadata=dict(promptTokenCount=130,
                 candidatesTokenCount=20,cachedContentTokenCount=30,thoughtsTokenCount=6))
        self.assertEqual(read(gem,gem),[usage('gemini-test',input_cache_write=0,internal_reasoning=6)])

    def test_routing(self):
        c=dict(host='codex',model='gpt-test',effort='low',permitted=True,available=True,
               budget_ok=True,quota_ok=True,tools=[])
        other=c|dict(host='cc',model='claude-test')
        def choose(items,**kw):
            return ranking.rank(self.ctx|dict(candidates=items,cross_host=True,policy='economy')|kw,
                                dict(measured={}),{}, {},self.table)
        self.assertEqual(choose([other,c])['selected'],'codex/gpt-test/low')
        self.assertEqual(choose([other,c|dict(quota_ok=False)])['selected'],'cc/claude-test/low')
        self.assertIsNone(choose([other,c|dict(model='gpt-unknown')])['cost_basis'])
        self.assertEqual(choose([other,c],only='cc/claude-test/low')['selected'],'cc/claude-test/low')
        row=dict(outcome='PASS',seconds=1,cost=json.dumps(billing.receipt(dict(complete=True,usage=[
            self.row,self.row|dict(id='retry')]),self.table)))
        self.assertAlmostEqual(ranking.efficiency([row]*3)['reference'],.00092)

    def test_multiple_models_require_coverage(self):
        child=dict(id='worker',models=['claude-test'],included_in='parent')
        for rows in ([self.row,child],[self.row|dict(models=['gpt-test','claude-test'])]):
            result=billing.receipt(dict(usage=rows,complete=True),self.table)['openrouter']
            self.assertIsNone(result['usd'])
            self.assertIsNone(result['tokens'])
        row=self.row|dict(tokens=[usage(),usage('claude-test')])
        result=billing.receipt(dict(usage=[row,child],complete=True),self.table)['openrouter']
        self.assertEqual(result['tokens'],320)
        self.assertIsNotNone(result['usd'])
        row=self.row|dict(tokens=[usage(aggregate='secret-raw-text')])
        self.assertNotIn('secret-raw-text',json.dumps(billing.receipt(dict(usage=[row]),self.table)))

    def test_gemini_progress(self):
        def event(key,n):
            return dict(model='gemini-test',responseId=key,session_id='gem',
                        usageMetadata=dict(promptTokenCount=10,candidatesTokenCount=n,totalTokenCount=10+n))
        a,b=self.root/'a',self.root/'b'
        a.write_text('\n'.join(json.dumps(event('x',n)) for n in (1,7)))
        b.write_text(json.dumps(event('y',1)))
        self.assertEqual(billing.reconcile([a,b,a])['openrouter']['known_tokens'],28)
        bad=event('y',7)
        bad['usageMetadata']['totalTokenCount']=29
        b.write_text(json.dumps(event('x',1))+'\n'+json.dumps(bad))
        row=billing.native(b)|dict(id='parent')
        self.assertTrue(row['tokens_incomplete'])
        self.assertIsNone(billing.receipt(dict(usage=[row],complete=True),self.table)['openrouter']['usd'])

    def test_integrity_and_alias(self):
        with patch.object(prices,'fetch',return_value=self.raw):
            prices.update()
            coach.opening(self.root,self.ctx)
            self.raw['data'][0]['pricing']['overrides']=[dict(min_prompt_tokens=100,
                  prompt=str(n),completion='1') for n in (1,2)]
            with self.assertRaises(ValueError):
                prices.update()
        self.assertEqual(prices.load()['rates'],self.table['rates'])
        (self.root/'prices.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'snapshot modified'):
            coach.closing_report(self.root,dict(learning=self.ctx),dict(history=[]),'PASS')
        self.assertEqual(prices.resolve('gemini-test-high',self.table),'google/gemini-test')
        self.assertIsNone(prices.resolve('gemini-test-preview',self.table))
        self.assertEqual(prices.resolve('claude-opus-5-5',dict(rates={'anthropic/claude-opus-5.5':{}})),
                         'anthropic/claude-opus-5.5')

    def test_offline_cli_lock_to_receipt(self):
        import os
        import subprocess
        scripts=Path(prices.__file__).parent
        def cli(script,*args):
            return subprocess.check_output([sys.executable,'-B',scripts/script,*args],
                env=dict(os.environ,MISSION_HOME=str(preferences.STATE),PYTHONUTF8='1'),encoding='utf8')
        gate=self.root/'gate'
        with patch.object(prices,'fetch',return_value=self.raw):
            prices.update()
        plan=self.root/'plan.json'
        plan.write_text(json.dumps(dict(learning=self.ctx,cost_display='on-demand',mode='lite',agreement='unit',reply='yes',
            owner='fixture',scope='test',cases={'x':'ok'},approved=True,independent=False)))
        pin=cli('mission.py','init',gate,'--plan',plan).split()[1]
        cli('mission.py','lock',gate,'--pin',pin)
        self.raw['data'][0]['pricing']['prompt']='0.12'
        with patch.object(prices,'fetch',return_value=self.raw):
            prices.update()
        report=self.root/'report.json'
        report.write_text(json.dumps(dict(usage=[self.row],complete=True,verified_model=True)))
        cli('mission.py','fail',gate,'--pin',pin,'--report',report)
        bill=json.loads(cli('prices.py','cost',gate))
        self.assertEqual(Decimal(bill['openrouter']['usd']),Decimal('.00046'))
        self.assertEqual(json.loads(cli('prices.py','cost-status'))['priced'],3)

    def test_invalid_catalogue(self):
        self.raw['data'].append(dict(id='google/gemini-extra',pricing=dict(prompt='1',completion='1')))
        with patch.object(prices,'fetch',return_value=self.raw):
            prices.update()
            previous=prices.path().read_bytes()
            self.raw['data'].pop()
            with self.assertRaises(ValueError):
                prices.update()
            for bad in ['NaN','-1','Infinity']:
                self.raw['data'][0]['pricing']['prompt']=bad
                with self.assertRaises(ValueError):
                    prices.update()
            self.assertEqual(prices.path().read_bytes(),previous)

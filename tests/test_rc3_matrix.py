"""Offline RC3 scenarios. No installed host, provider or price refresh."""
import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import test_prices as tp
import coach,compat,execution,prices,preferences
import help as guide

ROOT=Path(__file__).resolve().parents[1]


class Matrix(unittest.TestCase):
    def test_cost(self):
        for mode in ('off','on-demand','detailed','always'):
            for complete in (True,False,None):
                with self.subTest(mode=mode,complete=complete):
                    q=tp.Prices()
                    self.addCleanup(q.doCleanups)
                    q.setUp()
                    ctx=dict(q.ctx,cost_display=mode)
                    coach.opening(q.root,ctx,q.table)
                    report=q.root/'report'
                    report.write_text(json.dumps(dict(usage=[dict(q.row,source_id='PRIVATE-ID')],complete=complete)))
                    with patch.object(prices,'fetch',side_effect=AssertionError),patch.object(prices,'estimate',wraps=prices.estimate) as estimate,patch('builtins.print'):
                        coach.closing_report(q.root,dict(protocol='2.4',learning=ctx,task_id='sample'),
                                             dict(history=[],retries=0,pin='pin',proof={}), 'PASS',report)
                        self.assertEqual(estimate.call_count,int(mode in ('detailed','always')))
                        file=q.root/'cost.json'
                        self.assertEqual(file.exists(),mode!='off')
                        if mode=='off':
                            continue
                        raw=file.read_bytes()
                        self.assertNotIn(b'PRIVATE-ID',raw)
                        result=prices.saved_cost(q.root)
                        self.assertEqual(result['openrouter']['usd'] is not None,complete is True)
                        self.assertEqual(result['openrouter']['tokens'],160 if complete else None)
                        self.assertEqual(raw,file.read_bytes())
                        if mode=='on-demand':
                            (q.root/'prices.json').write_bytes(b'{}')
                            with self.assertRaises(ValueError):
                                prices.saved_cost(q.root)

    def test_learning(self):
        for value in ('',None,'x'*151,'a/b','a@b','1234567','password','a\nb',chr(0xd800),'private key','a\\b','api_key'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                coach.plain(value)
        self.assertEqual(coach.plain('修復重複操作'),'修復重複操作')

    def test_no_skip(self):
        from evidence import compare
        for kind in ('tests','random','mutation'):
            rule=dict(kind=kind,target=2)
            self.assertFalse(compare(rule,[2,1,0]))
            self.assertFalse(compare(rule,[2,0,1]))
            self.assertTrue(compare(rule,[2,0,0]))

    def test_optional_tokens(self):
        import billing
        row=dict(id='parent',models=['gpt-test'],tokens=[tp.usage('private/value')])
        bill=billing.receipt(dict(usage=[row],complete=True),mode='on-demand')
        self.assertNotIn('tokens',bill['deferred']['rows']['parent'])

    def test_encoding(self):
        for raw in [b'\xff',b'\x00',b'{"a":1,"a":2}',b'NaN',b'Infinity',b'-Infinity',b'1e500',
                    *(json.dumps({'a':[chr(i)]}).encode() for i in (0xd800,0xdbff,0xdc00,0xdfff))]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                execution.driver_result(raw)
        self.assertEqual(execution.driver_result(json.dumps('試🚀').encode()),'試🚀')

    def test_fallback(self):
        def unavailable(h):
            raise OSError('missing')
        for h in ('cc','codex','gemini'):
            for mode in ('auto','strict','builtin'):
                for required in (True,False):
                    with self.subTest(host=h,mode=mode,required=required):
                        factory=unavailable if mode!='builtin' else lambda h:self.fail('builtin called host')
                        result=compat.probe(h,mode,required=required,factory=factory)
                        self.assertEqual(result['status'],'blocked' if required or mode=='strict' else 'builtin')
        with self.assertRaises(ValueError):
            compat.probe('cc','typo',factory=unavailable)

    def test_reading(self):
        for name,target in [('learning','learning-fields'),('native','execution'),('execution','claude-recovery'),
                            ('verification','segments'),('controls','evolve'),('hosts','fallback')]:
            with self.subTest(name=name):
                d=ROOT/'core/references'
                self.assertIn('('+target+'.md)',(d/(name+'.md')).read_text(encoding='utf8'))
                self.assertGreater((d/(target+'.md')).stat().st_size,100)

    def test_help(self):
        for host in ('codex','cc','gemini'):
            for name,word in [('cost','on-demand'),('evolve','compare'),('faq','interrupted'),('pstack','strict')]:
                with self.subTest(host=host,name=name):
                    self.assertIn(word,guide.render(host,name))
                    self.assertIn(('$' if host=='codex' else '/')+'mission help '+name,guide.render(host,'topics'))
            self.assertIn('中斷',guide.render(host,'faq','zh-hk'))
            self.assertIn('中断',guide.render(host,'faq','zh-cn'))

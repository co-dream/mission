import ast,json,os,re,sys,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CORE=ROOT/'core'
sys.path.insert(0,str(CORE/'scripts'))
import evolve,help as guide


class Entry(unittest.TestCase):
    def test_local_help(self):
        script=CORE/'scripts/help.py'
        tree=ast.parse(script.read_text(encoding='utf8'))
        self.assertEqual([a.name for n in ast.walk(tree) if isinstance(n,ast.Import) for a in n.names],['argparse'])
        with tempfile.TemporaryDirectory() as d:
            for h in ('codex','cc','gemini'):
                output=subprocess.check_output([sys.executable,'-X','utf8','-I','-B',script,h],cwd=d,
                    env=dict(os.environ,MISSION_HOME=d),encoding='utf8')
                self.assertEqual(output.strip(),guide.render(h,'home'))
                self.assertIn(('$' if h=='codex' else '/')+'mission status',output)
                self.assertEqual(output.count('  '),3)
                self.assertNotIn('cost',output)
                for page in guide.PAGES:
                    self.assertTrue(guide.render(h,page))
                for lang,marker in [('en','Try asking'),('zh-hk','試下照打'),('zh-cn','试下照打')]:
                    lang_out=subprocess.check_output([sys.executable,'-X','utf8','-I','-B',script,h,'--lang',lang],
                        cwd=d,env=dict(os.environ,MISSION_HOME=d),encoding='utf8')
                    self.assertIn(marker,lang_out)
                    self.assertIn(('$' if h=='codex' else '/')+'mission status',lang_out)
                    self.assertEqual(lang_out.count('  '),3)
                    self.assertNotIn('cost',lang_out.lower())
                    for page in guide.PAGES:
                        self.assertTrue(guide.render(h,page,lang))
            self.assertEqual(list(Path(d).iterdir()),[])
        self.assertNotIn('panel',guide.render('cc','commands').lower())

    def test_links(self):
        for f in CORE.rglob('*.md'):
            for ref in re.findall(r'\]\(([^)#]+)',f.read_text(encoding='utf8')):
                if '://' not in ref:
                    self.assertTrue((f.parent/ref).is_file(),(f,ref))

    def test_reading(self):
        data=json.loads((ROOT/'audit/phase1/BASELINE.json').read_bytes())
        for mode,limit in [('lite',14687),('full',22273)]:
            files=data['prompt_scenarios'][mode]['files']
            extra=['ranking','receipts'] if mode=='full' else ['feature-map','contracts','receipts']
            expanded=files+['core/references/'+n+'.md' for n in extra]
            self.assertLessEqual(sum(len((ROOT/f).read_text(encoding='utf8')) for f in expanded),limit)

    def test_inventory(self):
        if not (ROOT/'.git').exists():
            self.skipTest('requires repository checkout')
        data=evolve.scan(ROOT)
        self.assertGreaterEqual(data['tracked'],100)
        self.assertIn('core/scripts/mission.py',data['files'])
        self.assertEqual(data['decision'],'DEFER')

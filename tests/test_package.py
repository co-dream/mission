"""Black-box tests use temporary homes only. No CLI account, paid call or network."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
INSTALL=ROOT/'installer/install.py'
SCRIPTS=ROOT/'core/scripts'


class Package(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()
        self.state=self.home/'settings'
        self.env=dict(os.environ,HOME=str(self.home),USERPROFILE=str(self.home),
                      MISSION_HOME=str(self.state),CODEX_HOME=str(self.home/'.codex'),
                      CLAUDE_CONFIG_DIR=str(self.home/'.claude'),PYTHONUTF8='1')
        self.ctx=dict(host='codex',project=str(self.home),model='unknown',runtime='offline',
                      effort='unknown',category='code',difficulty='simple',requires=['read'],
                      candidates=[],topics=[],public_data=False)
        self.cand=dict(host='codex',model='gpt-test',effort='low',available=True,permitted=True,
                       quota_ok=True,budget_ok=True,tools=['read'],tier=1,economy=90)
        self.alt=self.cand|dict(model='gpt-plus',tier=2,economy=20)

    def call(self,*args,fail=False):
        p=subprocess.run([sys.executable,'-B',*args],cwd=self.home,env=self.env,
                         capture_output=True,encoding='utf8',timeout=25)
        self.assertEqual(p.returncode!=0,fail,(p.stdout,p.stderr))
        return p.stdout.strip()

    def config(self,*opts):
        return json.loads(self.call(SCRIPTS/'preferences.py','codex',*opts))

    def suggest(self,fail=False,**changes):
        f=self.home/'ctx.json'
        f.write_text(json.dumps(self.ctx|changes))
        out=self.call(SCRIPTS/'coach.py','suggest',f,fail=fail)
        if not fail:
            return json.loads(out)['routing']

    def test_lifecycle(self):
        for h,folder,alias in [('codex','.codex','codex-mission'),('cc','.claude','cc-mission'),
                               ('gemini','.gemini/config','gemini-mission')]:
            with self.subTest(host=h):
                root=self.home/folder/'skills'
                self.call(INSTALL,'install',h)
                self.assertEqual(set(p.name for p in root.iterdir()),{'mission',alias})
                skill=root/'mission'
                self.assertIn('# Mission '+(ROOT/'VERSION').read_text().strip(),(skill/'SKILL.md').read_text(encoding='utf8').splitlines())
                self.assertIn('../mission/SKILL.md',(root/alias/'SKILL.md').read_text(encoding='utf8'))
                self.assertEqual(json.loads((skill/'binding.json').read_text())['host'],h)
                self.assertIn('INSTALL.md',self.call(INSTALL,'doctor',h))
                self.call(skill/'scripts/preferences.py',h,'--mode','single')
                marker=self.state/'learning/history'
                marker.parent.mkdir(exist_ok=True)
                marker.write_text('keep')
                self.call(INSTALL,'install',h)
                previous=json.loads(self.call(INSTALL,'update',h).splitlines()[0])['backup']
                self.call(INSTALL,'restore',h,'--backup',previous)
                settings=json.loads(self.call(skill/'scripts/preferences.py',h))
                self.assertEqual(settings['mode'],'single')
                self.call(INSTALL,'uninstall',h)
                self.assertEqual(list(root.iterdir()),[])
                self.assertEqual(marker.read_text(),'keep')

    def test_foreign_and_edited_skills(self):
        root=self.home/'.codex/skills/mission'
        root.mkdir(parents=True)
        (root/'SKILL.md').write_text('foreign')
        self.call(INSTALL,'install','codex',fail=True)
        self.assertEqual((root/'SKILL.md').read_text(),'foreign')
        self.call(INSTALL,'install','gemini')
        path=self.home/'.gemini/config/skills/mission/SKILL.md'
        path.write_text('edited')
        for act in ('uninstall','update'):
            self.call(INSTALL,act,'gemini',fail=True)
        self.assertEqual(path.read_text(),'edited')

    def test_host_binding_and_shared_cleanup(self):
        self.call(INSTALL,'install','codex')
        path=self.home/'.codex/skills/mission/scripts'
        self.call(path/'preferences.py','cc','--mode','hybrid','--share',fail=True)
        self.call(path/'hosts.py','gemini','routes',fail=True)
        self.assertFalse((self.state/'cc.json').exists())
        shared=self.home/'.agents/skills/mission'
        shared.mkdir(parents=True)
        self.call(INSTALL,'uninstall','codex')
        self.assertTrue(shared.exists())

    def test_revocation(self):
        sys.path.insert(0,str(SCRIPTS))
        from unittest.mock import patch
        import preferences,coach
        with patch.object(preferences,'STATE',self.state),patch.object(coach,'HOME',self.state/'learning'):
            preferences.configure('codex',public_data=True,learning=True,share=True,cost_display='on-demand')
            self.assertFalse(preferences.policy(self.ctx|dict(public_data=False))['public_data'])
            ctx=preferences.policy(self.ctx|dict(public_data=True))
            self.assertTrue(ctx['public_data'])
            preferences.configure('codex',public_data=False,learning=False,share=False)
            with patch.object(coach,'refresh') as refresh:
                coach.opening(self.home,ctx)
                refresh.assert_not_called()
            self.assertFalse(preferences.restrict(ctx)['enable_share'])
            coach.closing_report(self.home,dict(task_id='a',learning=ctx),
                                 dict(pin='x',proof={},history=[],retries=0),'BLOCKED')
            self.assertFalse((self.state/'learning/mission.db').exists())
            self.assertTrue((self.home/'cost.json').exists())

    def test_manual_requires_configuration(self):
        self.suggest(candidates=[self.cand],mode_override='manual',fail=True)
        self.call(SCRIPTS/'preferences.py','codex','--mode','manual','--manual','codex//low',fail=True)

    def test_modes(self):
        remote=self.cand|dict(host='cc',model='claude-test')
        self.assertEqual(self.config()['mode'],'smart')
        self.assertIsNone(self.suggest(candidates=[remote])['selected'])
        self.suggest(candidates=[remote],cross_host=True,hybrid_approved=True,fail=True)
        self.config('--mode','hybrid')
        self.suggest(candidates=[remote],cross_host=True,fail=True)
        self.assertEqual(self.suggest(candidates=[remote],cross_host=True,hybrid_approved=True)['selected'],
                         'cc/claude-test/low')
        self.suggest(candidates=[remote],cross_host=True,hybrid_approved=True,mode_override='smart',fail=True)
        self.config('--mode','manual','--manual','codex/gpt-plus/low')
        self.assertIsNone(self.suggest(candidates=[self.cand])['selected'])
        self.assertEqual(self.suggest(candidates=[self.cand,self.alt])['selected'],'codex/gpt-plus/low')
        self.config('--mode','single')
        self.suggest(candidates=[self.cand],fail=True)
        self.assertIsNone(self.suggest()['selected'])

    def test_policy(self):
        self.assertEqual(self.suggest(candidates=[self.alt,self.cand])['selected'],'codex/gpt-test/low')
        for pref in ('balanced','economy','quality','custom'):
            cfg=self.config('--preference',pref,'--weights','0','0','0','0','100')
            self.assertEqual(cfg['preference'],pref)
        self.assertEqual(self.suggest(candidates=[self.alt,self.cand])['ranked'][0]['score'],90)
        self.call(SCRIPTS/'preferences.py','codex','--weights','0','0','0','0','1',fail=True)

    def test_upgrade_requires_preapproval(self):
        for approval in (False,True):
            d=self.home/str(approval)
            learning=self.ctx|dict(candidates=[self.cand,self.alt],escalate=approval)
            import hashlib
            (self.home/'spec').write_bytes(b'spec')
            execution=dict(runner='worker',inputs={'spec':hashlib.sha256(b'spec').hexdigest()})
            f=self.home/'plan'
            f.write_text(json.dumps(dict(max_retries=1,mode='lite',limits=dict(parents=1,builders=2,reviewers=1,source='fixture',unit='offline'),agreement='fixture',reply='yes',approved=True,
                         owner='test',scope='local',independent=False,cases={'a':'b'},learning=learning,execution=execution)))
            cli=SCRIPTS/'mission.py'
            pin=self.call(cli,'init',d,'--plan',f).split()[1]
            self.call(cli,'preflight',d,'--pin',pin,'--runner','worker')
            first=self.call(cli,'lock',d,'--pin',pin).split()[-1]
            out=self.call(cli,'retry',d,'--pin',pin,'--reason','quality: edge','--method','second',fail=not approval)
            if approval:
                self.assertIn('DISPATCH codex/gpt-plus/low',out)
                self.assertNotIn(first,out)
                self.call(cli,'submit',d,'--pin',pin,'--method','second','--file',f,'--ticket',first,fail=True)

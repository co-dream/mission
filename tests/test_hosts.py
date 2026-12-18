"""Offline integration. Write only under a fresh temporary profile."""
import json, os, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str((Path(__file__).resolve().parents[1]/'core')/'scripts'))
import hosts as h
import preferences
import release as r


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        for mock in [patch.object(preferences,'STATE',self.base/'state'),patch.object(h,'HOME',self.base),patch.dict(os.environ,
                CODEX_HOME=str(self.base/'.codex'),CLAUDE_CONFIG_DIR=str(self.base/'.claude'),
                MISSION_HOME=str(self.base/'state'))]:
            mock.start()
            self.addCleanup(mock.stop)
        self.roots={'gemini':self.base/'.gemini/config/plugins/pstack',
            'cc':self.base/'.claude/plugins/cache/cursor-plugins/pstack/0.15.51',
            'codex':self.base/'.codex/skills'}
        h.save(self.base/'.claude/plugins/installed_plugins.json',
           {'plugins':{'pstack@cursor-plugins':[dict(scope='user',installPath=str(self.roots['cc']),
           version='0.15.51',gitCommitSha=h.BASE)]}})
        for n,root in self.roots.items():
            for s in h.references():
                folder=root/('pstack-'+s if n=='codex' else 'skills/'+s)
                folder.mkdir(parents=True,exist_ok=True)
                (folder/'SKILL.md').write_text('---\nname: '+s+'\n---\n')
            if n=='gemini':
                (root/'skills/pstack-swarm').mkdir(exist_ok=True)
                (root/'skills/pstack-swarm/SKILL.md').write_text('---\n')
            h.save(root/({'codex':h.MAIN+'/UPSTREAM.json','cc':'.claude-plugin/plugin.json',
                         'gemini':'plugin.json'}[n]),dict(version='0.15.51',commit=h.BASE))
        self.g=h.Host('gemini')

    def test_isolation(self):
        states=set()
        for n in self.roots:
            host=h.Host(n)
            states.add(host.state)
            self.assertIn(dict(cc='/pstack:architect',codex='$pstack-architect',gemini='/architect')[n],
                          host.routes()['routes'])
        self.assertEqual(len(states),3)

    def test_daily_skip_and_manual(self):
        report=dict(changed=['x'],token='abc')
        with patch.object(h,'compare',return_value=(report,{},{})) as f:
            self.assertEqual(h.inspect(self.g,True),report)
            self.assertIsNone(h.inspect(self.g,True))
            self.assertEqual(f.call_count,1)
            cc=h.Host('cc')
            h.save(cc.state/'skip.json',dict(token='abc'))
            self.assertIsNone(h.inspect(cc,True))
            self.assertEqual(h.inspect(cc),report)

    def test_network(self):
        with patch.object(h,'fetch',side_effect=TimeoutError), self.assertRaises(TimeoutError):
            h.inspect(self.g,True)
        self.assertFalse(self.g.state.exists())

    def test_diff(self):
        old={'plugin.json':'1','skills/architect/SKILL.md':'1','skills/gone/SKILL.md':'1'}
        new={'plugin.json':'2','skills/architect/SKILL.md':'2','skills/new/SKILL.md':'1'}
        with patch.object(h,'tree',side_effect=[old,new]),patch.object(h,'fetch',return_value='{"sha":"new"}'), \
             patch.object(h,'blob',side_effect=['{"version":"0.15.51"}','{"version":"0.15.52"}']):
            result=h.compare(self.g)[0]
            for key,expected in dict(added='new',removed='gone',mission='architect',modified='architect').items():
                self.assertEqual(result[key],[expected])

    def test_approval(self):
        with self.assertRaises(ValueError):
            r.manage(self.g,'apply',None)
        with patch.object(r,'compare',return_value=({'token':'new'},None,None)),self.assertRaises(ValueError):
            r.manage(self.g,'apply','old')
        self.assertEqual(h.Host('gemini').version,'0.15.51')

    def test_release(self):
        for n in ['gemini','cc']:
            host=h.Host(n)
            key='plugin.json' if n=='gemini' else '.claude-plugin/plugin.json'
            report=dict(changed=[key],revision='b'*40,latest='0.15.52',token='a'*64,added=[],removed=[])
            original=r.snapshot(host)
            with patch.object(r,'compare',return_value=(report,{key:h.git_hash((host.root/key).read_bytes())},{key:'2'})), \
                 patch.object(r,'blob',return_value=b'{"version":"0.15.52"}'):
                result=r.manage(host,'apply',report['token'])
            self.assertEqual(h.Host(n).version,'0.15.52')
            self.assertEqual(h.Host('codex').version,'0.15.51')
            if n=='cc':
                offline=host.root.with_name('offline')
                host.root.rename(offline)
                with self.assertRaises(ValueError):
                    r.manage(h.Host(n),'rollback',result['backup'])
                self.assertEqual(h.Host(n).version,'0.15.52')
                offline.rename(host.root)
            r.manage(h.Host(n),'rollback',result['backup'])
            self.assertEqual(r.snapshot(h.Host(n)),original)
            with patch.object(r,'compare',return_value=(report,{key:h.git_hash((host.root/key).read_bytes())},{key:'2'})), patch.object(r,'blob',return_value=b'{"version":"0.15.52"}'):
                r.manage(host,'apply',report['token'])
            self.assertEqual(h.Host(n).version,'0.15.52')

    def test_fault(self):
        host=self.g
        job=host.state/('a'*16)
        dest=job/'candidate'
        shutil.copytree(host.root,dest)
        h.save(dest/'plugin.json',dict(version='0.15.52'))
        (dest/'skills/architect/SKILL.md').write_text('new')
        before=r.snapshot(host)
        changes=r.prepare(host,job,dest,{})
        with patch.object(h.Host,'routes',side_effect=RuntimeError), self.assertRaises(RuntimeError):
            r.activate(host,job,changes,'new')
        self.assertEqual(before,r.snapshot(host))
        self.assertFalse((host.state/'pending.json').exists())

    def test_concurrent_edit(self):
        host=self.g
        job=host.state/('a'*16)
        dest=job/'candidate'
        shutil.copytree(host.root,dest)
        h.save(dest/'plugin.json',dict(version='0.15.52'))
        changes=r.prepare(host,job,dest,{})
        h.save(host.root/'plugin.json',dict(version='0.15.53'))
        with self.assertRaises(ValueError):
            r.swap(host,job,changes)
        self.assertEqual(h.Host('gemini').version,'0.15.53')

"""Offline regressions. No CLI provider calls."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import execution as x
from context_guard import inspect, local_args
from billing import codex_identity


class Guard(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        self.root=Path(tmp.name).resolve()
        os.chdir(self.root)
        self.key='01234567-0123-0123-0123-012345678901'
        self.path=self.root/'sessions/2026/12/15'/('log-'+self.key+'.jsonl')
        self.path.parent.mkdir(parents=True)
        src=dict(subagent=dict(thread_spawn=dict(parent_thread_id='parent')))
        self.rows=[dict(type='session_meta',payload=dict(id=self.key,cwd=str(self.root),source=src)),
                   dict(type='session_meta',payload=dict(id='parent')),
                   dict(type='turn_context',payload=dict(model='gpt-test',cwd=str(self.root))),
                   dict(type='event_msg',payload=dict(type='task_complete',last_agent_message='ticket'))]
        env=patch.dict(os.environ,CODEX_HOME=str(self.root))
        env.start()
        self.addCleanup(env.stop)

    def write(self,rows):
        self.path.write_text(''.join(json.dumps(r)+chr(10) for r in rows))

    def test_nested(self):
        self.write(self.rows)
        self.assertEqual(codex_identity(self.key,self.root,'ticket',parent='parent'),'gpt-test')
        self.assertIsNone(codex_identity(self.key,self.root.parent))
        with self.assertRaises(ValueError):
            codex_identity(self.key,self.root,'ticket',parent='other')

    def test_foreign(self):
        self.rows[1]['payload']['id']='other'
        self.write(self.rows)
        with self.assertRaises(ValueError):
            codex_identity(self.key,self.root,'ticket')

    def test_old_echo(self):
        self.write(self.rows+self.rows[2:3])
        with self.assertRaises(ValueError):
            codex_identity(self.key,self.root,'ticket')

    def test_local_args(self):
        args=local_args()
        self.assertIn('--strict-mcp-config',args)
        self.assertEqual(json.loads(args[args.index('--mcp-config')+1]),{'mcpServers':{}})
        self.assertNotIn('Bash',args[-1])
        self.assertIn('SendMessage',args[-1])

    def test_context(self):
        rows=[dict(session_id='p',subtype='init',tools=['mcp__a']*130),
              dict(session_id='p',subtype='task_started',task_id='w')]
        self.write(rows)
        self.assertEqual(inspect([self.path],'p','w')['decision'],'WARN')
        rows.append(dict(session_id='p',subtype='compact_boundary',compact_metadata=dict(pre_tokens=684633)))
        self.write(rows)
        self.assertEqual(inspect([self.path],'p','w')['decision'],'STOP')
        with self.assertRaises(ValueError):
            inspect([self.path],'p','other')
        self.path.write_text('{}')
        with self.assertRaises(ValueError):
            inspect([self.path],'p','w')

    def setup_run(self):
        Path('src').mkdir()
        Path('src/answer.py').write_text('value=5')
        driver=b'import sys; sys.path.insert(0,"."); import answer,json; print(json.dumps({"x":{"ok":answer.value==5}}))'
        Path('driver.py').write_bytes(driver)
        self.plan=dict(learning=dict(project=str(self.root),host='cc'),
            contracts={'suite':dict(kind='tests',target=1,env='local')},
            execution=dict(runner='host',workspace='src',inputs={'driver.py':x.sha(driver)},
                host=dict(approved=True,authorization='fixture',entry='driver.py',case='suite',
                          tests=['x'],timeout=5,salvage=['answer.py'])))
        self.s=dict(pin='p',phase='A',runner='host',execution_files=[],retries=1,proof={},
                    children=dict(builder=dict(status='failed',agent='original',round=2)))
        x.validate(self.plan)

    def test_salvage(self):
        self.setup_run()
        digest=x.salvage(self.plan,self.s,self.root,None)['sha256']
        result=x.salvage(self.plan,self.s,self.root,digest)
        self.assertTrue(result['ok'])
        self.assertFalse(result['delivery'])
        self.assertEqual(self.s['proof'],{})
        self.assertNotIn('host_result',self.s)
        self.assertEqual(self.s['phase'],'A')
        self.assertEqual(json.loads(Path(result['observed']).read_text())['source'],'diagnostic')
        with self.assertRaises(ValueError):
            x.salvage(self.plan,self.s,self.root,digest)

    def test_drift(self):
        self.setup_run()
        digest=x.salvage(self.plan,self.s,self.root,None)['sha256']
        Path('src/answer.py').write_text('value=6')
        with self.assertRaises(ValueError):
            x.salvage(self.plan,self.s,self.root,digest)
        self.assertFalse(self.s['execution_files'])
        new=x.salvage(self.plan,self.s,self.root,None)['sha256']
        self.assertFalse(x.salvage(self.plan,self.s,self.root,new)['ok'])

    def test_scope(self):
        self.setup_run()
        self.s['children']['builder']['status']='interrupted'
        with self.assertRaises(ValueError):
            x.salvage(self.plan,self.s,self.root,None)
        self.s['children']['builder']['status']='failed'
        self.plan['execution']['host'].pop('salvage')
        with self.assertRaises(ValueError):
            x.salvage(self.plan,self.s,self.root,None)
        self.plan['execution']['workspace']='..'
        with self.assertRaises(ValueError):
            x.validate(self.plan)

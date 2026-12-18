"""No provider calls. Exercise RC2 refusal, recovery and runner boundaries."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import execution as x
from native_events import observe


class Execution(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(self.home)
        self.state=dict(pin='p',ticket='t123',phase='A',retries=0,execution_files=[])
        self.event=dict(pin='p',ticket='t123',parent='p1',agent='w1',role='builder',round=1,evidence='ref')
        self.plan=dict(learning=dict(host='cc',project=str(self.home)),
                       contracts={'suite':dict(kind='tests',target=1,env='local')})
        self.driver("print('{}')")

    def driver(self,script):
        Path('run.py').write_bytes(script.encode())
        self.plan['execution']=dict(runner='host',inputs={'run.py':x.sha(script.encode())},
            host=dict(approved=True,authorization='fixture',case='suite',entry='run.py',tests=['x'],timeout=2))
        self.state['proof']={'submit':dict(file='src',sha256=self.snapshot({'code.py':'pass'}))}

    def snapshot(self,files):
        raw=json.dumps(files).encode()
        Path('src').write_bytes(raw)
        return x.sha(raw)

    def test_preflight(self):
        x.validate(self.plan)
        p=x.probe(self.plan,'p')
        x.prechecked(self.plan,'p',p,'host',True)
        for change in [dict(pin='x'),dict(runner='worker'),dict(project='wrong'),
                       dict(at='2020-01-01T00:00:00+00:00'),dict(executable='other')]:
            with self.assertRaises(ValueError):
                x.prechecked(self.plan,'p',p|change,'host',True)
        with patch('execution.subprocess.run',side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                x.probe(self.plan,'p')
        self.assertFalse(list(self.home.glob('.mission-probe-*')))

    def test_no_unapproved_transfer(self):
        for change in [dict(approved=False),dict(authorization=' '),dict(timeout=400),dict(tests=['x','x'])]:
            self.driver('pass')
            self.plan['execution']['host'].update(change)
            with self.assertRaises(ValueError):
                x.validate(self.plan)

    def test_count_categories(self):
        legacy=dict(counts=[98,0,2])
        self.assertEqual(x.host_summary(legacy)['counts'],dict(passed=98,skipped=0,failed=2))
        self.assertEqual(legacy['counts'],[98,0,2])
        for row,skipped,failed in [({'ok':True,'skipped':True},1,0),({'ok':False},0,1)]:
            self.driver('print('+repr(json.dumps({'x':row}))+')')
            result=x.host_run(self.plan,self.state,self.home,self.state['proof']['submit']['sha256'])
            self.assertFalse(result['ok'])
            self.assertEqual(result['counts'],dict(passed=0,skipped=skipped,failed=failed))
            self.assertEqual(json.loads((self.home/result['observed']).read_bytes())['value'],[0,skipped,failed])

    def test_named_suite(self):
        for script,ok in [("print('{}')",False),("print('not JSON')",False),
                          ('print(\'{"y":{"ok":true}}\')',False),
                          ('print(\'{"x":{"ok":true,"skipped":true}}\')',False),
                          ('print(\'{"x":{"ok":true}}\');raise SystemExit(1)',False),
                          ('print(\'{"x":{"ok":true}}\')',True)]:
            self.driver(script)
            result=x.host_run(self.plan,self.state,self.home,self.state['proof']['submit']['sha256'])
            self.assertIs(result['ok'],ok)

    def test_artifact_bounds(self):
        for file in ('../escape.py','/tmp/bad.py','CON.py','_mission_driver.py','C:bad.py'):
            sha=self.snapshot({file:'pass'})
            self.state['proof']['submit']['sha256']=sha
            with self.assertRaises(ValueError):
                x.host_run(self.plan,self.state,self.home,sha)

    def test_timeout(self):
        with patch('execution.subprocess.run',side_effect=x.subprocess.TimeoutExpired('test',2)):
            result=x.host_run(self.plan,self.state,self.home,self.state['proof']['submit']['sha256'])
        self.assertFalse(result['ok'])
        self.assertIsNone(result['exit_code'])

    def test_resume(self):
        def send(status,**kw):
            x.child(self.state,self.event|dict(status=status)|kw)
        send('started')
        send('interrupted')
        with self.assertRaises(ValueError):
            x.ready_for_retry(self.state)
        for change in [dict(agent='w2'),dict(parent='p2'),dict(round=2),dict(ticket='new')]:
            with self.assertRaises(ValueError):
                send('resumed',**change)
        send('resumed')
        with self.assertRaises(ValueError):
            send('delivered',echo='wrong',sha256='a'*64)
        send('delivered',echo='t123',sha256='a'*64)
        with self.assertRaises(ValueError):
            x.delivered(self.state,'builder','b'*64)
        self.assertEqual(x.delivered(self.state,'builder','a'*64),'w1')

    def test_reviewer_recovery(self):
        self.state.update(phase='C',builders=['w1'],parent_id='p1')
        event=dict(self.event,role='reviewer',agent='review-1')
        x.child(self.state,dict(event,status='started'))
        x.child(self.state,dict(event,status='interrupted'))
        with self.assertRaises(ValueError):
            x.child(self.state,dict(event,status='resumed',agent='review-2'))
        x.child(self.state,dict(event,status='resumed'))
        self.assertEqual(self.state['children']['reviewer']['agent'],'review-1')

    def test_native_parent_success(self):
        log=self.home/'events'
        rows=[dict(step_update=dict(tool_name='invoke_subagent',state='DONE',conversation_id='p',
                 subagent_info=dict(subagents=[dict(conversation_id='w',initial_prompt='ticket T123')])))]
        for agent,response,expected in [('p','T123','waiting'),('w','no','unverified'),('w','T123','reported')]:
            rows.append(dict(event='result',result=dict(conversation_id=agent,status='SUCCESS',response=response)))
            log.write_text(''.join(json.dumps(r)+'\n' for r in rows))
            self.assertEqual(observe('gemini','p','w','T123',[log])['state'],expected)
        with log.open('a') as f:
            f.write('{"event":')
        self.assertEqual(observe('gemini','p','w','T123',[log])['state'],'incomplete')

import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import mission,challenge


class Challenge(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.task=self.base/'gate'
        self.driver=self.base/'driver.py'
        self.auth=[]
        self.driver.write_text('import sys,json\nprint(json.dumps({"edge":[int(sys.stdin.read()),0,0]}))')
        self.spec=dict(approved=True,authorization='offline',timeout=3,sha256=mission.digest(self.driver.read_bytes()),
                       checks=dict(edge=dict(kind='tests',target=1)))
        self.plan=dict(approved=True,reply='yes',agreement='test',owner='a',max_retries=1,
                       scope='temp',mode='lite',independent=False,cases=dict(x='a'),challenge=self.spec)

    def put(self,name,data):
        p=self.base/name
        p.write_bytes(mission.encode(data))
        return p

    def call(self,action,*args):
        out=StringIO()
        with patch.object(sys,'argv',['mission',action,str(self.task),*self.auth,*map(str,args)]),redirect_stdout(out):
            mission.main()
        return out.getvalue().strip()

    def start(self):
        self.pin=self.call('init','--plan',self.put('input',self.plan)).split()[1]
        self.auth=['--pin',self.pin]
        self.call('lock')

    def evidence(self,n,value=None,reviewer=None):
        v=self.call('submit','--method','probe','--file',self.put('artifact'+str(n),n-1 if value is None else value)).split()[1]
        ref=dict(round=n,version=v,pin=self.pin)
        f=self.put('v'+str(n),dict(ref,actual=dict(x=dict(ok=True,expected='a',observed='a'))))
        h=self.call('verify','--file',f).split()[1]
        doc=dict(ref,verification=h,verdict='PASS',independent=False,reviewer='a',
                 rechecked=dict(x='tested'),reproduction='test',unresolved=[])
        if reviewer:
            doc.update(independent=True,reviewer=reviewer)
        self.call('review','--file',self.put('r'+str(n),doc))
        return ['--driver',self.driver,'--reviewed',v]

    def test_policy(self):
        for mode in [dict(risk='R3'),dict(risk='R2',blind={})]:
            with self.assertRaises(ValueError):
                challenge.prepare(mode)
        for changes in [dict(approved=False),dict(checks={}),dict(timeout=True),
                        dict(checks=dict(x=dict(kind='tests',target=1))),
                        dict(checks=dict(edge=dict(kind='tests',target=0)))]:
            with self.assertRaises(ValueError):
                challenge.prepare(dict(self.plan,risk='R1',challenge=dict(self.spec,**changes)))

    def test_retry_and_tamper(self):
        self.start()
        args=self.evidence(1)
        with self.assertRaises(ValueError):
            self.call('finish')
        with self.assertRaisesRegex(ValueError,'counterexample'):
            self.call('challenge',*args)
        for action in [('finish',),('challenge',*args)]:
            with self.assertRaises(ValueError):
                self.call(*action)
        self.call('pause')
        self.call('resume')
        with self.assertRaises(ValueError):
            self.call('finish')
        self.call('retry','--reason','counterexample','--method','probe')
        new=self.evidence(2)
        with self.assertRaises(ValueError):
            self.call('challenge',*args)
        self.call('challenge',*new)
        state=json.loads(self.call('check'))
        self.assertEqual(state['challenge']['round'],2)
        path=Path(state['challenge']['receipt']['file'])
        original=path.read_bytes()
        path.write_bytes(b'{}')
        with self.assertRaises(ValueError):
            self.call('finish')
        path.write_bytes(original)
        self.assertEqual(self.call('finish'),'PASS')

    def test_untrusted_driver(self):
        self.start()
        args=self.evidence(1)
        self.driver.write_text('print(42)')
        with patch('execution.subprocess.run',return_value=subprocess.CompletedProcess([],0,b'{}',b'')) as run:
            with self.assertRaisesRegex(ValueError,'unapproved'):
                self.call('challenge',*args)
            run.assert_not_called()

    def test_invalid_outputs(self):
        for i,body in enumerate(['print("{}")','print("ok")','print(\'{"edge":[1,1,0]}\')',
                                 'print(\'{"edge":[1,0,0],"edge":[1,0,0]}\')',
                                 'print(\'{"edge":[1,0,0]}\')\nraise SystemExit(1)',
                                 'import time\ntime.sleep(3)']):
            self.driver.write_text(body)
            self.spec.update(sha256=mission.digest(self.driver.read_bytes()),timeout=1)
            self.task=self.base/str(i)
            self.auth=[]
            self.start()
            with self.assertRaisesRegex(ValueError,'counterexample'):
                self.call('challenge',*self.evidence(1))
            self.assertFalse(json.loads(self.call('check'))['challenge']['ok'])

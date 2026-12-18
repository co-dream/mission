import json,os,sys,unittest,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
import test_execution as tx
import execution,preferences,evidence,mission,regression


class IO(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def bytes_case(self,i):
        q=tx.Execution()
        self.addCleanup(q.doCleanups)
        q.setUp()
        body=['x = 1 + '+chr(92)+'\n    2\n','x="""香港\n🌏"""\n','\ufeff# hi\nx=2\n','x=1\ny=2'][i//3]
        body=body.replace('\n','\r\n',[-1,1,0][i%3])
        expected=execution.sha(body.encode())
        q.driver("""import hashlib,pathlib,json
b=pathlib.Path('answer.py').read_bytes()
compile(b,'answer.py','exec')
print(json.dumps({'x':{'ok':hashlib.sha256(b).hexdigest()==%r}}))
"""%expected)
        version=q.snapshot({'answer.py':body})
        q.state['proof']['submit']['sha256']=version
        self.assertTrue(execution.host_run(q.plan,q.state,q.home,version)['ok'])

    def delta(self,i):
        a,b,t,ok=[(.1,.3,.2,True),(.1,.31,.2,False),(.3,.1,-.2,True),(0,.2,.2,True),
                  (1,True,0,False),(.2,.2,0,True),(1e-40,1,1,False),(1,1e-100,-1,False)][i]
        self.assertIs(evidence.compare(dict(kind='delta',target=t),[a,b]),ok)

    def pref(self,i):
        host=['codex','cc','gemini'][i%3]
        with patch.object(preferences,'STATE',self.root):
            if i>=3:
                preferences.configure(host,cost_display='off')
            preferences.configure(host,mode='hybrid')
            self.assertEqual(preferences.restrict(dict(host=host,cost_display='on-demand'))['cost_display'],
                             'off' if i>=3 else 'on-demand')

    def cleanup_case(self,i):
        original=tempfile.TemporaryDirectory.cleanup
        def cleanup(work):
            original(work)
            raise [OSError,RecursionError,PermissionError][i%3]('injected')
        s={}
        with patch.object(tempfile.TemporaryDirectory,'cleanup',cleanup):
            value=execution.assess(s,'hash',None,{'timeout':3},b"print('{}')" if i<3 else b"raise SystemExit(1)",
                                   lambda p,r,e:p.returncode)
        self.assertEqual(value,int(i>=3))
        self.assertTrue(s.get('cleanup_warnings'))


for name,count in [('bytes_case',12),('delta',8),('pref',6),('cleanup_case',6)]:
    for i in range(count):
        setattr(IO,'test_'+name+'_'+str(i),lambda self,n=name,i=i:getattr(self,n)(i))

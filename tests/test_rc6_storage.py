"""Isolated storage, lock competition and recovery. No external providers."""
import sys,os,json,time,subprocess,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
import test_challenge as tc
import execution,mission,storage,regression


class Disk(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.path=self.root/'state.json'
        storage.save(self.path,{'n':1})

    def retry(self,i):
        original=os.replace
        calls=[]
        def swap(src,dst):
            calls.append(1)
            if len(calls)<=i:
                error=PermissionError('busy')
                error.winerror=32 if i<=6 else 13
                raise error
            original(src,dst)
        with patch.object(os,'replace',swap),patch('storage.time.sleep') as pause:
            if i<6:
                storage.save(self.path,{'n':2})
            else:
                with self.assertRaises(PermissionError):
                    storage.save(self.path,{'n':2})
            self.assertEqual(pause.call_count,min(5,i) if i<=6 else 0)
        self.assertEqual(storage.read(self.path)['n'],2 if i<6 else 1)
        self.assertEqual(list(self.root.iterdir()),[self.path])

    def lock(self,i):
        guard=self.root/['.writer','lock','index.writer'][i%3]
        mode=i//3
        if mode==0:
            with storage.exclusive(guard):
                with self.assertRaises(ValueError):
                    with storage.exclusive(guard):
                        pass
                with storage.exclusive(guard,True) as active:
                    self.assertTrue(active)
        elif mode==1:
            code="""import os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from storage import exclusive
with exclusive(Path(sys.argv[2])):
    os._exit(14)
"""
            p=subprocess.run([sys.executable,'-I','-B','-c',code,Path(storage.__file__).parent,guard],timeout=10)
            self.assertEqual(p.returncode,14)
        else:
            with storage.exclusive(guard,True) as active:
                self.assertFalse(active)
            self.assertFalse(guard.exists())
        with storage.exclusive(guard) as active:
            self.assertFalse(active)

    def index(self,i):
        path=self.root/'.mission/regression/index.json'
        path.parent.mkdir(parents=True)
        data=dict(feature='x',problem='p',test='case',invariant='condition',version='1',reproduction='fixture',status='manual')
        def add(key):
            regression.register(self.root,'regression',key,data)
        if i==0:
            legacy=path.with_suffix('.lock')
            legacy.touch()
            with self.assertRaises(ValueError):
                add('one')
            self.assertTrue(legacy.exists())
        elif i==1:
            with storage.exclusive(path.with_suffix('.writer')):
                with self.assertRaises(ValueError):
                    add('one')
            add('one')
            self.assertEqual(storage.read(path),{'one':data})
        else:
            add('one')
            with self.assertRaises(ValueError):
                add('one')
            add('two')
            self.assertEqual(set(storage.read(path)),{'one','two'})

    def tamper(self,i):
        orig=Path.write_bytes
        def changed(p,raw):
            return orig(p,raw+b' ' if p.name==['answer.py','_mission_driver.py'][i] else raw)
        with patch.object(Path,'write_bytes',changed),patch('execution.run_driver') as run:
            with self.assertRaisesRegex(ValueError,'staged source changed'):
                execution.assess({},'v',None,{'timeout':3},b'pass',lambda *args:None,bundle={'answer.py':'pass'})
            run.assert_not_called()

    @unittest.skipUnless(os.name=='nt','Windows replace sharing')
    def test_checkpoint_reader(self):
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        q.start()
        args=q.evidence(1,1)
        threads=[]
        def save(path,data):
            if data.get('pending'):
                f=path.open('rb')
                timer=threading.Timer(.085,f.close)
                threads.append(timer)
                timer.start()
            storage.save(path,data)
        with patch('mission.save',save),patch('execution.run_driver',wraps=execution.run_driver) as run:
            q.call('challenge',*args)
            self.assertEqual(len(threads),1)
            self.assertEqual(run.call_count,1)
        threads[0].join()
        self.assertEqual(q.call('finish'),'PASS')

    def audit(self,i):
        q=tc.Challenge()
        self.addCleanup(q.doCleanups)
        q.setUp()
        q.start()
        args=q.evidence(1,1)
        original=execution.run_driver
        def observed(*args):
            for _ in range(i+1):
                view=json.loads(q.call(['status','check','audit'][i%3]))
                self.assertEqual(view['attempt']['status'],'RUNNING')
            return original(*args)
        with patch('execution.run_driver',side_effect=observed) as run:
            q.call('challenge',*args)
            self.assertEqual(run.call_count,1)
        self.assertEqual(q.call('finish'),'PASS')


for name,count in [('retry',8),('lock',9),('index',3),('tamper',2),('audit',9)]:
    for i in range(count):
        setattr(Disk,'test_'+name+'_'+str(i),lambda self,n=name,i=i:getattr(self,n)(i))

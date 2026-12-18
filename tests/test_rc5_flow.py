"""Real CLI parser and disposable drivers. No live platform sessions."""
import json,os,sys,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
import test_challenge as tc
import test_execution as tx
import execution,mission

TEXT=['香港繁體','唔好走','简体中文','English','日本語','🌏','資料/test','a\nb','é','🚀漢字','e\u0301','✨']


class Flow(unittest.TestCase):
    def fixture(self,cls):
        q=cls()
        self.addCleanup(q.doCleanups)
        q.setUp()
        return q

    def ready(self,i):
        q=self.fixture(tc.Challenge)
        text=TEXT[i%len(TEXT)]
        driver="""import sys,json
ok=sys.flags.utf8_mode==1 and json.loads(sys.stdin.read())==%r
print(json.dumps({'測試':[int(ok),0,0]},ensure_ascii=False))
"""%text
        q.driver=q.base/'測試.py'
        q.driver.write_bytes(driver.encode())
        q.spec.update(sha256=mission.digest(driver.encode()),checks={'測試':dict(kind='tests',target=1)})
        q.start()
        args=q.evidence(1,text)
        return q,args

    def utf(self,i):
        q,args=self.ready(i)
        q.call('challenge',*args)
        self.assertEqual(q.call('finish'),'PASS')

    def drift(self,i):
        q,args=self.ready(i)
        if i>=4:
            q.call('challenge',*args)
        state=json.loads(q.call('audit'))
        item=list(state['proof'].values())+[state.get('challenge',{}).get('receipt',state['proof']['submit'])]
        path=Path(item[i%4]['file'])
        if i%2:
            path.unlink()
        else:
            path.write_bytes(b'changed')
        self.assertEqual(json.loads(q.call('status'))['integrity'],'changed')
        for action in ('check','audit','finish'):
            with self.assertRaises((ValueError,FileNotFoundError)):
                q.call(action)
        q.call('stop')

    def recovery(self,i):
        q,args=self.ready(i)
        save=mission.save
        def interrupt(path,state):
            if state['attempt']['status']!='RUNNING':
                raise KeyboardInterrupt
            save(path,state)
        with patch('mission.save',interrupt),self.assertRaises(KeyboardInterrupt):
            q.call('challenge',*args)
        state=mission.load_state(q.task/'state.json')
        self.assertIn('pending',state)
        if i<4:
            targets=[state['proof'][k] for k in ('submit','review','verify')]+state['execution_files'][-1:]
            Path(targets[i]['file']).write_bytes(b'changed')
            with self.assertRaises(ValueError):
                q.call('finish')
            q.call('stop')
        elif i<7:
            k=('id','event','result')[i-4]
            if k=='id':
                state['pending'][k]='old'
            elif k=='event':
                state['pending'][k]['round']=2
            else:
                state['pending'][k]['version']='wrong'
            mission.save(q.task/'state.json',mission.sealed(state))
            with self.assertRaises(ValueError):
                q.call('finish')
        else:
            with self.assertRaises(ValueError):
                q.call('challenge',*args)
            self.assertEqual(json.loads(q.call('check'))['attempt']['status'],'PASSED')
            self.assertEqual(q.call('finish'),'PASS')
            self.assertTrue(mission.load_state(q.task/'state.json')['history'][-2]['recovered'])

    def runner(self,i):
        host=i%2==0
        mode=i//2
        if host:
            q=self.fixture(tx.Execution)
            q.driver('print(\'{"x":{"ok":true}}\')')
            state=q.state
            def invoke():
                return execution.host_run(q.plan,state,q.home,state['proof']['submit']['sha256'])
        else:
            q,args=self.ready(i)
            def invoke():
                try:
                    q.call('challenge',*args)
                except ValueError as e:
                    self.assertIn('counterexample',str(e))
                return mission.load_state(q.task/'state.json')['challenge']
        actual=execution.run_driver
        clean=execution.tempfile.TemporaryDirectory.cleanup
        def cleanup(folder):
            clean(folder)
            if Path(folder.name).name.startswith('mission-assess-'):
                files=state['execution_files'] if host else mission.load_state(q.task/'state.json')['execution_files']
                self.assertTrue(files and all(Path(r['file']).is_file() for r in files))
                raise PermissionError(13,'locked')
        def run(cmd,*a):
            self.assertEqual(cmd[1:5],['-X','utf8','-I','-B'])
            if mode==0:
                return actual(cmd,*a)
            if mode==1:
                raise subprocess.TimeoutExpired(cmd,1)
            if mode==2:
                raise OSError('spawn')
            raw=[b'{}',b'\xff',b' '*65537,b'{"x":0,"x":1}',b'NaN'][mode-3]
            return subprocess.CompletedProcess(cmd,0,raw,b'')
        with patch('execution.run_driver',run),patch.object(execution.tempfile.TemporaryDirectory,'cleanup',cleanup):
            result=invoke()
        self.assertEqual(result['ok'],mode==0)
        if not host:
            state=mission.load_state(q.task/'state.json')
        self.assertEqual(len(state.get('cleanup_warnings',[])),1)

    @unittest.skipUnless(os.name=='nt','requires Windows cwd locking')
    def test_windows_lock(self):
        run=execution.run_driver
        for host,timeout in ((True,False),(False,False),(True,True),(False,True)):
            with self.subTest(host=host,timeout=timeout):
                q=self.fixture(tx.Execution) if host else None
                if host:
                    q.driver('print(\'{"x":{"ok":true}}\')')
                else:
                    q,args=self.ready(2)
                def locked(cmd,cwd,env,seconds,artifact=b''):
                    hold=subprocess.Popen([sys.executable,'-I','-c','input()'],cwd=cwd,
                                          stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
                    leases.append((hold,Path(cwd)))
                    if timeout:
                        return run([sys.executable,'-I','-c','import time; time.sleep(2)'],cwd,env,.2)
                    return run(cmd,cwd,env,seconds,artifact)
                leases=[]
                try:
                    with patch('execution.run_driver',locked):
                        if host:
                            q.state['proof']['submit']=mission.fileproof(q.home/'src')
                            execution.host_run(q.plan,q.state,q.home,q.state['proof']['submit']['sha256'])
                            state=q.state
                            result=json.loads(Path(state['execution_files'][-1]['file']).read_bytes())
                        else:
                            if timeout:
                                with self.assertRaisesRegex(ValueError,'counterexample'):
                                    q.call('challenge',*args)
                            else:
                                q.call('challenge',*args)
                            state=mission.load_state(q.task/'state.json')
                            result=state['challenge']
                    self.assertTrue(state.get('cleanup_warnings'))
                    self.assertEqual(result['ok'],not timeout)
                    if timeout:
                        self.assertEqual(result['error'],'timeout')
                    mission.recheck(state)
                finally:
                    for hold,folder in leases:
                        hold.communicate(input=b'\n',timeout=5)
                        if folder.exists():
                            folder.rmdir()

    def cross_segment(self,i):
        q=self.fixture(tc.Challenge)
        old=q.base/'previous'
        old.mkdir()
        mission.save(old/'plan.json',q.plan)
        pin=mission.digest((old/'plan.json').read_bytes())
        item=mission.fileproof(q.put('old',1))
        prior=dict(pin=pin,proof=dict(submit=item),retries=0,phase='PASS',
                   parent_id='parent',bridge_id='bridge',builders=['builder','past'],reviewers=['peer'])
        mission.save(old/'state.json',mission.sealed(prior))
        q.plan.update(previous=dict(dir=str(old),pin=pin,version=item['sha256']),independent=True)
        q.start()
        reviewer=['parent','bridge','builder','past',' parent ','owner2','peer','fresh'][i]
        if i<5:
            with self.assertRaisesRegex(ValueError,'past .* cannot review'):
                q.evidence(1,1,reviewer)
        else:
            q.call('challenge',*q.evidence(1,1,reviewer))
            self.assertEqual(q.call('finish'),'PASS')

    def coverage(self,i):
        state=dict(parent_id='p',builders=['b'],reviewers=['r','old'])
        prior=dict(parents={'prior'})
        ids=['p','b','r','old','prior']
        rows=[dict(source_id=k) for j,k in enumerate(ids) if i!=j]
        mission.mark_coverage(state,rows,prior,i!=6)
        self.assertEqual(state.get('missing_sources',[]),ids[i:i+1])
        self.assertEqual(bool(state.get('partial_cost')),i!=5)


for name,count in [('utf',12),('drift',8),('recovery',11),('runner',16),('coverage',7),('cross_segment',8)]:
    for i in range(count):
        setattr(Flow,'test_'+name+'_'+str(i),lambda self,n=name,i=i:getattr(self,n)(i))

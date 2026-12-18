import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
from evidence import compare, prepare
from features import impact
from quality import summarize
import mission
from contextlib import redirect_stdout
from io import StringIO


class Reliability(unittest.TestCase):
    def test_rules(self):
        self.assertTrue(compare(dict(kind='range',target=[1,2]),1))
        self.assertFalse(compare(dict(kind='range',target=[1,2]),3))
        self.assertFalse(compare(dict(kind='performance',target=5),[8,2]))
        self.assertTrue(compare(dict(kind='performance',target=4),[8,2]))
        self.assertFalse(compare(dict(kind='schema',target={'id':'int'}),{'id':True}))
        self.assertFalse(compare(dict(kind='delta',target=1),[4,6]))
        self.assertFalse(compare(dict(kind='mutation',target=3),[3,0,1]))
        self.assertFalse(compare(dict(kind='random',target=5),[0,0,0]))
        self.assertFalse(compare(dict(kind='visual',target='layout'),dict(verdict='FAIL',rubric='layout',reason='x')))
        with self.assertRaises(ValueError):
            prepare(dict(risk='R3',mode='lite'))

    def test_roles(self):
        r=dict(verified=True,task='1',role='reviewer',model='test',risk='R2',category='code',
               retries=0,ok=True,seconds=3)
        a,b=summarize([r,r|dict(role='builder',usd=1)])
        self.assertEqual(a['usd_per_success'],1)
        self.assertIsNone(b['usd_per_success'])
        with self.assertRaises(ValueError):
            summarize([r,r])

    def test_real_cycle(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d).resolve()
            here=Path.cwd()
            try:
                os.chdir(base)
                self.cycle(base)
            finally:
                os.chdir(here)

    def cycle(self,base):
        task=base/'task'
        pin=[]
        def cmd(action,*args):
            out=StringIO()
            with patch.object(sys,'argv',['mission',action,str(task),*pin,*map(str,args)]),redirect_stdout(out):
                mission.main()
            return out.getvalue().strip()
        def write(name,obj):
            f=base/name
            f.write_text(json.dumps(obj))
            return f
        rules={k:dict(kind=t,target=n,env='local') for k,t,n in
               [('suite','tests',1),('fault','mutation',3),('recovery','readback','restored')]}
        rules['suite']['format']='junit'
        cases={k:k for k in rules}
        plan=dict(mode='full',owner='maker',approved=True,scope='test',reply='yes',agreement='build',
                  risks=['core'],independent=True,cases=cases,contracts=rules,features=['a'],impact=impact(base,['a']))
        driver=base/'challenge.py'
        driver.write_text('import sys,json\nprint(json.dumps({"oracle":int(sys.stdin.read())*2}))')
        plan['challenge']=dict(approved=True,authorization='fixture',sha256=mission.digest(driver.read_bytes()),
                               timeout=5,checks=dict(oracle=dict(kind='range',target=[84,84])))
        pin.extend(['--pin',cmd('init','--plan',write('input',plan)).split()[1]])
        cmd('lock')
        version=cmd('submit','--file',write('item',42),'--method','cli').split()[1]
        ref=dict(pin=pin[1],version=version,round=1)
        for k,n in [('suite',1),('fault',3)]:
            write(task/k,dict(**ref,case=k,value=[n,0,0],env='local',source='runner',exit_code=0))
        xml=task/'tests.xml'
        xml.write_text('<testsuite><testcase name="ok"/></testsuite>')
        write(task/'suite',json.loads((task/'suite').read_text())|dict(report='tests.xml'))
        write(task/'recovery',dict(**ref,case='recovery',value='restored',source='readback',env='local'))
        checks=write('checks',dict(**ref,actual={k:dict(ok=True,observed=k,expected=k) for k in cases}))
        original=json.loads((task/'suite').read_text())
        for bad in [dict(exit_code=1),dict(executed=0),dict(status='FAIL'),dict(value=[0,0,0])]:
            write(task/'suite',original|bad)
            with self.assertRaises(ValueError):
                cmd('verify','--file',checks)
        write(task/'suite',original)
        valid=xml.read_bytes()
        for data in ('<testsuite/>','<testsuite tests="0"><testcase name="ok"/></testsuite>',
                     '<testsuites failures="1"><testsuite><testcase name="ok"/></testsuite></testsuites>','<testsuite><testcase name="ok"><skipped/></testcase></testsuite>',
                     '<testsuite failures="1"><testcase name="ok"/></testsuite>'):
            xml.write_text(data)
            with self.assertRaises(ValueError):
                cmd('verify','--file',checks)
        xml.write_bytes(valid)
        receipt=cmd('verify','--file',checks).split()[1]
        review=dict(**ref,reviewer='peer',independent=True,reproduction='fixture',verification=receipt,
                    verdict='PASS',unresolved=[],rechecked={k:'failed' for k in cases})
        with self.assertRaises(ValueError):
            cmd('review','--file',write('bad',review))
        review['rechecked']={k:dict(verdict='PASS',evidence='verified') for k in cases}
        cmd('review','--file',write('review',review))
        cmd('challenge','--reviewed',version,'--driver',driver)
        index=base/'.mission/regression/index.json'
        index.parent.mkdir(parents=True)
        write(index,{'new':dict(feature='a',test='new',status='verified')})
        with self.assertRaises(ValueError):
            cmd('finish')
        write(index,{})
        self.assertEqual(cmd('finish'),'PASS')

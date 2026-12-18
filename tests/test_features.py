import hashlib, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
from features import impact, bind, chart
from regression import register


class Features(unittest.TestCase):
    def test_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(impact(root,['login'])['unknown'],['login'])
            (root/'.mission/features').mkdir(parents=True)
            for key,deps in [('base',[]),('login',['base']),('stats',['login']),('other',['base'])]:
                (root/'.mission/features'/(key+'.md')).write_text('card')
                (root/key).write_bytes(b'code')
                register(root,'features',key,dict(status='verified',depends=deps,
                         files={key:hashlib.sha256(b'code').hexdigest()}))
            row=dict(feature='stats',test='test_once',status='verified',problem='duplicate',
                     reproduction='click twice',invariant='once',version='v1')
            register(root,'regression','001',row)
            with self.assertRaises(ValueError):
                register(root,'regression','001',row)
            (root/'stats').write_text('new')
            info=impact(root,['login'])
            self.assertEqual(info['stale'],['stats'])
            self.assertEqual(info['indirect'],['stats'])
            self.assertEqual(info['shared'],['base'])
            self.assertEqual(len(info['cards']),3)
            with self.assertRaises(ValueError):
                impact(root,['../other'])
            here=Path.cwd()
            try:
                os.chdir(root)
                plan=dict(features=['login'],impact=info)
                with self.assertRaises(ValueError):
                    bind(plan)
                bind(dict(plan,contracts={'reg-001':dict(kind='tests',test='test_once')}))
            finally:
                os.chdir(here)

    def test_flow(self):
        flow=dict(start='a',end=['c'],edges=[['a','go','b','x'],['b','ok','c','y']],
                  invariants=dict(first='x',second='y',third='y'))
        chart(flow,{'x','y'})
        for bad in [dict(end=['z']),dict(edges=flow['edges']*2),dict(invariants={})]:
            with self.assertRaises(ValueError):
                chart(flow|bad,{'x','y'})

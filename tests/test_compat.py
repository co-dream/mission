import sys,unittest,tempfile,json
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import compat


class Compat(unittest.TestCase):
    def test_upgrade(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            h=SimpleNamespace(name='codex',guide=None,root=root,version='1.0.0')
            m=root/'manifest'
            def status(mode='auto',required=False):
                return compat.probe('codex',mode,m,required,lambda _:h)['status']
            self.assertEqual(status(),'builtin')
            self.assertEqual(status('strict'),'blocked')
            self.assertEqual(status(required=True),'blocked')
            self.assertEqual(status('builtin',True),'blocked')
            self.assertEqual(len(compat.references()),17)
            for key in compat.references():
                path=root/('pstack-'+key)
                path.mkdir()
                (path/'SKILL.md').write_text(key)
            m.write_text(json.dumps(compat.snapshot(h)))
            self.assertEqual(status(),'compatible')
            self.assertEqual(status('builtin'),'builtin')
            h.version='2.0.0'
            self.assertEqual(status(),'builtin')
            h.version='1.0.0'
            (path/'SKILL.md').write_text('changed')
            self.assertEqual(status(),'builtin')
            path.rename(root/'pstack-next')
            self.assertEqual(status(),'builtin')
            m.write_text(json.dumps(compat.snapshot(h,{key:'next'})))
            self.assertEqual(status(),'compatible')
            with self.assertRaises(ValueError):
                compat.snapshot(h,{key:'../bad'})
            for host in compat.HOSTS:
                self.assertEqual(set(compat.read(compat.CORE/'compat'/(host+'.json'))['routes']),set(compat.references()))

import hashlib,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
import portable


class Copy(unittest.TestCase):
    def test_isolation(self):
        sha=lambda b: hashlib.sha256(b).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            old,new=root/'original',root/'copy'
            rel=Path('local/data/cc/work/gate')
            gate=new/rel
            gate.mkdir(parents=True)
            def setup(name):
                raw=json.dumps(dict(pin=sha(b'{}'),file=str(name),sha256=sha(b'ok'))).encode()
                (gate/'state.json').write_bytes(raw)
                (gate/'plan.json').write_bytes(b'{}')
                return [dict(dataset='data',host='cc',state_sha256=sha(raw),unique_refs=1)]
            f=gate/'proof'
            src=old/rel/f.name
            rows=setup(src)
            f.write_bytes(b'ok')
            self.assertEqual(portable.check(old,new,rows)['matched'],1)
            src.parent.mkdir(parents=True)
            src.write_bytes(b'ok')
            f.write_bytes(b'changed')
            self.assertIn('mismatch',str(portable.check(old,new,rows)['errors']))
            f.unlink()
            self.assertTrue(portable.check(old,new,rows)['errors'])
            self.assertTrue(portable.check(old,new,setup(src.parent/'..'/'gate'/'proof'))['errors'])
            try:
                f.symlink_to(src)
            except OSError:
                from unittest.mock import patch
                with patch.object(Path,'is_symlink',return_value=True):
                    self.assertTrue(portable.check(old,new,rows)['errors'])
            else:
                self.assertTrue(portable.check(old,new,rows)['errors'])

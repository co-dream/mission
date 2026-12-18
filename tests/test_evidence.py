import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import evidence as e
import mission


class Evidence(unittest.TestCase):
    def test_risk(self):
        p=dict(mode='full',independent=True,cases={'a':'ok'},risks=['write'])
        with self.assertRaises(ValueError):
            e.prepare(p)
        p['contracts']={'a':dict(kind='tests',target=1,env='local')}
        with self.assertRaises(ValueError):
            e.prepare(p)
        p['risks']=['integration']
        e.prepare(p)
        self.assertEqual(p['risk'],'R2')
        p['risks']=['core']
        with self.assertRaises(ValueError):
            e.prepare(p)

    def test_false_green(self):
        with self.assertRaises(ValueError):
            e.verify({'cases':{'x':'one row'}},{'actual':{'x':{'observed':'zero rows'}}},None)
        for value in ([0,0,0],[1,1,0],[True,0,0],[5,0,1]):
            self.assertFalse(e.compare(dict(kind='tests',target=1),value))
        self.assertFalse(e.compare(dict(kind='eq',target=1),True))

    def test_attachments(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref=dict(pin='pin',version='new',round=1)
            doc=dict(**ref,actual={'x':dict(observed='rec')})
            p=dict(contracts={'x':dict(kind='file',target=mission.digest(b'good'),env='native')})
            rec=dict(**ref,case='x',source='filesystem',env='native',value='item')
            (root/'item').write_bytes(b'good')
            for bad in [dict(version='old'),dict(env='mock'),dict(value='../item'),dict(case='y')]:
                (root/'rec').write_text(json.dumps(rec|bad))
                with self.assertRaises((ValueError,OSError)):
                    e.verify(p,doc,root)
            (root/'rec').write_text(json.dumps(rec))
            state=dict(attachments=e.verify(p,doc,root),evidence_root=d,proof={})
            mission.recheck(state)
            (root/'item').write_bytes(b'bad')
            with self.assertRaises(ValueError):
                mission.recheck(state)

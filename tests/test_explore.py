import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
from explore import explore


class Exploration(unittest.TestCase):
    def test_repeat(self):
        def replay(seq):
            for i in range(1,len(seq)):
                if seq[i-1:i+1]==('save','save'):
                    return i+1,'duplicate'
            return len(seq),None
        result=explore(['save','back','retry'],replay,271,200,50)
        self.assertEqual(result['reproduction'],['save','save'])
        self.assertEqual(result,explore(['save','back','retry'],replay,271,200,50))
        self.assertIsNone(explore(['back'],replay,1,50)['invariant'])
        with self.assertRaises(ValueError):
            explore(['save'],lambda seq:(0,None),1,50)

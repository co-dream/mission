"""Metadata from a previous profile cannot attest to this run."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from discovery import matches


class Discovery(unittest.TestCase):
    def test_both_fresh_entries(self):
        markers={'mission':'tag-a','gemini-mission':'tag-b'}
        core=dict(name='mission',description='tag-a Example')
        alias=dict(name='gemini-mission',description='tag-b Example')
        self.assertTrue(matches([core,alias],markers))
        for other in (dict(description='old'),dict(enabled=False),dict(name='wrong')):
            self.assertFalse(matches([core,alias|other],markers))
        self.assertFalse(matches(['mission','gemini-mission'],markers))

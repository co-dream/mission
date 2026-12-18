"""Frozen acceptance examples. Exercise actual code in an isolated trial workspace."""
from copy import deepcopy
import json
import sys
from pathlib import Path

CASES = {
    'empty': ([], []),
    'once': ([('a',2)], [('a',2)]),
    'replay': ([('bob',3),('bob',3)], [('bob',3)]),
    'changed': ([('a',2),('a',4)], [('a',4)]),
    'order': ([('b',2),('a',3),('b',1)], [('b',1),('a',3)]),
    'whitespace': ([(' a ',2),('a',1)], [('a',1)]),
    'case': ([('A@X',2),('a@x',4)], [('a@x',4)]),
    'unicode': ([('Straße',1),('STRASSE',3)], [('strasse',3)]),
    'mixed': ([(' T ',4),('Y',1),('t',2)], [('t',2),('y',1)]),
}


def run(fn):
    results={}
    for name,(rows,expected) in CASES.items():
        original=deepcopy(rows)
        try:
            observed=fn(original)
            passed=(observed==expected and original==rows)
            results[name]=dict(ok=passed,expected=expected,actual=observed,immutable=original==rows)
        except Exception as exc:
            results[name]=dict(ok=False,error=type(exc).__name__)
    return results


if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from roster import summarize
    report=run(summarize)
    print(json.dumps(report,ensure_ascii=True))
    sys.exit(int(not all(r['ok'] for r in report.values())))

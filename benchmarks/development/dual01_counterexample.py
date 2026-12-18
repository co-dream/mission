"""Pinned local DUAL01 fixture only. Run through mission challenge in its temporary folder."""
import hashlib,json,sys
from pathlib import Path

raw=sys.stdin.buffer.read()
if hashlib.sha256(raw).hexdigest() not in {
    '555b43477274839e13b861448dd85e6465c1460729e9cd3a7ed1213aaef97f8e',
    '43a6faa1375f91ec79aeab768f5b1042abd293305eee61d6dd32bc4b87879de6'
}:
    raise ValueError('unreviewed artifact')
bundle=json.loads(raw)
for name in ('legacy.py','slots.py'):
    Path(name).open('x',encoding='utf8').write(bundle[name])
sys.path.insert(0,'.')
from slots import free


class Count(int):
    """Same integer hash and equality semantics, but count equality operations."""
    comparisons=0
    __hash__=int.__hash__

    def __eq__(self,other):
        Count.comparisons+=1
        return int.__eq__(self,other)


out={}
for n in (256,512,1024):
    step=sys.hash_info.modulus
    items=[(Count(i*step),Count(i*step+1)) for i in range(n)]
    expected=[(i*step+1,(i+1)*step) for i in range(n)]
    if len(set(map(hash,items)))!=1:
        raise ValueError('invalid counterexample')
    Count.comparisons=0
    result=free(0,n*step,items)
    out['comparisons_'+str(n)]=Count.comparisons
    if result!=expected:
        raise ValueError('wrong gap list')
print(json.dumps(out))

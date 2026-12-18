"""Deterministic operation generator and bounded failure reduction for isolated adapters."""
from random import Random


def explore(actions, replay, seed, steps, budget=25):
    """replay starts fresh, returns (executed_count, violated_invariant_or_None).

    Only callers control the isolated adapter. No commands or credentials are read here.
    """
    if not actions or not 1<=steps<=1000 or not 0<=budget<=100:
        raise ValueError('invalid run bounds')
    rng=Random(seed)
    trace=[rng.choice(actions) for _ in range(steps)]

    def check(seq):
        count,failure=replay(tuple(seq))
        if type(count) is not int or not 1<=count<=len(seq):
            raise ValueError('invalid executed count')
        if failure is None and count!=len(seq):
            raise ValueError('partial execution')
        if failure is not None and not (isinstance(failure,str) and failure.strip()):
            raise ValueError('name the violated invariant')
        return count,failure

    count,broken=check(trace)
    shortest=trace[:count]
    trials=0
    width=len(shortest)//2
    while broken and width and trials<budget:
        for i in range(0,len(shortest),width):
            part=shortest[:i]+shortest[i+width:]
            if not part or trials>=budget:
                break
            trials+=1
            n,err=check(part)
            if err==broken:
                shortest=part[:n]
                break
        else:
            width//=2
            continue
        width=min(width,len(shortest)//2)
    return dict(seed=seed,executed=count,invariant=broken,trace=trace[:count],
                reproduction=shortest if broken else [],replays=trials)

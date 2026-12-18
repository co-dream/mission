"""Read-only Priors feed, local scoring and deterministic, constrained worker selection."""
from collections import defaultdict
from datetime import date, timedelta
import json
import math
import os
import re
from statistics import mean, median
from uuid import uuid4
from preferences import model_id


URL = 'https://mypriors.com/api/snapshot'
MIX = {
    'code': ['aa-terminalbench-v4-1','aa-frontiercode-2-0','bh-scale-swe-bench-pro-v2-full'],
    'agent': ['aa-terminalbench-v4-1','aa-automationbench-aa','bh-toolathlon-verified-2026-06-30'],
    'research': ['simpleqa-verified','aa-omniscience-accuracy','aa-hle-diamond'],
    'reasoning': ['aa-hle-diamond','aa-gpqa-diamond'],
    'writing': [], 'general': [],
}
POLICY = {'auto':(55,15,10,10,10), 'quality':(75,10,12,2,1),
          'economy':(40,5,10,15,30), 'manual':(55,15,10,10,10)}
HOSTS = ('codex','cc','gemini')
EFFORT = ('default','unknown','none','low','medium','high','xhigh','max','persistent')


def worker(row):
    host,model,effort = row['host'],model_id(row['model']),row['effort']
    if host not in HOSTS or effort not in EFFORT:
        raise ValueError('unknown host or effort')
    allowed={'codex':('gpt-','o1','o3','o4'),'cc':('claude-','opus','sonnet','haiku'),
             'gemini':('gemini-','claude-','gpt-')}
    if model!='unknown' and not model.startswith(allowed[host]):
        raise ValueError('model not supported on host')
    return '/'.join((host,model,effort))


def metric(x):
    if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=100:
        raise ValueError('metric outside 0..100')
    return x


def reduced(raw):
    s=raw['snapshot']
    day=date.fromisoformat(s['date'])
    if s['version']!=1 or day>date.today()+timedelta(days=1):
        raise ValueError('invalid snapshot')
    wanted={name for names in MIX.values() for name in names}
    tests={b['id'] for b in s['benchmarks'] if b['id'] in wanted and b['unit']=='percent'
           and b['higherIsBetter'] is True}
    variants={v['id']:v for v in s['variants']}
    grouped=defaultdict(lambda:defaultdict(list))
    for obs in s['observations']:
        k=obs['benchmarkId']
        if k not in tests or obs.get('estimated') or re.search('estimat|deprecat|imput',obs.get('note') or '',re.I):
            continue
        v=variants.get(obs['variantId'])
        if not v or v['effort'] not in EFFORT or obs.get('value') is None:
            continue
        try:
            name=model_id(v['modelId'])
        except ValueError:
            continue
        grouped[name+'@'+v['effort']][k].append(metric(obs['value']))
    if not grouped:
        raise ValueError('empty feed')
    return dict(date=s['date'],source=URL,
                measured={k:{test:median(vals) for test,vals in group.items()} for k,group in grouped.items()})


def urlopen(*args,**kwargs):
    from urllib.request import urlopen as fetch
    return fetch(*args,**kwargs)


def refresh(home):
    today=date.today()
    folder=home/'benchmarks'
    current=folder/(today.isoformat()+'.json')
    if current.is_file():
        return current
    with urlopen(URL,timeout=7) as response:
        raw=response.read(40000001)
    if len(raw)>40000000:
        raise ValueError('snapshot too large')
    snapshot=reduced(json.loads(raw))
    if today-date.fromisoformat(snapshot['date'])>timedelta(days=7):
        raise ValueError('outdated snapshot')
    folder.mkdir(parents=True,exist_ok=True)
    tmp=folder/(uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(snapshot),encoding='utf8')
    os.replace(tmp,current)
    return current


def cached(home):
    for f in sorted((home/'benchmarks').glob('????-??-??.json'),reverse=True):
        try:
            snap=json.loads(f.read_text(encoding='utf8'))
            if -1 <= (date.today()-date.fromisoformat(snap['date'])).days <= 7:
                return snap
        except (ValueError,OSError,KeyError,TypeError):
            continue
    return {'measured':{}}


def observed(candidate,category,snapshot):
    slug=candidate['model']
    # CLI spelling vs Priors canonical spelling, never change the effort.
    slug=re.sub(r'^(claude-(?:opus|sonnet|haiku)-\d+)-(\d+)$',r'\1.\2',slug)
    if slug.startswith('gemini-') and slug.endswith('-'+candidate['effort']):
        slug=slug[:-len(candidate['effort'])-1]
    key=slug+'@'+candidate['effort']
    values=snapshot['measured'].get(key,{})
    return {k:metric(values[k]) for k in MIX[category] if k in values}


def score(candidate,ctx,snapshot,history,tests):
    # Never penalise a worker for a tool outage or an unverified model identity.
    measurements=observed(candidate,ctx['category'],snapshot)
    attempts=[r for r in history if r['cause'] in ('model','none') and r['outcome'] in ('PASS','FAIL')]
    n=len(attempts)
    weights=(70,20,10) if n<3 else ((45,25,30) if n<10 else (20,25,55))
    signals=[]
    if measurements:
        signals.append((mean(measurements.values()), weights[0]*len(measurements)/len(MIX[ctx['category']])))
    if tests:
        signals.append((mean(tests),weights[1]*min(1,len(tests)/3)))
    if n>=3:
        successes=sum(1/(1+r['retries']*.25) for r in attempts if r['outcome']=='PASS')
        signals.append((100*(successes+1)/(n+2),weights[2]))
    strength=sum(w for _,w in signals)
    ability=(sum(s*w for s,w in signals)+50*max(0,100-strength))/100
    stats=[ability]+[metric(candidate.get(k,50)) for k in ('context','stability','speed','economy')]
    value=sum(a*b for a,b in zip(stats,ctx.get('custom_weights',POLICY[ctx.get('policy','auto')])))/100
    return dict(worker=worker(candidate),score=round(value,3),measured=measurements,
                history=n,tests=len(tests),confidence=round(strength,1))


def efficiency(rows):
    # Use comparable successful runs only. If any candidate lacks evidence,
    # keep the corresponding supplied prior for everyone.
    times=[x['seconds'] for x in rows if x['outcome']=='PASS' and x['seconds']]
    bills=[json.loads(x['cost']) for x in rows if x['outcome']=='PASS']
    costs=[float(x['usd']) for x in bills if x['usd'] is not None and
           len(x['models'])==1 and x['kind']=='平台報告']
    result={}
    if len(times)>=3:
        result['speed']=median(times)
    equivalents=[float(x['openrouter']['usd']) for x in bills if len(x['models'])==1
                 and x.get('openrouter',{}).get('usd') is not None]
    if len(equivalents)>=3:
        result['reference']=median(equivalents)
    if len(costs)>=3:
        result['economy']=median(costs)
    return result


def rank(ctx,snapshot,history,tests,table=None):
    eligible,excluded=[],{}
    def strings(values):
        if not isinstance(values,list) or any(not isinstance(v,str) or not v.strip() for v in values):
            raise ValueError('expected list of strings')
        return set(values)
    required=strings(ctx.get('requires',[]))
    unavailable=strings(ctx.get('unavailable',[]))
    if 'only' in ctx and (not isinstance(ctx['only'],str) or not ctx['only']):
        raise ValueError('manual target must be a worker key')
    if ctx.get('policy','auto') not in POLICY or ctx['category'] not in MIX:
        raise ValueError('invalid policy or category')
    for c in ctx.get('candidates',[]):
        key=worker(c)
        denied=[]
        if c.get('available') is not True or c.get('permitted') is not True:
            denied.append('permission/availability')
        if c.get('quota_ok') is not True or c.get('budget_ok') is not True:
            denied.append('quota/budget')
        if c['host']!=ctx['host'] and ctx.get('cross_host') is not True:
            denied.append('cross-host')
        if key in unavailable or c['model']=='unknown':
            denied.append('unavailable')
        if not required.issubset(strings(c.get('tools',[]))):
            denied.append('tools')
        if ctx.get('only') or ctx.get('policy')=='manual':
            if key!=ctx.get('only'):
                denied.append('manual')
        if denied:
            excluded[key]=denied
        else:
            eligible.append(c)
    eligible=[dict(c) for c in eligible]
    def relevant(c):
        return [x for x in history.get(worker(c),[]) if
                x['runtime']==c.get('runtime',ctx.get('runtime') if c['host']==ctx['host'] else None)]
    observed_costs=[efficiency(relevant(c)) for c in eligible]
    def normalize(field,values):
        baseline=median(values)
        for c,value in zip(eligible,values):
            c[field]=100*baseline/(baseline+value) if baseline+value else 50

    basis=None
    if len(eligible)>1:
        def comparable(key):
            return all(key in row for row in observed_costs)
        if comparable("speed"):
            normalize("speed",[row["speed"] for row in observed_costs])
        for field,label in (("economy","platform-history"),("reference","openrouter-history")):
            if comparable(field):
                normalize("economy",[row[field] for row in observed_costs])
                basis=label
                break
        else:
            import prices
            workload=ctx.get('expected_tokens',dict(prompt=1000,completion=250,input_cache_read=0,input_cache_write=0))
            if not isinstance(workload,dict):
                raise ValueError('expected_tokens needs a token breakdown')
            table=prices.load() if table is None else table
            quotes=[prices.quote(dict(workload,model=c['model']),table) for c in eligible]
            if all(quotes):
                normalize("economy",[float(q['usd']) for q in quotes])
                basis='openrouter-workload'
    # Simple jobs can favour cheaper eligible workers, never override fixed seats.
    if ctx.get('difficulty')=='simple' and ctx.get('policy')=='auto' and 'custom_weights' not in ctx:
        ctx=dict(ctx,custom_weights=[45,10,10,10,25])
    rows=[score(c,ctx,snapshot,relevant(c),tests.get(worker(c),[])) for c in eligible]
    if len(set(r['worker'] for r in rows))!=len(rows) or any(r['worker'] in excluded for r in rows):
        raise ValueError('ambiguous candidates')
    # No comparable evidence -> preserve pstack preference order, do not invent a winner.
    comparable=bool(rows) and all(r['confidence']>0 for r in rows)
    if comparable or (rows and all('economy' in c for c in eligible)):
        comparable=True
        rows.sort(key=lambda r:r['score'],reverse=True)
    return dict(selected=rows[0]['worker'] if rows else None,source_date=snapshot.get('date'),
                basis=('blocked' if not rows else 'single' if len(rows)==1 else 'weighted' if comparable else 'pstack-order'),
                ranked=rows,excluded=excluded,cost_basis=basis)

"""OpenRouter text-token reference rates. Only cost-update can fetch data."""
import argparse
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen
from uuid import uuid4

import preferences

URL = 'https://openrouter.ai/api/v1/models'
FIELDS = ('prompt','completion','input_cache_read','input_cache_write',
          'input_cache_write_1h','internal_reasoning')
PROVIDERS = {'openai','anthropic','google'}
LIMIT = 16 * 1024 * 1024


def path():
    return preferences.STATE/'openrouter.json'


def fetch():
    with urlopen(URL,timeout=15) as response:
        raw=response.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError('catalogue too large')
    return json.loads(raw,parse_float=Decimal)


def rates(values):
    result={}
    for key in FIELDS:
        if key in values:
            val=Decimal(str(values[key]))
            if not val.is_finite() or not 0<=val<=100 or val.as_tuple().exponent < -30:
                raise ValueError('invalid unit price')
            result[key]=str(val)
    if not {'prompt','completion'}<=result.keys():
        raise ValueError('missing input or output price')
    return result


def parse(raw):
    table={}
    count=0
    for row in raw['data']:
        name=row['id']
        if not re.fullmatch(r'(openai/(?:gpt-|o[134])|anthropic/claude-|google/gemini-)[\w.-]*',name):
            continue
        count+=1
        info=row['pricing']
        tiers=info.get('overrides',[])
        # Time-dependent prices cannot be reconstructed without request timestamps.
        if any('min_prompt_tokens' not in t or any(k.startswith('utc_') for k in t) for t in tiers):
            continue
        if name in table:
            raise ValueError('duplicate model')
        values=rates(info)
        values['tiers']=[]
        for t in tiers:
            threshold=t['min_prompt_tokens']
            if type(threshold)!=int or threshold<=0:
                raise ValueError('invalid context threshold')
            values['tiers'].append(dict(minimum=threshold,**rates(t)))
        if len({t['minimum'] for t in values['tiers']})!=len(tiers):
            raise ValueError('duplicate context threshold')
        values['tiers'].sort(key=lambda t:t['minimum'])
        table[name]=values
    if {k.split('/')[0] for k in table}!=PROVIDERS:
        raise ValueError('incomplete provider catalogue')
    return dict(source=URL,updated=datetime.now(timezone.utc).isoformat(),supported=count,rates=table)


def load(file=None):
    try:
        obj=json.loads((file or path()).read_text(encoding='utf8'))
        if not isinstance(obj,dict) or obj['source']!=URL or not isinstance(obj['rates'],dict) or not obj['rates']:
            return {}
        if type(obj['updated'])!=str or datetime.fromisoformat(obj['updated']).tzinfo is None:
            return {}
        return obj
    except (OSError,ValueError,KeyError,TypeError):
        return {}


def update():
    table=parse(fetch())
    previous=load().get('rates',{})
    if len(table['rates']) < 0.8*len(previous):
        raise ValueError('unexpected catalogue shrinkage, keeping previous rates')
    target=path()
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=target.with_name(uuid4().hex+'.tmp')
    try:
        tmp.write_text(json.dumps(table,sort_keys=True),encoding='utf8')
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return table


def status(table):
    updated=table.get('updated')
    stale=updated and datetime.now(timezone.utc)-datetime.fromisoformat(updated)>timedelta(days=30)
    return dict(source=URL,updated=updated,priced=len(table.get('rates',{})),
                supported=table.get('supported'),notice='Prices over 30 days old. Run mission cost-update.' if stale
                else '' if updated else 'No valid prices. Run mission cost-update.')


def resolve(model,table):
    if not isinstance(model,str):
        return None
    if model.startswith('claude-'):
        model=re.sub(r'^claude-(opus|sonnet|haiku|fable)-(\d+)-(\d+)$',r'claude-\1-\2.\3',model)
        vendor='anthropic'
    elif model.startswith('gemini-'):
        vendor='google'
    elif model.startswith(('gpt-','o1','o3','o4')):
        vendor='openai'
    else:
        return None
    key=vendor+'/'+model
    catalog=table.get('rates',{})
    if key not in catalog and vendor=='google':
        key=re.sub(r'-(low|medium|high|xhigh|max)$','',key)
    return key if key in catalog else None


def quantity(item):
    if not isinstance(item,dict) or not set(FIELDS[:4])<=item.keys():
        return None
    if type(item.get('aggregate',False))!=bool or not isinstance(item.get('model'),str):
        return None
    if item.keys()-set(FIELDS)-{'model','aggregate'}:
        return None
    counts=[item.get(k,0) for k in FIELDS]
    if not all(type(x)==int and 0<=x<=10**15 for x in counts):
        return None
    return sum(counts)


def quote(item,table):
    if quantity(item) is None:
        return None
    name=resolve(item.get('model'),table)
    if not name:
        return None
    try:
        base=table['rates'][name]
        units=rates(base)
        size=sum(item.get(k,0) for k in FIELDS if k=='prompt' or k.startswith('input_'))
        for tier in base['tiers']:
            if size>=tier['minimum']:
                if item.get('aggregate'):
                    return None
                units.update(rates(tier))
        if units.get('internal_reasoning',units['completion'])!=units['completion'] and 'internal_reasoning' not in item:
            return None
        units.setdefault('internal_reasoning',units['completion'])
        cost=sum((Decimal(units[k])*item[k] for k in FIELDS if item.get(k)),Decimal(0))
        return dict(id=name,unit_usd=units,usd=str(cost))
    except (KeyError,TypeError,ValueError,InvalidOperation):
        return None


def estimate(rows,complete,table):
    lines=[]
    total=Decimal(0)
    count=0
    token_ok=complete
    known=False
    for key,row in rows.items():
        if 'included_in' in row:
            continue
        items=row.get('tokens')
        if not items or not isinstance(items,list):
            complete=token_ok=False
            continue
        required=set(row['models'])
        for other in rows.values():
            if other.get('included_in')==key:
                required.update(other['models'])
        supplied={x.get('model') for x in items if quantity(x) is not None}
        if required!=supplied or row.get('tokens_incomplete'):
            complete=token_ok=False
        for item in items:
            n=quantity(item)
            if n is None or item.get('model') not in required:
                complete=token_ok=False
                continue
            count+=n
            result=quote(item,table)
            if result is None:
                complete=False
            else:
                known=True
                total+=Decimal(result['usd'])
            lines.append(dict(scope=key,usage=item,price=result))
    return dict(**status(table),lines=lines,tokens=count if token_ok else None,known_tokens=count,
                usd=str(total) if complete and known else None,known_usd=str(total) if known else None)


def saved_cost(root):
    import hashlib
    if not (root/'cost.json').is_file():
        raise ValueError('No saved cost receipt. Check the task and cost display setting.')
    result=json.loads((root/'cost.json').read_bytes())
    pending=result.pop('deferred',None)
    if pending is not None:
        file=root/'prices.json'
        locked=result.get('price_hash')
        if locked and hashlib.sha256(file.read_bytes()).hexdigest()!=locked:
            raise ValueError('price snapshot modified')
        result['openrouter']=estimate(**pending,table=load(file) if locked else {})
    return result


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('action',choices=['cost-update','cost-status','cost'])
    parser.add_argument('task',type=Path,nargs='?')
    args=parser.parse_args()
    if bool(args.task)!=(args.action=='cost'):
        parser.error('only cost takes a task directory')
    if args.action=='cost':
        result=saved_cost(args.task)
    else:
        result=status(update() if args.action=='cost-update' else load())
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError,InvalidOperation,AttributeError) as exc:
        sys.exit('BLOCKED: '+str(exc))

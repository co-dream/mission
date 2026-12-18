"""Summarize verified role samples locally, never feed these scores into ranking."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
from evidence import number, need


def summarize(rows):
    groups=defaultdict(list)
    seen=set()
    for row in rows:
        if row.get('verified') is not True:
            continue
        key=(row['task'],row['role'],row['model'])
        need(all(type(x) is str and x.strip() for x in key) and key not in seen,'invalid or duplicate sample')
        seen.add(key)
        need(row['role'] in ('builder','reviewer') and row['risk'] in ('R0','R1','R2','R3'),'group')
        need(type(row['ok']) is bool and type(row['retries']) is int and row['retries']>=0,'outcome')
        for field in ('seconds','usd'):
            x=row.get(field)
            need(x is None or (number(x) and x>=0),'invalid metric')
        groups[row['role'],row['model'],row['risk'],row['category']].append(row)
    result=[]
    for (role,model,risk,category),items in sorted(groups.items()):
        n=len(items)
        wins=sum(i['ok'] for i in items)
        usd=[i['usd'] for i in items if i.get('usd') is not None]
        seconds=[i['seconds'] for i in items if i.get('seconds') is not None]
        result.append(dict(role=role,model=model,risk=risk,category=category,n=n,correct=wins,
                           first_pass=sum(i['ok'] and not i['retries'] for i in items),
                           retries=sum(i['retries'] for i in items),
                           median_seconds=median(seconds) if len(seconds)==n else None,
                           usd_per_success=sum(usd)/wins if len(usd)==n and wins else None))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('samples',type=Path)
    print(json.dumps(summarize(json.loads(p.parse_args().samples.read_text(encoding='utf-8-sig'))),indent=2))

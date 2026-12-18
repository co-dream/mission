"""Typed acceptance contracts. Never run commands from plans or attachments."""
from storage import digest,unique_fields as unique
import json
import math
from pathlib import Path

SOURCES = dict(eq='capture', range='capture', delta='readback', readback='readback',
               tests='runner', ui='browser', source='primary', file='filesystem',
               golden='filesystem', schema='capture', performance='timer',
               visual='review', human='review', mutation='runner', random='runner')
LEVELS = {'text':0, 'local':1, 'write':2, 'integration':2, 'external':2,
          'payment':3, 'permission':3, 'migration':3, 'core':3}


def need(condition, msg):
    if not condition:
        raise ValueError(msg)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def number(x):
    return type(x) is int or (type(x) is float and math.isfinite(x))


def canonical(x):
    return json.dumps(x, allow_nan=False, sort_keys=True, ensure_ascii=False)


def check_rule(rule):
    kind, target = rule['kind'], rule['target']
    need(set(rule)<= {'kind','target','env','test','format'},'unknown contract fields')
    if 'format' in rule:
        need(kind=='tests' and rule['format']=='junit','unknown test format')
    if 'test' in rule:
        need(kind in ('tests','human') and isinstance(rule['test'],str) and rule['test'].strip(),'invalid test id')
    need(kind in SOURCES and rule['env'] in ('local','mock','preview','native','production'),
         'invalid kind or environment')
    canonical(target)
    if kind in ('tests','mutation','random'):
        need(type(target) is int and target > 0, 'positive test minimum required')
    elif kind == 'range':
        need(isinstance(target,list) and len(target)==2 and all(map(number,target))
             and target[0]<=target[1], 'invalid range')
    elif kind == 'delta':
        need(number(target), 'invalid delta')
    elif kind == 'performance':
        need(number(target) and target > 0, 'need minimum speedup')
    elif kind == 'schema':
        need(isinstance(target,dict) and target and
             all(t in ('str','list','dict','int','bool','float') for t in target.values()), 'schema')
    elif kind in ('golden','file'):
        need(isinstance(target,str) and len(target)==64 and
             all(c in '0123456789abcdef' for c in target), 'need locked SHA256')
    elif kind in ('human','visual'):
        need(isinstance(target,str) and target.strip(), 'need rubric')


def prepare(plan):
    flags = plan.get('risks', ['local'])
    need(type(flags) is list and flags and all(f in LEVELS for f in flags), 'risk flags')
    level = max([2 if plan['mode']=='full' else 0] + [LEVELS[f] for f in flags])
    rules = plan.get('contracts', {})
    need(isinstance(rules,dict) and (not rules or rules.keys()==plan['cases'].keys()),
         'contracts must cover all cases')
    for rule in rules.values():
        check_rule(rule)
    kinds = {r['kind'] for r in rules.values()}
    if level >= 2:
        need(plan['independent'] and 'tests' in kinds, 'R2+ requires independent regression tests')
    if {'write','payment','migration'} & set(flags):
        need(kinds & {'readback','delta','file','golden'}, 'missing readback')
    if level == 3:
        need('mutation' in kinds and rules.get('recovery',{}).get('kind') in ('readback','file','golden','ui','delta'), 'R3 requires mutation and recovery')
    if kinds & {'visual','human'}:
        need(plan['independent'], 'manual verdict needs independent review')
    need(plan.get('risk','R'+str(level))=='R'+str(level),'declared risk conflicts with flags')
    plan['risk'] = 'R'+str(level)


def compare(rule, value):
    kind, target = rule['kind'], rule['target']
    canonical(value)
    if kind == 'range':
        return number(value) and target[0]<=value<=target[1]
    if kind in ('delta','performance'):
        if not (type(value) is list and len(value)==2 and all(map(number,value))):
            return False
        a,b = value
        if kind=='delta':
            from decimal import Decimal
            from fractions import Fraction
            # Use exact ratios so a small operand never rounds away.
            a,b,target=(Fraction(Decimal(str(n))) for n in (a,b,target))
            return b-a==target
        return a>0 and b>0 and a/b>=target
    if kind in ('tests','mutation','random'):
        return (type(value) is list and len(value)==3 and
                all(type(n) is int and n>=0 for n in value)
                and value[0]>=target and value[1:]==[0,0])
    if kind == 'schema':
        return isinstance(value,dict) and all(k in value and type(value[k]).__name__==v
                                              for k,v in target.items())
    if kind in ('visual','human'):
        return (isinstance(value,dict) and value.get('verdict')=='PASS'
                and value.get('rubric')==target and isinstance(value.get('reason'),str)
                and bool(value['reason'].strip()))
    return canonical(value)==canonical(target)


def capture(root, relative, files):
    base = root.resolve()
    path = (base / relative).resolve(strict=True)
    need(not Path(relative).is_absolute() and path.is_relative_to(base)
         and path.is_file() and ':' not in relative, 'use task-local files')
    data = path.read_bytes()
    need(data.strip(), 'empty attachment')
    files.append(dict(file=str(path),sha256=digest(data),relative=relative))
    return data


def junit(raw, test=None):
    from xml.etree import ElementTree
    need(b'<!' not in raw and b'\x00' not in raw, 'use plain UTF-8 JUnit XML')
    try:
        tree=ElementTree.fromstring(raw.decode('utf-8-sig'))
    except ElementTree.ParseError as exc:
        raise ValueError('malformed JUnit') from exc
    need(tree.tag in ('testsuites','testsuite'),'unexpected runner output')
    for suite in tree.iter():
        if suite.tag not in ('testsuite','testsuites'):
            continue
        if 'tests' in suite.attrib:
            need(int(suite.get('tests'))==sum(1 for _ in suite.iter('testcase')),'suite count differs')
        for attr in ('errors','failures','skipped','disabled'):
            need(int(suite.get(attr,'0'))==0,'failed or skipped suite')
    rows=list(tree.iter('testcase'))
    need(not any(n.tag in ('failure','error','skipped') for n in tree.iter()),'nonpassing test')
    need(rows and all(row.get('name') and row.get('status','run') in ('run','passed','pass')
                      and row.get('result','completed') in ('completed','passed')
                      for row in rows),'empty, skipped or failed test')
    need(not test or any(row.get('name')==test for row in rows),'required test not run')
    return [len(rows),0,0]


def verify(plan, doc, root):
    files = []
    rules = plan.get('contracts', {})
    for key, row in doc['actual'].items():
        if not rules:
            need(row['observed']==plan['cases'][key], 'literal mismatch, use a typed contract')
            continue
        rule = rules[key]
        rec = json.loads(capture(root,row['observed'],files).decode('utf-8-sig'),object_pairs_hook=unique)
        need(all(rec[k]==doc[k] for k in ('pin','version','round')) and type(rec['round']) is int
             and rec['case']==key and rec['env']==rule['env']
             and rec['source']==SOURCES[rule['kind']], 'wrong evidence identity: '+key)
        fields={'pin','version','round','env','case','source','value'}
        if rec['source']=='runner':
            fields.add('exit_code')
            need(type(rec.get('exit_code')) is int and rec['exit_code']==0,'runner did not exit cleanly')
        if rule.get('format')=='junit':
            fields.add('report')
            need(junit(capture(root,rec['report'],files),rule.get('test'))==rec['value'],'runner counts differ')
        if 'test' in rule:
            fields.add('test')
            need(rec['test']==rule['test'],'wrong regression test')
        need(set(rec)==fields, 'unexpected receipt fields')
        value = rec['value']
        if rule['kind'] in ('file','golden'):
            capture(root,value,files)
            value=files[-1]['sha256']
        need(compare(rule,value), 'failed evidence: '+key)
    return files

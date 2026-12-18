"""Local, bounded Mission learning. No subprocess, provider calls or policy edits."""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from uuid import uuid4

from ranking import cached, refresh, rank, worker, MIX, HOSTS

from preferences import STATE, restrict
HOME=STATE/'learning'
# Only these reviewed technical patterns can cross project boundaries.
COMMON={
 'python-runtime':('找不到 python 命令','先查當前 PATH，核對宿主提供嘅 Python 路徑。'),
 'sandbox-read':('讀取受限','先核對授權同原生工具可讀範圍，無權限就停。'),
 'cache-drift':('舊快取缺失','切換前核對備份、舊路徑及雜湊，唔覆蓋仍可用版本。'),
 'profile':('預設 profile 未登入','核對本輪獲授權嘅 profile 同插件狀態。'),
 'worker-proof':('派工核對','用獨立樣本、派工 ID 同回傳結果驗證。'),
 'missing-cost':('用量不完整','分開列出已知部分，唔將缺項當零。'),
}
CAUSE={'none','model','tool','environment','workflow','input','unknown'}
STATES={'Observed','Candidate','Verified','Mature','Recheck','Archived'}


def hash_id(s):
    return hashlib.sha256(s.encode()).hexdigest()


def scope(ctx):
    # The target project is bound at lock time. Store no path in the database.
    project=Path(ctx['project'])
    if not project.is_absolute() or not project.is_dir():
        raise ValueError('project directory required')
    return hash_id(os.path.normcase(str(project.resolve())))


def iso():
    return datetime.now(timezone.utc).isoformat()


def plain(s):
    if (not isinstance(s,str) or not 1<=len(s)<=150 or
        re.search(r'[/\\@<>\x00-\x1f\x7f]|\d{7,}|[A-Za-z0-9_-]{24,}|(?:customer|confidential|private key|客戶|私人)|(?:password|token|secret|api.key|密碼|金鑰|bearer|sk-)',s,re.I)):
        raise ValueError('use a short anonymised technical description')
    s.encode('utf8')  # reject lone surrogates before SQLite binding
    return s


def db(home,write=False):
    path=home/'mission.db'
    if not write:
        con=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=6)
        con.execute('pragma query_only=on')
    else:
        home.mkdir(parents=True,exist_ok=True)
        con=sqlite3.connect(path,timeout=10)
        con.executescript("""
        CREATE TABLE IF NOT EXISTS runs(
          task TEXT PRIMARY KEY, project TEXT, category TEXT, difficulty TEXT,
          worker TEXT, runtime TEXT, outcome TEXT, cause TEXT, retries INTEGER,
          seconds REAL, cost TEXT, evidence TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS lessons(
          task TEXT, fingerprint TEXT, project TEXT, category TEXT, host TEXT, dependency TEXT,
          version TEXT, topic TEXT, problem TEXT, remedy TEXT, verdict TEXT, challenged INTEGER,
          created TEXT, PRIMARY KEY(task,fingerprint));
        CREATE INDEX IF NOT EXISTS related ON lessons(project,category,host,created);
        CREATE INDEX IF NOT EXISTS performance ON runs(project,category,difficulty,created);
        CREATE TABLE IF NOT EXISTS exams(
          project TEXT, category TEXT, worker TEXT, sample TEXT, score INTEGER, created TEXT,
          PRIMARY KEY(project,category,worker,sample));
        """)
    con.row_factory=sqlite3.Row
    return con


def write_text(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(uuid4().hex+'.tmp')
    tmp.write_text(text,encoding='utf8')
    os.replace(tmp,path)


def environment(ctx):
    runtime=ctx.get('runtime','unknown')
    if not re.fullmatch(r'[A-Za-z0-9._+-]{1,55}',runtime):
        raise ValueError('invalid platform version')
    return runtime


def version(ctx,dependency):
    if dependency=='model':
        return worker(ctx)
    if dependency=='runtime':
        return environment(ctx)
    return worker(ctx)+'+'+environment(ctx)


def lesson(row,ctx,project,task,outcome,now):
    name=row['topic']
    if not re.fullmatch('[a-z][a-z0-9-]{1,39}',name):
        raise ValueError('use a generic topic code')
    if row.get('common') is True:
        problem,remedy=COMMON[name]
        if ctx.get('enable_share',True):
            project='shared'
    else:
        problem,remedy=plain(row['problem']),plain(row['remedy'])
    dep=row.get('dependency','both')
    verdict=row['verdict']
    if dep not in ('runtime','model','both') or verdict not in ('worked','observed','counter','obsolete'):
        raise ValueError('invalid lesson')
    if verdict in ('worked','obsolete') and outcome!='PASS':
        verdict='observed'
    key=hash_id(json.dumps([project,ctx['category'],ctx['host'],dep,version(ctx,dep),name,problem,remedy]))
    return (task,key,project,ctx['category'],ctx['host'],dep,version(ctx,dep),name,problem,
            remedy,verdict,int(row.get('challenged') is True),now)


def summarize(group,ctx):
    last=group[-1]
    current=version(ctx,last['dependency'])
    successes=[]
    status='Observed'
    for row in group:
        if row['verdict']=='obsolete':
            status='Archived'
            successes=[]
        elif row['version']!=current or row['verdict']=='counter':
            status='Recheck'
            successes=[]
        elif row['verdict']=='worked':
            successes.append(row)
            status='Candidate'
            if len(successes)>=3:
                status='Verified'
            if len(successes)>=5 and any(x['challenged'] for x in successes):
                status='Mature'
    if status!='Archived' and (last['version']!=current or 'unknown' in current or
            date.fromisoformat(last['created'][:10])<date.today()-timedelta(days=90)):
        status='Recheck'
    return dict(id=last['fingerprint'],topic=last['topic'],problem=last['problem'],
                remedy=last['remedy'],status=status,successes=len(successes),
                cases=len(group),version=last['version'],updated=last['created'],
                evidence=last['task'],shared=last['project']=='shared')


def cards(con,ctx,project):
    groups=defaultdict(list)
    for x in con.execute("""SELECT * FROM lessons WHERE project IN (?, 'shared')
                        AND category=? AND host=? ORDER BY created,rowid""",
                        (project,ctx['category'],ctx['host'])):
        if x['project']=='shared' and not ctx.get('enable_share',True):
            continue
        groups[x['fingerprint']].append(x)
    return [summarize(v,ctx) for v in groups.values()]


def publish(home,card):
    folder={'Archived':'archive','Mature':'patterns'}.get(card['status'],'experience')
    name=card['id']+'.md'
    body=('# {topic} · {status}\n\n問題：{problem}\n\n做法：{remedy}\n\n'
          '適用版本：{version}  \n成功 {successes} 次，獨立任務 {cases} 次  \n'
          '最近任務：{evidence}  \n更新：{updated}\n\n只供參考，唔授予權限。\n').format(**card)
    write_text(home/folder/name,body)
    for other in ('archive','patterns','experience'):
        old=home/other/name
        if other!=folder and old.is_file():
            write_text(old,'已移至 '+folder+'/'+name+'\n')
    proposal=home/'proposals'/name
    if card['cases']>=3 or proposal.exists():
        actionable=card['status'] in ('Verified','Mature')
        note=('建議將上述做法加入事前檢查。' if actionable else '暫停採納，先覆核版本或反例。')
        write_text(proposal,body+'\n'+note+' 改程式或規則須 用戶 另行批准。\n')


def validate_report(ctx,data,bill,routed=False):
    fields=('host','model','effort','runtime')
    info=data.get('actual',{})
    if not isinstance(info,dict) or info and not all(isinstance(info.get(k),str) and info[k].strip() for k in fields):
        raise ValueError('supply complete worker identity')
    if info:
        environment(info)
        worker(info)
    if data.get('cause','unknown') not in CAUSE:
        raise ValueError('invalid cause or difficulty')
    if not routed and data.get('verified_model') is True and info.get('model',ctx['model']) not in bill['models']:
        raise ValueError('model identity does not match usage')
    return ctx | {k:info[k] for k in fields if k in info}


def record(home,task,ctx,data,outcome,retries,evidence,seconds,table=None,*,skip_invalid=False,bill=None):
    project=scope(ctx)
    if ctx['category'] not in MIX or outcome not in ('PASS','FAIL','BLOCKED','STOPPED'):
        raise ValueError('unknown outcome or category')
    if bill is None:
        from billing import receipt
        bill=receipt(data,table)
    actual=validate_report(ctx,data,bill)
    who=worker(actual)
    cause=data.get('cause','none' if not retries and outcome=='PASS' else 'unknown')
    difficulty=ctx.get('difficulty','standard')
    if difficulty not in ('simple','standard','hard'):
        raise ValueError('invalid cause or difficulty')
    if data.get('verified_model') is not True or actual['model']=='unknown':
        who=actual['host']+'/unknown/unknown'
        actual.update(model='unknown',effort='unknown')
    now=iso()
    notes=[]
    entries=data.get('lessons',[])
    if not isinstance(entries,list) or (not skip_invalid and len(entries)>12):
        if not skip_invalid:
            raise ValueError('invalid lesson list or too many lessons')
        print('LESSON SKIPPED: invalid list or too many lessons',file=sys.stderr)
        entries=entries if isinstance(entries,list) else []
    for i,row in enumerate(entries):
        if len(notes)>=12:
            print('LESSON SKIPPED: limit reached',file=sys.stderr)
            break
        try:
            note=lesson(row,actual,project,task,outcome,now)
            if not any(n[1]==note[1] for n in notes):
                notes.append(note)
        except (ValueError,TypeError,KeyError,AttributeError):
            if not skip_invalid:
                raise
            print(f'LESSON SKIPPED: invalid entry {i+1}',file=sys.stderr)
    with closing(db(home,True)) as con, con:
        con.execute('BEGIN IMMEDIATE')
        existing=con.execute('SELECT evidence FROM runs WHERE task=?',(task,)).fetchone()
        if existing and existing[0]!=evidence:
            raise ValueError('task already archived with different evidence')
        # Never copy per-request scope IDs into reusable learning history.
        stored=dict(bill,openrouter={'usd':bill['openrouter']['usd']})
        stored.pop('deferred',None)
        if ctx.get('cost_display')=='off':
            stored=dict(models=bill['models'],usd=None,openrouter={'usd':None})
        con.execute('INSERT OR IGNORE INTO runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (task,project,ctx['category'],difficulty,who,environment(actual),
                     outcome,cause,retries,seconds,json.dumps(stored,ensure_ascii=False),evidence,now))
        con.executemany('INSERT OR IGNORE INTO lessons VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',notes)
        changed={n[1] for n in notes}
        for card in cards(con,actual,project):
            if card['id'] in changed:
                publish(home,card)
    return bill


def exam(home,ctx,suite):
    project=scope(ctx)
    key=worker(suite)
    if ctx['category'] not in MIX or suite.get('verified') is not True:
        raise ValueError('verified blind results required')
    results={}
    for case in suite['cases']:
        sample=hash_id(json.dumps([case['input'],case['expected']],sort_keys=True))
        results[sample]=100*int(json.dumps(case['actual'],sort_keys=True)==json.dumps(case['expected'],sort_keys=True))
    if not results or len(results)!=len(suite['cases']):
        raise ValueError('empty or duplicated suite')
    with closing(db(home,True)) as con, con:
        con.executemany('INSERT OR IGNORE INTO exams VALUES(?,?,?,?,?,?)',
                        [(project,ctx['category'],key,k,v,iso()) for k,v in results.items()])
        write_text(home/'evaluations'/(hash_id(project+key+ctx['category'])+'.json'),
                   json.dumps(dict(worker=key,results=results)))
    return dict(count=len(results),score=sum(results.values())/len(results))


def advise(home,ctx,table=None):
    project=scope(ctx)
    if ctx['host'] not in HOSTS or ctx['category'] not in MIX:
        raise ValueError('invalid context')
    history,tests=defaultdict(list),defaultdict(list)
    related=[]
    since=(date.today()-timedelta(days=90)).isoformat()
    if ctx.get('enable_learning',True) and (home/'mission.db').exists():
        with closing(db(home)) as con:
            for r in con.execute('SELECT * FROM runs WHERE project=? AND category=? AND difficulty=? AND created>=?',
                    (project,ctx['category'],ctx.get('difficulty','standard'),since)):
                if 'unknown' not in r['worker'] and r['runtime']!='unknown':
                    history[r['worker']].append(r)
            for r in con.execute('SELECT * FROM exams WHERE project=? AND category=? AND created>=?',
                    (project,ctx['category'],since)):
                tests[r['worker']].append(r['score'])
            related=cards(con,ctx,project)
    topics=set(ctx.get('topics',[]))
    matches=[c for c in related if c['topic'] in topics and c['status'] not in ('Archived','Recheck','Observed')]
    matches.sort(key=lambda x:(x['successes'],x['updated']),reverse=True)
    unique={}
    for card in matches:
        unique.setdefault(card['topic'],card)
    current=set(unique)
    pending={c['topic'] for c in related if c['topic'] in topics-current and c['status']=='Recheck'}
    return dict(routing=rank(ctx,cached(home),history,tests,table),lessons=list(unique.values())[:3],
                recheck=sorted(pending)[:3])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['suggest','evaluate','refresh','report'])
    parser.add_argument('file',type=Path,nargs='?')
    a=parser.parse_args()
    if a.action=='refresh':
        print(refresh(HOME))
        return
    data=json.loads(a.file.read_text(encoding='utf-8-sig'))
    if a.action=='report':
        from billing import receipt
        print(receipt(data)['summary'])
        return
    from preferences import policy
    ctx=policy(data['context'] if a.action=='evaluate' else data)
    if ctx.get('project')=='.': ctx['project']=str(Path.cwd().resolve())
    if a.action=='evaluate' and not ctx['enable_learning']:
        raise ValueError('learning disabled')
    answer=exam(storage(ctx),ctx,data['suite']) if a.action=='evaluate' else advise(storage(ctx),ctx)
    print(json.dumps(answer,ensure_ascii=True))



def storage(ctx):
    if ctx.get("local") is not True:
        return HOME
    scope(ctx)
    project = Path(ctx["project"]).resolve()
    home = project / "local" / "Mission" / "learning"
    if not home.resolve().is_relative_to(project):
        raise ValueError("local storage outside project")
    return home


def opening(root,ctx,table=None):
    """Called once at lock, never from read-only status/audit."""
    ctx=restrict(ctx)
    if ctx.get('public_data') is True:
        try:
            refresh(storage(ctx))
        except Exception as error:
            print('Priors unavailable: '+type(error).__name__,file=sys.stderr)
    if ctx.get('cost_display')=='off':
        advice=advise(storage(ctx),ctx,table)
    else:
        import prices
        file=root/'prices.json'
        table=prices.load() if table is None else table
        if not file.exists() or json.loads(file.read_text(encoding='utf8'))!=table:
            write_text(file,json.dumps(table,sort_keys=True))
        advice=advise(storage(ctx),ctx,table)
        advice.update(prices=prices.status(table),price_hash=hashlib.sha256(file.read_bytes()).hexdigest())
    write_text(root/'advice.json',json.dumps(advice,ensure_ascii=False,indent=2))


def closing_report(root,plan,state,phase,report=None):
    ctx=plan.get('learning')
    if not ctx or phase=='STOPPED':
        return
    ctx=restrict(ctx)
    data={}
    if report is not None:
        raw=report.read_bytes()
        if state.get('report_hash') and hashlib.sha256(raw).hexdigest()!=state['report_hash']:
            raise ValueError('use original report')
        data=json.loads(raw.decode('utf-8-sig'))
    suite=data.pop('suite',None)
    if not data.get('usage'):
        data['usage']=[dict(id='parent',models=[ctx['model'] if ctx.get('parent_verified') is True else 'unknown'])]
    if plan.get("protocol") in ("2.1","2.2","2.3","2.4") and state.get("ticket"):
        if state.get("verified_usage"):
            data["usage"] = state["verified_usage"]

        data["verified_model"]=False  # mixed parent/worker result
    if state.get('partial_cost'):
        data['complete']=False
    mode=ctx.get('cost_display','on-demand')
    if mode!='off':
        mode=plan.get('cost_display',mode) if plan.get('protocol')=='2.4' else 'always'
    ctx['cost_display']=mode
    table={}
    if mode=='off':
        if not ctx.get('enable_learning',True):
            return
        bill=dict(models=sorted({m for row in data['usage'] for m in row['models']}),usd=None,openrouter={'usd':None})
    else:
        import prices
        from billing import receipt
        price_file=root/'prices.json'
        locked=state.get('price_hash')
        if not locked and (root/'advice.json').exists():
            locked=json.loads((root/'advice.json').read_text(encoding='utf8')).get('price_hash')
        if locked and (not price_file.exists() or hashlib.sha256(price_file.read_bytes()).hexdigest()!=locked):
            raise ValueError('price snapshot modified')
        table=prices.load(price_file) if locked and mode!='on-demand' else {}
        cost=root/'cost.json'
        if mode=='on-demand' and cost.exists() and 'deferred' not in json.loads(cost.read_bytes()):
            mode='legacy'
            table=prices.load(price_file) if locked else {}
        bill=receipt(data,table,mode=mode)
        if 'deferred' in bill:
            bill['price_hash']=locked

        # Single writer. A valid receipt survives lesson or storage failures.
        if cost.exists():
            saved=json.loads(cost.read_bytes())
            # Ageing changes presentation only. Keep the original display and bytes.
            def fixed(value):
                return dict(value,summary=None,openrouter=dict(value['openrouter'],notice=None))
            if fixed(saved)!=fixed(bill):
                raise ValueError('conflicting cost receipt')
            bill=saved
        else:
            write_text(cost,json.dumps(bill,ensure_ascii=False,indent=2))
    if mode in ('always','detailed'):
        print(bill['summary'].encode(sys.stdout.encoding or 'utf8',errors='replace').decode(sys.stdout.encoding or 'utf8'))
    if not ctx.get('enable_learning',True):
        return
    if isinstance(data.get('lessons',[]),list):
        notes=data.setdefault('lessons',[])
        seen={n.get('topic') for n in notes if isinstance(n,dict) and isinstance(n.get('topic'),str)}
        for event in state['history']:
            # Do not export raw retry reasons, command lines or task contents.
            if event['action'] in ('retry','resume') and event.get('reason'):
                topic=event['reason'].partition(':')[0]
                if topic in COMMON and topic not in seen and len(notes)<12:
                    notes.append(dict(topic=topic,common=True,dependency='runtime',verdict='observed'))
                    seen.add(topic)
    stamp=state.get('started_at')
    seconds=max(0,round((datetime.now(timezone.utc)-datetime.fromisoformat(stamp)).total_seconds(),1)) if stamp else None
    proof=hash_id(json.dumps([state['pin'],state['proof'],data,phase],sort_keys=True))
    record(storage(ctx),plan['task_id'],ctx,data,phase,state['retries'],proof,seconds,table,skip_invalid=True,bill=bill)
    if suite is not None:
        try:
            if phase!='PASS':
                raise ValueError('no verified outcome')
            exam(storage(ctx),ctx,suite)
        except Exception as error:
            print('EVALUATION BLOCKED: '+type(error).__name__+'; use evaluate separately',file=sys.stderr)


if __name__=='__main__':
    main()

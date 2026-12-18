"""RC2 offline gate exercise. Only use on inspected DEV01 snapshots. Never calls a provider."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from audit import audit, read, require, digest
from stage import stage
from stress import assess


def replay(original,host):
    old=original/'work/gate'
    state=read(old/'state.json')
    require(state['phase']=='PASS' and state['retries']==1,'expected original closed DEV01 trial')
    usage=state['verified_usage']
    ids=[row['source_id'] for row in usage]
    require(len(set(ids))==len(ids)==3 and all(row['models']!=['unknown'] for row in usage),'identity')
    require(ids==[r['source_id'] for r in read(original/'report.json')['usage']],'original report mismatch')
    require(read(original/'review.json')['reviewer']==ids[2],'wrong original reviewer')
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'core/scripts'))
    from native_events import observe
    builder_signal=observe(host,ids[0],ids[1],state['ticket'],[original/'native.jsonl'])
    reviewer_signal=observe(host,ids[0],ids[2],state['ticket'],
                            [original/('native.jsonl' if host=='cc' else 'review.jsonl')])
    require(builder_signal['started'] and reviewer_signal['started'],'unmatched original native sessions')
    if host=='gemini':
        require(builder_signal['state']=='waiting','parent SUCCESS mistaken for delivery')
        resumed=observe(host,ids[0],ids[1],state['ticket'],[original/'native.jsonl',original/'repair.jsonl'])
        require(resumed['state']=='reported','missing original child continuation')
    if host=='cc':
        require(builder_signal['state']==reviewer_signal['state']=='reported','missing Claude notifications')
    if host=='codex':
        require(builder_signal['state']=='waiting','empty wait treated as completion')
    model=usage[1]['models'][0]
    require(state['selected'].split('/')[:2]==[host,model],'wrong original platform')
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        work=base/'work'
        # Replay IDs are intentionally distinct. No fresh platform attestation.
        parent,builder,peer=['offline-'+str(i) for i in range(3)]
        # DEV01 predates native receipts. Only initialize the legacy pin with verified RC2.
        import hashlib,zipfile
        package=Path(__file__).resolve().parents[2]/'dist/Mission-2.4.0-rc.2.zip'
        require(hashlib.sha256(package.read_bytes()).hexdigest()=='b677563768b29f47aac716eee38a763fca49f97f282e61a9e90cc2fcaaa9fb8a','RC2 hash')
        with zipfile.ZipFile(package) as archive:
            archive.extractall(base/'legacy',[n for n in archive.namelist() if n.startswith(('core/','config/'))])
        ticket=stage(work,host,model,'yes','yes (offline fixture only)',host_authorization='offline local replay',init_cli=base/'legacy/core/scripts/mission.py')
        info=read(work/'trial.json')
        gate=work/'gate'
        env=dict(os.environ,MISSION_HOME=str(base/'settings'),CODEX_HOME=str(base/'codex'))
        env.pop('CODEX_THREAD_ID',None)

        def put(name,data):
            path=base/name
            path.write_text(json.dumps(data),encoding='utf8')
            return path

        def cli(action,*args,reject=None):
            p=subprocess.run([sys.executable,'-X','utf8','-B',work/info['cli'],action,gate,
                              '--pin',info['pin'],*args],cwd=work,env=env,timeout=25,
                             capture_output=True,encoding='utf8')
            if reject:
                require(p.returncode==1 and reject in p.stderr,'unexpected rejection '+p.stderr)
            else:
                require(p.returncode==0,p.stderr)
            return p.stdout.strip()

        def child(status,role='builder',path=None,change=None,reject=None):
            event=dict(pin=info['pin'],round=n,ticket=ticket,parent=parent,
                       agent=builder if role=='builder' else peer,role=role,status=status,
                       evidence='offline transition from reviewed DEV01 fixtures')
            if path:
                event.update(sha256=digest(path),echo=ticket)
            cli('child','--file',put('event',event|(change or {})),*(opts if status=='resumed' and not change else []),reject=reject)

        for n in (1,2):
            file=old/str(n)/'artifact.json'
            require(digest(file)==state['history'][0 if n==1 else 2]['evidence']['sha256'],'snapshot drift')
            artifact=put('round'+str(n),read(file))
            child('started')
            if n==1:
                child('SUCCESS',reject='invalid child transition')
                cli('submit','--ticket',ticket,'--file',artifact,'--method','legacy',reject='missing completed')
                child('interrupted')
                cli('pause')
                opts=[]
                if host=='cc':
                    log=base/'offline.jsonl'
                    log.write_text(''.join(json.dumps(dict(session_id=parent,**r))+chr(10) for r in
                        [dict(subtype='init',tools=['Read']),dict(subtype='task_started',task_id=builder)]))
                    opts=['--native-log',log]
                cli('resume',*opts)
                cli('retry','--reason','timeout','--method','again',*opts,reject='still active')
                child('resumed',change={'agent':'replacement'},reject='resume original')
                child('resumed')
            else:
                child('delivered',path=artifact,change={'round':1},reject='stale child')
            child('delivered',path=artifact)
            cli('submit','--method','legacy' if n==1 else 'identity-fix','--file',artifact,'--ticket',ticket)
            cli('host-run','--reviewed','0'*64,reject='review the exact')
            cli('host-run','--reviewed',digest(artifact),reject='host suite failed' if n==1 else None)
            s=read(gate/'state.json')
            result=s['host_result']
            require(result['counts']==dict(passed=6 if n==1 else 9,skipped=0,failed=3 if n==1 else 0),'wrong suite result')
            require(read(gate/result['observed'].replace('.json','-results.json'))['tests']==read(old/str(n)/'results.json'),
                    'offline replay differs from original')
            cli('host-run','--reviewed',digest(artifact),reject='already attempted')
            ref=dict(pin=info['pin'],round=n,version=digest(artifact))
            expected=read(gate/'plan.json')['cases']['suite']
            checks=dict(**ref,actual={'suite':dict(observed='fake',expected=expected,ok=True)})
            cli('verify','--file',put('fake',checks),reject='missing passing host')
            if n==1:
                cli('retry','--reason','controlled identity fault','--method','identity-fix',*opts)
                updated=read(gate/'state.json')['ticket']
                require(updated!=ticket,'stale retry ticket')
                ticket=updated
            else:
                checks['actual']['suite']['observed']=result['observed']
                cli('verify','--file',put('checks',checks))
        verified=read(gate/'state.json')['proof']['verify']['sha256']
        review=put('peer',read(original/'review.json')|ref|dict(verification=verified,reviewer=peer))
        cli('review','--file',review,reject='missing completed reviewer')
        child('started','reviewer',change={'agent':builder},reject='builder cannot review')
        child('started','reviewer')
        child('delivered','reviewer',review)
        cli('review','--file',review)
        report=dict(complete=False,verified_model=False,usage=[dict(id=k,source_id=v,models=['unknown'])
                    for k,v in zip(['parent','worker','review'],[parent,builder,peer])])
        cli('finish','--report',put('report',report))
        final=json.loads(cli('check'))
        require(final['phase']=='PASS' and final['retries']==1,'wrong close')
        receipt=gate/result['observed'].replace('.json','-results.json')
        receipt.write_bytes(b'{}')
        cli('check',reject='execution evidence changed')
        return dict(host=host,offline=True,first=6,second=9,retries=1,gate=final['phase'])


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    oldroot=Path(sys.argv[2]) if len(sys.argv)>2 else None
    if oldroot:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from portable import check
        dest=root.parents[1]
        rows=read(Path(__file__).resolve().parents[2]/'audit/phase1/BASELINE.json')['history']
        result=check(oldroot,dest,[r for r in rows if r['dataset']==root.name])
        require(root==dest/'local'/root.name and result['matched']==15 and not result['errors'],'unverified copy')
    for name in ('codex','cc','gemini'):
        folder=root/name
        report=replay(folder,name)
        print(json.dumps(dict(report,original=audit(folder/'work',oldroot/'local'/root.name/name/'work' if oldroot else None),stress=assess(folder/'work'))),flush=True)

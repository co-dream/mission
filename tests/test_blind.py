"""Synthetic logs only, never run a provider."""
import json,re,tempfile,unittest,sys,os,hashlib,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
import blind,mission


class Blind(unittest.TestCase):
    def test_challenge_counts(self):
        from challenge import summary
        plan=dict(challenge=dict(checks=dict(t=dict(kind='tests'),perf=dict(kind='performance'))))
        raw=dict(values=dict(t=[4,2,1],perf=[4,2]))
        view=summary(plan,raw)['values']
        self.assertEqual(view,dict(t=dict(passed=4,skipped=2,failed=1),perf=[4,2]))
        self.assertEqual(raw['values']['t'],[4,2,1])

    def test_fail_cost(self):
        self.closing='fail'
        self.test_replace()

    def test_blocked_cost(self):
        self.closing='blocked'
        self.test_replace()

    def test_roles(self):
        with self.assertRaises(ValueError):
            mission.check_roles({},dict(reviewers=['old']),dict(parents={'old'}))
        with self.assertRaises(ValueError):
            mission.check_roles(dict(limits=dict(parents=1,builders=1,reviewers=1)),dict(builders=['a']),dict(builders={'b'}))
        with self.assertRaises(ValueError):
            mission.check_roles({},dict(reviewers=['a']),dict(builders={'a'}))
        self.assertEqual(blind.family('opus'),blind.family('claude-opus-5'))
        for model in ('o3','gpt-alias','unknown'):
            with self.assertRaises(ValueError):
                blind.distinct(dict(learning=dict(host='codex'),blind=dict(model='gpt-real')),'codex/'+model+'/high')
        with self.assertRaises(ValueError):
            mission.authority(dict(required_env='native',contracts={'x':dict(env='mock')}))

    def test_replace(self):
        self.test_flow(True)

    def test_flow(self,replace=False):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        env=dict(os.environ,MISSION_HOME=str(root),CODEX_HOME=str(root),CLAUDE_CONFIG_DIR=str(root))
        env.pop('CODEX_THREAD_ID',None)
        parent='01234567-1234-1234-1234-012345678901'
        builder=parent[:-1]+'2'
        peer='abcdef123456'
        bridge='other'
        def put(name,data):
            path=root/name
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes((data if isinstance(data,str) else json.dumps(data)).encode())
            return path
        def rows(name,*events):
            return put(name,''.join(json.dumps(x)+chr(10) for x in events))
        sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
        pin=None
        def cli(action,*args,bad=False):
            r=subprocess.run([sys.executable,'-X','utf8','-B',mission.__file__,action,'gate',*args,
                              *(['--pin',pin] if pin else [])],cwd=root,env=env,capture_output=True,text=True,encoding='utf8')
            self.assertEqual(r.returncode,int(bad),r.stderr)
            if bad:
                self.assertIn('BLOCKED:',r.stderr)
            return r.stderr if bad else r.stdout.strip()
        flags=dict(available=True,permitted=True,budget_ok=True,quota_ok=True)
        spec=dict(goal='count',host='cc',model='claude-test',tools=True,bridge='fixture',**flags)
        ctx=dict(host='codex',model='gpt-test',effort='default',runtime='fixture',topics=[],category='code',
                 local=True,project=str(root),cross_host=True,hybrid_approved=True,dispatch=True,
                 candidates=[dict(host='codex',model='gpt-test',effort='default',tools=['read'],**flags)])
        plan=dict(mode='lite',owner='private',agreement='fixture',approved=True,reply='yes',scope='fixture',
                  independent=True,cases=dict(x='42'),learning=ctx,blind=spec,
                  limits=dict(parents=2,builders=1,reviewers=2 if replace else 1,source='fixture',unit='plan only'),
                  execution=dict(runner='worker',inputs=dict(spec=sha(put('spec','count')))))
        driver=put('independent.py','import sys,json\nprint(json.dumps({"boundary":[int(sys.stdin.read())==42 and 1 or 0,0,0]}))')
        plan['challenge']=dict(approved=True,authorization='offline',sha256=sha(driver),timeout=5,
                               checks=dict(boundary=dict(kind='tests',target=1)))
        cli('init','--plan',put('plan',plan),bad=True)
        put('codex.json',dict(mode='hybrid',cost_display='on-demand'))
        cli('init','--plan',put('plan',dict(plan,blind=dict(spec,bridge=None))),bad=True)
        pin=cli('init','--plan',put('plan',plan)).split()[1]
        cli('preflight','--runner','worker')
        ticket=cli('lock').split()[-1]
        builder_ticket=ticket
        def event(role,status,**extra):
            p,a=(parent,builder) if role=='builder' else (bridge,peer)
            return put('event',dict(pin=pin,round=1,role=role,status=status,parent=p,agent=a,
                                   ticket=ticket,evidence='synthetic',**extra))
        cli('child','--file',event('builder','started'))
        if getattr(self,'closing',None):
            cli('child','--file',event('builder','failed'))
            usage=[dict(id='parent',source_id=parent,models=['gpt-test'],usd='1',kind='reported')]
            cli(self.closing,'--report',put('report',dict(usage=usage,complete=True)))
            self.assertIn(builder,json.loads(cli('status')).get('missing_sources',[]))
            self.assertFalse(json.loads((root/'gate/cost.json').read_bytes())['deferred']['complete'])
            return
        artifact=put('answer',42)
        ver=sha(artifact)
        marker=ticket+'/1/builder/'+ver
        def native(message):
            item=dict(type='collab_tool_call',tool='spawn_agent',status='completed',sender_thread_id=parent,
                      receiver_thread_ids=[builder],agents_states={builder:dict(status='completed',message=message)})
            return rows('native',{'type':'item.completed','item':item})
        delivered=event('builder','delivered',echo=ticket,sha256=ver)
        cli('child','--file',delivered,'--native-log',native(ticket),bad=True)
        cli('child','--file',delivered,'--native-log',native(marker))
        cli('submit','--file',artifact,'--method','fixture','--ticket',ticket)
        put('answer',43)
        self.assertEqual(json.loads(cli('status'))['integrity'],'changed')
        for cmd in ('audit','check','finish'):
            cli(cmd,bad=True)
        put('answer',42)
        ref=dict(pin=pin,round=1,version=ver)
        v=cli('verify','--file',put('verified',dict(ref,actual=dict(x=dict(expected='42',ok=True,observed='42'))))).split()[1]
        packet=json.loads(cli('packet'))
        self.assertEqual(set(packet),{'goal','version','cases','contracts','round','ticket'})
        cli('child','--file',event('reviewer','started'))
        cli('child','--file',event('reviewer','interrupted'))
        cli('child','--file',event('reviewer','resumed'),bad=True)
        if replace:
            failed=event('reviewer','failed')
            cli('child','--file',failed,bad=True)
            pair=dict(session_id=bridge,task_id=peer,tool_use_id='link')
            start=dict(pair,subtype='task_started')
            end=dict(pair,subtype='task_notification',status='failed',summary=ticket)
            done=dict(end,status='completed')
            for events in ([start],[start,done],[start,done,end],[start,end,done],
                           [start,dict(end,summary='stale')],[start,dict(end,tool_use_id='other')]):
                cli('child','--file',failed,'--native-log',rows('origin',*events),bad=True)
            cli('child','--file',failed,'--native-log',rows('origin',start,end))
            rows('origin',start,end,done)
            cli('replace-reviewer','--reason','drift',bad=True)
            rows('origin',start,end)
            ticket=cli('replace-reviewer','--reason','tool offline').split()[1]
            self.assertNotEqual(ticket,builder_ticket)
            self.assertEqual(json.loads(cli('status'))['total'],0)
            cli('child','--file',event('reviewer','started'),bad=True)
            peer='fffeee123456'
            cli('child','--file',event('reviewer','started'))
            self.assertEqual(json.loads(cli('packet'))['ticket'],ticket)
        else:
            logpath=rows('resume',dict(session_id=bridge,subtype='init',tools=[]),
                         dict(session_id=bridge,task_id=peer,subtype='task_started'))
            cli('child','--file',event('reviewer','resumed'),'--native-log',logpath)
        def log(message):
            e=dict(session_id=bridge,task_id=peer)
            return rows('cc',dict(e,subtype='task_started'),dict(e,subtype='task_notification',status='completed',summary=message))
        draft=put('first',dict(version=ver,round=1,ticket=ticket,reviewer=peer,checks=dict(x='counted'),issues=[]))
        opts=['--file',draft,'--native-log',log(ticket+'/1/draft/'+sha(draft))]
        mismatch=rows('cc',dict(session_id=bridge,task_id=peer,subtype='task_started',tool_use_id='first'),
                      dict(session_id=bridge,task_id=peer,subtype='task_notification',status='completed',
                           tool_use_id='other',summary=ticket+'/1/draft/'+sha(draft)))
        cli('draft','--file',draft,'--native-log',mismatch,bad=True)
        opts[-1]=log(ticket+'/1/draft/'+sha(draft))
        cli('draft',*opts)
        cli('draft',*opts,bad=True)
        cli('packet',bad=True)
        out=put('review',dict(ref,verification=v,reviewer=peer,draft_sha256=sha(draft),reproduction='checked',
                               independent=True,unresolved=[],verdict='PASS',rechecked=dict(x='counted')))
        echo=ticket+'/1/reviewer/'+sha(out)
        for bad in ('REJECTED '+echo,echo+'0'):
            cli('child','--file',event('reviewer','delivered',sha256=sha(out),echo=ticket),'--native-log',log(bad),bad=True)
        cli('child','--file',event('reviewer','delivered',sha256=sha(out),echo=ticket),'--native-log',log(echo))
        cli('review','--file',out)
        self.assertEqual(json.loads(cli('status'))['phase'],'CHALLENGE')
        self.assertIn('challenge --driver',cli('finish',bad=True))
        cli('challenge','--driver',driver,'--reviewed','0'*64,bad=True)
        cli('challenge','--driver',driver,'--reviewed',ver)
        cli('challenge','--driver',driver,'--reviewed',ver,bad=True)
        usage=[dict(id=k,source_id=a,models=['unknown']) for k,a in zip(['parent','worker','review','bridge'],[parent,builder,peer,bridge])]
        report=put('report',dict(usage=usage,complete=False))
        cli('finish','--report',report,bad=True)
        for key in (parent,builder):
            src=dict(subagent=dict(thread_spawn=dict(parent_thread_id=parent)))
            rows('sessions/2026/12/15/log-'+key+'.jsonl',dict(type='session_meta',payload=dict(id=key,cwd=str(root),source=src)),
                 dict(type='turn_context',payload=dict(model='gpt-test')),
                 dict(type='event_msg',payload=dict(type='task_complete',last_agent_message=marker)))
        folder='projects/'+re.sub('[^a-zA-Z0-9]','-',str(root))+'/'+bridge
        cc=dict(type='assistant',message=dict(model='claude-test',content=[dict(type='text',text=echo)]))
        rows(folder+'.jsonl',cc)
        rows(folder+'/subagents/agent-'+peer+'.jsonl',cc)
        self.assertEqual(cli('finish','--report',report),'PASS')
        self.assertIn('cross-family',cli('status'))
        saved=json.loads((root/'gate/state.json').read_bytes())
        if replace:
            self.assertIn('abcdef123456',saved['missing_sources'])
        self.assertEqual(saved['verified_usage'][2]['models'],['claude-test'])
        self.assertTrue((root/'gate/cost.json').exists())
        put('first','tampered')
        cli('check',bad=True)

"""Synthetic Claude builder streams. No model calls."""
import hashlib,json,os,re,subprocess,sys,tempfile,unittest
from pathlib import Path

CLI=Path(__file__).resolve().parents[1]/'core/scripts/mission.py'


class Handback(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.env=dict(os.environ,MISSION_HOME=tmp.name,CLAUDE_CONFIG_DIR=tmp.name,PYTHONUTF8='1')
        self.pin=None
        self.log=self.root/'stream'
        self.native=self.root/'projects'/re.sub('[^a-zA-Z0-9-]','-',str(self.root))/'parent/subagents/agent-abcdef12.jsonl'
        self.native.parent.mkdir(parents=True)
        self.plan=dict(mode='lite',owner='owner',agreement='fixture',approved=True,reply='yes',scope='fixture',
            limits=dict(parents=1,builders=1,reviewers=0,source="fixture",unit="offline"),
            independent=False,cases={'x':'42'},learning=dict(host='cc',model='claude-test',effort='default',
            runtime='fixture',topics=[],category='code',local=True,project=str(self.root),dispatch=True,
            candidates=[dict(host='cc',model='claude-test',effort='default',tools=['read'],available=True,
                             permitted=True,quota_ok=True,budget_ok=True)]),
            execution=dict(runner='worker',inputs={'spec':hashlib.sha256(b'x').hexdigest()}))
        if getattr(self,'independent',False):
            self.plan.update(independent=True,reviewer_model='claude-peer')
            self.plan['limits']['reviewers']=1
        (self.root/'spec').write_bytes(b'x')
        (self.root/'plan').write_text(json.dumps(self.plan))
        self.pin=self.cli('init','--plan','plan').split()[1]
        self.cli('preflight','--runner','worker')
        ticket=self.cli('lock').split()[-1]
        event=dict(pin=self.pin,round=1,role='builder',status='started',parent='parent',agent='abcdef12',
                   ticket=ticket,evidence='fixture')
        (self.root/'event').write_text(json.dumps(event))
        self.cli('child','--file','event')
        call=dict(type='tool_use',id='hb',name='SubagentHandback',input=dict(message='answer'))
        msg=dict(content=[call],model='claude-test')
        self.ticket=ticket
        self.stream=[dict(type='assistant',message=dict(content=[dict(type='tool_use',name='Agent',
                    id='launch',input=dict(prompt=ticket))])),
            dict(type='system',task_id='abcdef12',subtype='task_started',tool_use_id='launch'),
            dict(type='assistant',agent_id='abcdef12',message=msg),
            dict(type='system',task_id='abcdef12',subtype='task_notification',status='completed',tool_use_id='launch'),
            dict(type='result',subtype='success',is_error=False,result='answer')]
        for r in self.stream:
            r.update(session_id='parent')
        self.child=[dict(type='user',message=dict(content=ticket)),dict(type='assistant',message=msg),
            dict(type='user',message=dict(content=[dict(type='tool_result',tool_use_id='hb')]))]
        for r in self.child:
            r.update(sessionId='parent',agentId='abcdef12')

    def cli(self,*args,bad=False):
        cmd=[sys.executable,'-B',CLI,args[0],'gate',*args[1:]]
        if self.pin:
            cmd+=['--pin',self.pin]
        r=subprocess.run(cmd,env=self.env,cwd=self.root,capture_output=True,encoding='utf8')
        self.assertEqual(r.returncode,int(bad),r.stderr)
        if bad:
            self.assertIn('BLOCKED:',r.stderr)
        return r.stdout

    def check(self,stream,child,bad=False):
        for path,rows in [(self.log,stream),(self.native,child)]:
            path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
        state=self.root/'gate/state.json'
        before=state.read_bytes()
        out=self.cli('handback','--native-log',self.log,bad=bad)
        self.assertEqual(before,state.read_bytes())
        if not bad:
            obj=json.loads(out)
            self.assertFalse(obj['delivery'])
            self.assertEqual(obj['message'],'answer')

    def test_empty_tail(self):
        blank=dict(self.stream[-1],result='')
        for tail in [[blank],self.stream[-1:],self.stream[-1:]+[blank]]:
            self.check(self.stream[:-1]+tail,self.child)

    def test_intermediate_tools(self):
        user,hand,receipt=self.child
        instruction=dict(user,message=dict(content=[dict(type='text',text=self.ticket)]))
        read=dict(hand,message=dict(model='claude-test',content=[dict(type='tool_use',name='Read',id='t')]))
        result=dict(user,message=dict(content=[dict(type='tool_result',tool_use_id='t',content=self.ticket)]))
        for prompt in [user,instruction]:
            self.check(self.stream,[prompt,read,result,hand,receipt])
        other=dict(user,message=dict(content='different task'))
        self.check(self.stream,[other,read,result,hand,receipt],True)
        self.check(self.stream,[user,read,result,other,hand,receipt],True)

    def test_acknowledge(self):
        self.check(self.stream,self.child)
        answer=self.root/'answer'
        answer.write_bytes(b'answer')
        digest=hashlib.sha256(answer.read_bytes()).hexdigest()
        doc=json.loads((self.root/'event').read_bytes())
        doc.update(status='delivered',sha256=digest,echo=self.ticket)
        (self.root/'delivered').write_text(json.dumps(doc))
        for n,sha,bad in [(2,digest,True),(1,'0'*64,True),(1,digest,False)]:
            marker=f'{self.ticket}/{n}/builder/{sha}'
            self.stream[3]['summary']=self.ticket
            self.stream[2]['message']['content'][0]['input']['message']=marker
            for path,rows in [(self.log,self.stream[:4]),(self.native,self.child)]:
                path.write_text(''.join(json.dumps(r)+chr(10) for r in rows))
            self.cli('child','--file','delivered','--native-log',self.log,bad=bad)
        self.cli('submit','--ticket',self.ticket,'--file',answer,'--method','fixture')

    def test_reject(self):
        s,c=self.stream,self.child
        for change in [dict(result='different'),dict(is_error=True),dict(session_id='other')]:
            self.check(s[:-1]+[dict(s[-1],**change)],c,True)
        for stream in [s[:-1],s[:2]+s[3:],s[:3]+s[2:],s[:3]+[dict(s[3],tool_use_id='old'),s[-1]]]:
            self.check(stream,c,True)
        for child in [c[:-1],c+c[:1],[dict(c[0],message=dict(content='old'))]+c[1:],
                      c[:-1]+[dict(c[-1],message=dict(content=[dict(type='tool_result',tool_use_id='hb',is_error=True)]))]]:
            self.check(s,child,True)

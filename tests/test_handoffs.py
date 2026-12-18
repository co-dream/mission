"""No real sessions. Native handoff failures must stay unverified."""
import json,os,re,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'core/scripts'))
from native_events import observe
from billing import transcript_identity


class Handoffs(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        env=patch.dict(os.environ,CLAUDE_CONFIG_DIR=str(self.root),CODEX_HOME=str(self.root))
        env.start()
        self.addCleanup(env.stop)
        self.proof='ticket/2/reviewer/'+'a'*64
        self.log=self.root/'events'
        self.parent='abc123'
        self.agent='1234abcd'

    def write(self,p,events):
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(''.join(json.dumps(e)+'\n' for e in events),encoding='utf8')

    def reported(self,host,model):
        try:
            result=observe(host,self.parent,self.agent,'ticket',[self.log],self.proof,project=self.root,model=model)
        except (ValueError,OSError):
            return False
        return result['state']=='reported'

    def test_codex(self):
        self.agent='00000000-0000-0000-0000-000000000001'
        def event(**payload):
            return dict(type='event_msg',payload=payload)
        def tool(name,**fields):
            return dict(type='item.completed',item=dict(type='collab_tool_call',tool=name,
                     sender_thread_id=self.parent,status='completed',**fields))
        events=[dict(type='thread.started',thread_id=self.parent),tool('spawn_agent',receiver_thread_ids=[self.agent]),
                tool('wait',agents_states={}),dict(type='item.completed',item=dict(phase='final_answer',text=self.proof))]
        p=self.root/'sessions/2026/12/16'/('rollout-'+self.agent+'.jsonl')
        def child(parent):
            return [dict(type='session_meta',payload=dict(id=self.agent,cwd=str(self.root),
                    source=dict(subagent=dict(thread_spawn=dict(parent_thread_id=parent))))),
                    event(type='task_started',turn_id='t'),dict(type='turn_context',payload=dict(model='gpt-test')),
                    event(type='task_complete',turn_id='t',last_agent_message=self.proof)]
        ok=child(self.parent)
        self.write(self.log,events)
        self.assertFalse(self.reported('codex','gpt-test'))
        for bad in [child('wrong'),child(None),ok[:-1],ok+[event(type='task_started',turn_id='next')],
                    ok[:-1]+[event(type='task_complete',turn_id='old',last_agent_message=self.proof)]]:
            self.write(p,bad)
            self.assertFalse(self.reported('codex','gpt-test'))
        self.write(p,ok)
        self.assertTrue(self.reported('codex','gpt-test'))
        self.assertFalse(self.reported('codex','gpt-other'))
        for bad in [events[1:],events[:-1],events[:1]+events[2:],events[:2]+events[-1:],
                    events+[dict(type='turn.started')]]:
            self.write(self.log,bad)
            self.assertFalse(self.reported('codex','gpt-test'))

    def test_claude(self):
        p=self.root/'projects'/re.sub('[^a-zA-Z0-9]','-',str(self.root))/self.parent/'subagents'/('agent-'+self.agent+'.jsonl')
        tool=dict(type='tool_use',id='hand',name='SubagentHandback',input=dict(message=self.proof))
        msg=dict(model='claude-test',content=[tool])
        src=dict(agentId=self.agent,sessionId=self.parent)
        a=dict(src,type='assistant',message=msg)
        def result(key='hand',error=False):
            return dict(src,type='user',message=dict(content=[dict(type='tool_result',tool_use_id=key,is_error=error)]))
        ids=dict(task_id=self.agent,session_id=self.parent,tool_use_id='agent-call')
        stream=[dict(ids,subtype='task_started'),dict(type='assistant',message=msg,agent_id=self.agent,session_id=self.parent),
                dict(ids,subtype='task_notification',status='completed',summary='see handback')]
        self.write(self.log,stream)
        for bad in [[a],[a,result(error=True)],[a,result('wrong')],[dict(a,agentId='other'),result()],
                    [a,result(),dict(type='user',message=dict(content='next'))]]:
            self.write(p,bad)
            self.assertFalse(self.reported('cc','claude-test'))
            with self.assertRaises(ValueError):
                transcript_identity(p,'cc',self.proof)
        self.write(p,[a,result()])
        self.assertTrue(self.reported('cc','claude-test'))
        self.assertEqual(transcript_identity(p,'cc',self.proof),'claude-test')
        for bad in [stream[:-1],stream[:1]+stream[2:],stream[:-1]+[dict(stream[-1],status='failed')],
                    stream[:-1]+[dict(stream[-1],tool_use_id='other')],
                    [stream[0],dict(stream[1],message=dict(msg,content=[dict(tool,id='wrong')])),stream[2]]]:
            self.write(self.log,bad)
            self.assertFalse(self.reported('cc','claude-test'))

"""Read a single Claude builder handback before the fingerprint acknowledgement."""
import json
import re
from identity import claude_child, handback_message
from execution import need, sha, text, unique, workspace


def events(path):
    with path.open(encoding='utf-8-sig') as stream:
        for line in stream:
            need(line.endswith('\n'), 'incomplete native stream')
            row=json.loads(line,object_pairs_hook=unique)
            need(isinstance(row,dict),'invalid event')
            yield row


def has_ticket(body,ticket):
    return text(body) and re.search(r'(?<!\w)'+re.escape(ticket)+r'(?!\w)',body)


def verify_child(path,parent,agent,model,ticket,tool,body):
    dispatched=pending=confirmed=False
    for row in events(path):
        kind=row.get('type')
        if kind not in ('user','assistant'):
            continue
        need(row.get('sessionId')==parent and row.get('agentId')==agent,'different child')
        parts=row['message']['content']
        if pending:
            need(kind=='user' and isinstance(parts,list) and len(parts)==1
                 and parts[0].get('type')=='tool_result' and parts[0].get('tool_use_id')==tool
                 and parts[0].get('is_error',False) is False,'invalid handback receipt')
            pending=False
            confirmed=True
            continue
        need(not confirmed,'stale handback')
        if kind=='user':
            if isinstance(parts,list):
                if parts and all(p.get('type')=='tool_result' for p in parts):
                    continue
                parts=' '.join(p['text'] for p in parts if p.get('type')=='text')
            if not (text(parts) and parts.startswith('<system-reminder>') and parts.rstrip().endswith('</system-reminder>')):
                dispatched=has_ticket(parts,ticket)
            continue
        for part in parts:
            if part.get('type')=='tool_use' and part.get('id')==tool:
                need(sum(p.get('type')=='tool_use' for p in parts)==1,'ambiguous child call')
                need(dispatched and not pending and row['message']['model']==model
                     and handback_message(part)==body,
                     'different dispatch or handback')
                pending=True
    need(confirmed,'missing native receipt')


def recover(plan,state,logs):
    child=state.get('children',{}).get('builder',{})
    need(plan.get('protocol')=='2.4' and state['phase']=='A' and state['selected'].startswith('cc/')
         and child.get('status') in ('started','resumed') and child['round']==state['retries']+1
         and child['ticket']==state['ticket'] and child['pin']==state['pin'],'need active Claude builder')
    need(logs and len(logs)==1,'supply one native invocation')
    parent,agent,ticket=child['parent'],child['agent'],child['ticket']
    need(parent==state['parent_id'] and agent==state['builder_id'],'wrong builder')
    model=state['selected'].split('/')[1]
    launch=tool=body=relay=None
    started=done=success=False
    for row in events(logs[0]):
        need(row.get('session_id')==parent,'different session')
        kind=row.get('type')
        if kind=='result':
            need(row.get('subtype')=='success' and row.get('is_error') is False,'failed invocation')
            if done:
                success=True
                need(isinstance(row.get('result'),str),'missing result field')
                if text(row['result']):
                    relay=row['result']
            continue
        if kind=='assistant':
            for part in row['message']['content']:
                if part.get('type')!='tool_use':
                    continue
                name=part['name']
                args=part['input']
                if name in ('Agent','SendMessage') and not row.get('agent_id'):
                    prompt=args.get('prompt') if name=='Agent' else args.get('message')
                    need(not launch and text(part['id']) and has_ticket(prompt,ticket)
                         and (name=='Agent' or args.get('to')==agent),'ambiguous or stale dispatch')
                    launch=part['id']
                elif name=='SubagentHandback' and row.get('agent_id')==agent:
                    need(started and not done and not tool and text(part['id'])
                         and row['message']['model']==model and text(handback_message(part)),'invalid handback')
                    tool,body=part['id'],args['message']
        if row.get('task_id')==agent:
            if row.get('subtype')=='task_started':
                need(launch and not started and row['tool_use_id']==launch,'wrong start')
                started=True
            if row.get('subtype')=='task_notification':
                need(tool and not done and row['tool_use_id']==launch and row['status']=='completed',
                     'unconfirmed completion')
                done=True
    need(success and kind=='result' and (relay is None or relay.strip()==body.strip()),'missing success or conflicting relay')
    verify_child(claude_child(workspace(plan),parent,agent),parent,agent,model,ticket,tool,body)
    return dict(message=body,message_sha256=sha(body.encode()),source='SubagentHandback',
                round=child['round'],delivery=False)

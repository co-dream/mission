"""Classify selected JSONL event streams without running providers or retaining messages."""
import argparse
import json
from pathlib import Path
from identity import matches, handback_message


def confirm_exit(host,doc,raw):
    """Require a single linked start and terminal failure on a frozen native stream."""
    from execution import need,unique
    parent,agent,ticket=doc['parent'],doc['agent'],doc['ticket']
    need(raw.endswith(b'\n'),'incomplete exit log')
    starts=[]
    ends=[]
    for line in raw.decode('utf-8-sig').splitlines():
        r=json.loads(line,object_pairs_hook=unique)
        if host=='cc' and r.get('session_id')==parent:
            if r.get('agent_id')==agent or r.get('task_id')==agent:
                need(not ends,'Claude activity after termination')
            if r.get('agent_id')==agent and r.get('type')=='assistant':
                need(not any(handback_message(p) for p in r['message']['content']),'handback precedes failure')
            if r.get('task_id')!=agent:
                continue
            link=r.get('tool_use_id')
            if r.get('subtype')=='task_started':
                starts.append(link)
            if r.get('subtype')=='task_notification':
                ends.append(bool(link and starts==[link] and r.get('status')=='failed' and r.get('summary')==ticket))
        elif host=='codex' and r.get('type') in ('item.started','item.updated','item.completed'):
            item=r.get('item',{})
            from storage import role_key
            if item.get('type')!='collab_tool_call':
                continue
            states=item.get('agents_states',{})
            sender=item.get('sender_thread_id')
            if ends:
                involved=[sender,*states,*item.get('receiver_thread_ids',[])]
                if any(isinstance(v,str) and role_key(v)==role_key(agent) for v in involved):
                    need(not ends,'Codex activity after termination')
            if sender!=parent or r['type']!='item.completed':
                continue
            if item.get('tool')=='spawn_agent' and agent in item.get('receiver_thread_ids',[]) and item.get('status')=='completed':
                starts.append(agent)
            outcome=states.get(agent,{})
            if outcome and outcome.get('status')=='errored':
                need(starts==[agent] and item.get('tool')=='wait' and item.get('status')=='completed',
                     'unlinked Codex error')
                ends.append('errored')
            elif outcome and outcome.get('status') not in ('running','pending_init'):
                ends.append(bool(starts and item.get('tool')=='wait' and item.get('status')=='completed'
                                 and outcome.get('status')=='failed' and outcome.get('message')==ticket))
        elif host=='gemini':
            u=r.get('step_update',{})
            if u.get('conversation_id')==agent or r.get('result',{}).get('conversation_id')==agent:
                need(not ends,'Gemini activity after termination')
            if u.get('conversation_id')==parent and u.get('tool_name')=='invoke_subagent' and u.get('state')=='DONE':
                starts.extend(c for c in u['subagent_info']['subagents'] if c.get('conversation_id')==agent)
            result=r.get('result',{})
            if r.get('event')=='result' and result.get('conversation_id')==agent:
                ends.append(bool(starts and result.get('status') in ('ERROR','FAILED') and result.get('response')==ticket))
    if host=='codex' and len(starts)==1:
        need(ends!=['errored'],'Codex errored: no dispatch binding or shutdown proof, preserve seat')
    need(len(starts)==1 and ends==[True],'unconfirmed reviewer exit, preserve seat or stop')
    need(host!='codex','legacy Codex failed marker cannot prove shutdown, preserve seat')


def observe(host, parent, agent, ticket, files, proof=None, *, project=None, model=None, marker=None, origin=None):
    if not all((parent,agent,ticket)) or parent==agent:
        raise ValueError('distinct native IDs and dispatch ticket required')
    strict=bool(proof and project and model)
    proof=proof or ticket
    handback=tool_id=confirmed=None
    matched=proof
    saw_handback=False
    relay=waited=thread=False
    started=False
    state='unknown'
    for path in files:
        with Path(path).open(encoding='utf-8-sig') as stream:
            for line in stream:
                if not line.endswith('\n'):
                    return dict(started=started,state='incomplete')
                row=json.loads(line)
                if host=='codex':
                    item=row.get('item',{})
                    if row.get('type')=='thread.started':
                        relay=waited=False
                        thread=row.get('thread_id')==parent
                        if strict and not thread:
                            raise ValueError('different Codex parent stream')
                    if row.get('type') in ('turn.started','turn.failed','error'):
                        relay=waited=False
                    if row.get('type')=='item.completed' and item.get('phase')=='final_answer':
                        relay=thread and waited and item.get('text','').strip()==proof
                    if row.get('type')!='item.completed' or item.get('sender_thread_id')!=parent or state=='errored':
                        continue
                    if (item.get('type')=='collab_tool_call' and item.get('tool')=='spawn_agent'
                            and item.get('status')=='completed' and agent in item.get('receiver_thread_ids',[])):
                        started=True
                        state='waiting'
                    if started:
                        outcome=item.get('agents_states',{}).get(agent,{})
                        if item.get('tool')=='wait':
                            waited=item.get('status')=='completed' and not item.get('agents_states')
                            relay=False
                        if outcome and outcome.get('status')=='errored':
                            state='errored'
                        elif outcome and outcome.get('status')!='completed':
                            state='unverified'
                        if isinstance(outcome,dict) and outcome.get('status')=='completed':
                            state='reported' if matches(outcome.get('message'),proof) else 'unverified'
                elif host=='cc' and row.get('session_id')==parent and row.get('agent_id')==agent and row.get('type')=='assistant':
                    if started:
                        message=row['message']
                        for part in message.get('content',[]):
                            if (body:=handback_message(part)):
                                handback=None
                                saw_handback=True
                                body=body.strip()
                                if message.get('model')==model and (body==proof or (marker and body==marker)):
                                    matched=body
                                    handback=part.get('id')
                elif host=='cc' and row.get('session_id')==parent and row.get('task_id')==agent:
                    if row.get('subtype')=='task_started':
                        tool_id=row.get('tool_use_id')
                        confirmed=handback=None
                        saw_handback=False
                        started=True
                        state='waiting'
                    if started and row.get('subtype')=='task_notification':
                        state='unverified'
                        confirmed=None
                        linked=tool_id and tool_id==row.get('tool_use_id')
                        if row.get('status')=='completed' and linked and handback:
                            confirmed=handback
                        elif row.get('status')=='completed':
                            summary=str(row.get('summary','')).strip()
                            if marker:
                                if not saw_handback and linked and summary in (proof,marker):
                                    state='reported'
                            elif not saw_handback and matches(summary,proof) and (not strict or linked or not (tool_id or row.get('tool_use_id'))):
                                state='reported'
                        elif row.get('status') in ('failed','stopped'):
                            state='failed'
                elif host=='gemini':
                    step=row.get('step_update',{})
                    if (step.get('conversation_id')==parent and step.get('tool_name')=='invoke_subagent'
                            and step.get('state')=='DONE'):
                        for child in step.get('subagent_info',{}).get('subagents',[]):
                            prompt=child.get('initial_prompt','')
                            continuing=origin and '/' in proof and origin in prompt
                            if child.get('conversation_id')==agent and (ticket in prompt or continuing):
                                started=True
                                state='waiting'
                    result=row.get('result',{})
                    if started and row.get('event')=='result' and result.get('conversation_id')==agent:
                        state='unverified'
                        if result.get('status')=='SUCCESS' and matches(result.get('response'),proof):
                            state='reported'
                        elif result.get('status') in ('ERROR','FAILED'):
                            state='failed'
    if strict and started:
        from identity import codex_identity, claude_child, transcript_identity
        if host=='codex' and state=='waiting' and relay:
            if codex_identity(agent,project,proof,parent=parent,strict=True)==model:
                return dict(started=True,state='reported',source='child-transcript')
        if host=='cc' and state=='unverified' and confirmed:
            path=claude_child(project,parent,agent)
            if transcript_identity(path,host,matched,handback_id=confirmed)==model:
                return dict(started=True,state='reported',source='SubagentHandback',tool=confirmed)
    return dict(started=started,state=state)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host',choices=['codex','cc','gemini'])
    for name in ('parent','agent','ticket'):
        parser.add_argument(name)
    parser.add_argument('files',nargs='+',type=Path)
    parser.add_argument('--project',type=Path)
    for option in ('--model','--proof'):
        parser.add_argument(option)
    print(json.dumps(observe(**vars(parser.parse_args()))))

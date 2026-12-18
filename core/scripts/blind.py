"""Two-seat review. Process isolation only. No provider or bridge launcher."""
import re
from evidence import need
from execution import role_ticket,role_host


def family(model):
    for key,pattern in [('openai',r'gpt-|o[134](?:-|$)'),('anthropic',r'claude-|(?:opus|sonnet|haiku)(?:-|$)'),
                        ('google',r'gemini-')]:
        if re.match(pattern,model):
            return key
    return None


def eligible(plan):
    spec=plan['blind']
    ctx=plan['learning']
    need(plan['independent'] and plan.get('execution') and plan.get('limits'),'blind review needs approved seats')
    need(set(spec)=={'goal','host','model','bridge','available','permitted','budget_ok','quota_ok','tools'}
         and all(spec[k] is True for k in ('available','permitted','budget_ok','quota_ok','tools'))
         and isinstance(spec['goal'],str) and spec['goal'].strip(),'review seat unavailable')
    need(spec['host'] in ('codex','cc','gemini') and family(spec['model']),'unknown reviewer')
    need(all(c['host']==ctx['host'] for c in ctx['candidates']),'local builder required')
    if spec['host']!=ctx['host']:
        need(ctx['routing_mode']=='hybrid' and ctx['cross_host'] and ctx['hybrid_approved'] is True
             and isinstance(spec['bridge'],str) and spec['bridge'].strip(),'approved bridge required')
    else:
        need(spec['bridge'] is None,'unexpected bridge')


def distinct(plan,worker):
    spec=plan['blind']
    host,model,_=worker.split('/')
    need(host==plan['learning']['host'] and family(model) and family(model)!=family(spec['model']),
         'need distinct verified model families')


def packet(plan,state):
    return dict(goal=plan['blind']['goal'],cases=plan['cases'],contracts=plan.get('contracts',{}),
                version=state['proof']['submit']['sha256'],round=state['retries']+1,ticket=role_ticket(state,'reviewer'))


def freeze(plan,state,doc):
    peer=state['children']['reviewer']
    need(peer['status'] in ('started','resumed') and not state.get('draft'),'first draft already locked or reviewer inactive')
    need(set(doc)=={'reviewer','version','round','ticket','checks','issues'} and doc['reviewer']==peer['agent']
         and all(doc[k]==packet(plan,state)[k] for k in ('version','round','ticket'))
         and type(doc['round']) is int and doc['checks'].keys()==plan['cases'].keys()
         and all(isinstance(v,str) and v.strip() for v in doc['checks'].values())
         and isinstance(doc['issues'],list) and all(isinstance(i,str) and i.strip() for i in doc['issues']),
         'incomplete blind draft')


def marker(state,role,sha):
    return f"{role_ticket(state,role)}/{state['retries']+1}/{role}/{sha}"


def attest(plan,state,event,logs,role,sha):
    from native_events import observe
    spec=plan.get('blind',{})
    host=role_host(plan,role)
    proof=marker(state,role,sha)
    from execution import workspace
    model=state['selected'].split('/')[1] if role=='builder' else spec.get('model',plan.get('reviewer_model'))
    need(model,'missing approved reviewer model')
    # Continuation may have only the original launch and a fresh result.
    origin=None
    if host=='gemini' and state['retries']:
        origin=next((c['ticket'] for h in state.get('history',[]) if (c:=h.get('child'))
                     and c['role']==event['role'] and c['status']=='started' and c['round']<state['retries']+1
                     and (c['parent'],c['agent'])==(event['parent'],event['agent'])),None)
    signal=observe(host,event['parent'],event['agent'],role_ticket(state,role),logs or [],proof,
                   project=workspace(plan),model=model,origin=origin)
    if plan.get('native_receipts'):
        need(signal.get('source')=='SubagentHandback','Claude native handback required')
    need(signal['state']=='reported',
         'missing native round, role or digest')
    return dict(host=host,agent=event['agent'],parent=event['parent'],marker=proof,signal=signal)


def recheck_native(state,event,role,host,model,project,required=False):
    proof=marker(state,role,event['sha256'])
    # Recheck the same native receipt on close, even if the transcript grew.
    signal=next((a['signal'] for entry in reversed(state.get('history',[]))
                 if (a:=entry.get('attestation',{})).get('marker')==proof and 'signal' in a),{})
    if signal.get('source')=='SubagentHandback':
        from identity import claude_child,transcript_identity
        path=claude_child(project,event['parent'],event['agent'])
        need(transcript_identity(path,host,proof,handback_id=signal['tool'])==model,'changed handback')
    elif signal.get('source')=='child-transcript':
        from identity import codex_identity
        need(codex_identity(event['agent'],project,proof,parent=event['parent'],strict=True)==model,
             'changed child transcript')
    elif required:
        raise ValueError('missing native receipt')
    return proof


def identities(plan,state,usage,project):
    from identity import verify_usage
    distinct(plan,state['selected'])
    spec=plan['blind']
    if state.get('bridged'):
        need(any(row['id']=='bridge' and row['source_id']==state['bridge_id'] for row in usage),'missing bridge receipt')
    for role,record in [('builder','worker'),('reviewer','review')]:
        event=state['children'][role]
        row=next(r for r in usage if r['id']==record)
        host,model,effort=state['selected'].split('/') if role=='builder' else (spec['host'],spec['model'],'default')
        need(row['source_id']==event['agent'],'review receipt mismatch')
        parent=dict(id='parent',source_id=event['parent'])
        child=dict(id='worker',source_id=event['agent'])
        proof=recheck_native(state,event,role,host,model,project)
        verify_usage(dict(host=host,project=project),dict(usage=[parent,child]),
                     dict(selected='/'.join((host,model,effort)),ticket=proof,parent_id=event['parent']))
        need(family(parent['models'][0]) and family(child['models'][0])==family(model),'unknown native identity')
        if role=='builder':
            need(family(parent['models'][0])!=family(spec['model']),'reviewer shares authoring family')
        if role=='reviewer' and state.get('bridged'):
            next(r for r in usage if r['id']=='bridge')['models']=parent['models']
        row['models']=child['models']

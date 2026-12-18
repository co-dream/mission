"""Local native evidence checks independent of cost and routing."""
import json
import os
from pathlib import Path
import re

from preferences import MODELS, model_id


def handback_message(part):
    if part.get('type')=='tool_use' and part.get('name')=='SubagentHandback':
        body=part.get('input',{}).get('message')
        if not isinstance(body,str) or not body.strip():
            raise ValueError('empty handback')
        return body


def matches(text,proof):
    # Old opaque tickets may be embedded. A structured proof must stand alone.
    return isinstance(text,str) and (text.strip()==proof if '/' in proof else proof in text)


def codex_identity(session, project, ticket=None, effort=None, parent=None, *, strict=False):
    # Never search message contents or other sessions. Require exact ID and matching cwd.
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",session or ""):
        return None
    root = Path(os.getenv("CODEX_HOME") or Path.home()/".codex")/"sessions"
    files = list(root.glob("????/??/??/*-"+session+".jsonl"))
    if len(files)!=1:
        return None
    match = echoed = False
    turn = None
    owner = ancestor = None
    native_effort = None
    model = None
    with files[0].open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.endswith("\n"):
                if ticket:
                    raise ValueError("incomplete native log")
                break
            event = json.loads(line)
            meta = event.get("payload") or {}
            if event.get("type")=="session_meta":
                if owner is None:
                    owner = meta.get("id")
                    src = meta.get("source")
                    if isinstance(src,dict):
                        ancestor = src.get("subagent",{}).get("thread_spawn",{}).get("parent_thread_id")
                    if strict and not ancestor:
                        raise ValueError("missing native parent")
                    if parent and ancestor and parent!=ancestor:
                        raise ValueError("unexpected native parent")
                    match = owner==session and bool(meta.get("cwd")) and Path(meta["cwd"]).resolve()==Path(project).resolve()
                    if not match:
                        return None
                elif not ancestor or meta.get("id")!=ancestor:
                    raise ValueError("unexpected nested session metadata")
            if match and event.get("type")=="turn_context":
                if meta.get("cwd") and Path(meta["cwd"]).resolve()!=Path(project).resolve():
                    raise ValueError("native turn workspace changed")
                model = model_id(meta.get("model"))
                native_effort = meta.get("effort")
                echoed = False
            if match and ticket and event.get("type")=="event_msg":
                if meta.get("type") in ("task_started","turn_aborted","task_failed"):
                    turn=meta.get("turn_id") if meta["type"]=="task_started" else None
                    echoed = False
                elif meta.get("type")=="task_complete":
                    text=str(meta.get("last_agent_message"))
                    echoed = (bool(turn) and turn==meta.get("turn_id") and text.strip()==ticket
                              if strict else matches(text,ticket))
    if match and effort not in (None,"unknown","default") and native_effort and effort!=native_effort:
        raise ValueError("native effort differs from locked selection")
    if match and ticket and not echoed:
        raise ValueError("worker did not echo dispatch ticket")
    return model if match else None


def claude_child(project,parent,agent):
    if not re.fullmatch(r"[a-f0-9]{8,64}",agent) or not re.fullmatch(r"[a-zA-Z0-9_-]+",parent):
        raise ValueError("invalid Claude identifiers")
    root=Path(os.getenv("CLAUDE_CONFIG_DIR") or Path.home()/".claude")/"projects"
    folder=root/re.sub(r"[^a-zA-Z0-9]","-",str(Path(project).resolve()))
    path=folder/parent/"subagents"/("agent-"+agent+".jsonl")
    if path.resolve(strict=True)!=path or not path.is_file():
        raise ValueError("redirected Claude child")
    return path


def transcript_identity(path,host,ticket=None,*,handback_id=None):
    """Inspect only the nominated native session. Never retain text or tool arguments."""
    model = None
    echoed = False
    pending=confirmed=None
    parent,agent=path.parent.parent.name,path.stem.removeprefix("agent-")
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.endswith("\n"):
                if ticket:
                    raise ValueError("incomplete native log")
                break
            event = json.loads(line)
            if host=="cc" and ticket and event.get("type") in ("assistant","user"):
                if event.get("sessionId",parent)!=parent or event.get("agentId",agent)!=agent:
                    raise ValueError("Claude transcript identity mismatch")
                confirmed=None
                parts=event.get("message",{}).get("content",[])
                if pending and event["type"]=="user" and isinstance(parts,list) and len(parts)==1:
                    result=parts[0]
                    if (result.get("type")=="tool_result" and result.get("tool_use_id")==pending
                            and result.get("is_error",False) is False
                            and event.get("agentId")==agent and event.get("sessionId")==parent):
                        confirmed=pending
                pending=None
            if event.get("type") in ("USER_INPUT","USER_MESSAGE","user"):
                echoed=False
            if host=="gemini" and event.get("type")=="PLANNER_RESPONSE":
                name=event.get("model")
                text=[event.get("content")]
                text.extend(call.get("args",{}).get("Message") for call in event.get("tool_calls",[])
                            if call.get("name")=="send_message")
            elif host=="cc" and event.get("type")=="assistant":
                message=event["message"]
                name=message.get("model")
                text=[t.get("text") for t in message["content"] if t.get("type")=="text"]
                calls=[t for t in message["content"] if t.get("type")=="tool_use"]
                if calls and ticket:
                    echoed=False
                    text=[]
                    call=calls[0]
                    if (len(calls)==1 and (body:=handback_message(call))
                            and event.get("agentId")==agent and event.get("sessionId")==parent
                            and name and name!="<synthetic>" and isinstance(call.get("id"),str)):
                        if isinstance(body,str) and matches(body,ticket):
                            pending=call["id"]
            else:
                continue
            if name and name!="<synthetic>":
                model=model_id(name)
            if ticket and any(text):
                if not name or name=="<synthetic>":
                    model=None
                echoed=(matches(text[0],ticket) if '/' in ticket and len(text)==1 else
                        '/' not in ticket and any(matches(part,ticket) for part in text))
    if handback_id and confirmed!=handback_id:
        raise ValueError("unconfirmed or mismatched Claude handback")
    if ticket and not (echoed or confirmed):
        raise ValueError("worker did not echo dispatch ticket")
    return model


def verify_usage(ctx,data,state):
    host, target, effort = state["selected"].split("/")
    parent = next(row for row in data["usage"] if row["id"]=="parent")
    child = next(row for row in data["usage"] if row["id"]!="parent")
    ticket = state["ticket"]
    sid = child.get("source_id","")
    if not isinstance(sid,str):
        raise ValueError("invalid worker source")
    if not sid or parent.get("source_id")==sid:
        raise ValueError("supply distinct native worker source_id")
    if host != ctx["host"]:
        # Never open a different host's logs implicitly.
        child["models"]=["unknown"]
        return
    if host=="codex":
        thread=state.get("parent_id") or os.getenv("CODEX_THREAD_ID") or parent.get("source_id")
        identity=codex_identity(thread,ctx["project"])
        parent["models"]=[identity or "unknown"]
        if identity:
            parent["source_id"]=thread
        actual=codex_identity(sid,ctx["project"],ticket,effort,thread)
        if ctx.get("check_review"):
            for row in data["usage"]:
                if row["id"]=="review":
                    peer=codex_identity(row["source_id"],ctx["project"],state.get("review_ticket",ticket),parent=thread)
                    row["models"]=[peer or "unknown"]
                    if not peer:
                        data["complete"]=False
                        print("REVIEWER MODEL UNVERIFIED")
    elif host=="cc":
        root=Path(os.getenv("CLAUDE_CONFIG_DIR") or Path.home()/".claude")/"projects"
        folder=root/re.sub(r"[^a-zA-Z0-9]","-",str(Path(ctx["project"]).resolve()))
        files=list(folder.glob("*/subagents/agent-"+sid+".jsonl")) if re.fullmatch("[a-f0-9]{8,64}",sid) else []
        actual=None
        if len(files)==1:
            session=files[0].parents[1]
            actual=transcript_identity(files[0],host,ticket)
            if session.name!=parent.get("source_id"):
                raise ValueError("unexpected Claude parent")
            parent["source_id"]=session.name
            parent["models"]=[transcript_identity(session.with_suffix(".jsonl"),host) or "unknown"]
        else:
            parent["models"]=["unknown"]
    else:
        def model(key,proof=None):
            if not re.fullmatch("[0-9a-f-]{36}",key or ""):
                return None
            path=Path.home()/".gemini/antigravity-cli/brain"/key/".system_generated/logs/transcript.jsonl"
            if path.is_file():
                return transcript_identity(path,host,proof)
        parent["models"]=[model(parent.get("source_id")) or "unknown"]
        actual=model(sid,ticket)
    if ctx.get("check_review") and host in ("cc","gemini"):
        for row in data["usage"]:
            if row["id"]!="review":
                continue
            key=row["source_id"]
            peer=None
            if host=="gemini":
                peer=model(key,state.get("review_ticket",ticket))
            elif len(files)==1 and re.fullmatch("[a-f0-9]{8,64}",key):
                path=session/"subagents"/("agent-"+key+".jsonl")
                if path.is_file():
                    peer=transcript_identity(path,host,state.get("review_ticket",ticket))
            row["models"]=[peer or "unknown"]
            if not peer:
                data["complete"]=False
    if actual and actual not in (target,target+"-"+effort):
        raise ValueError("native worker differs from locked selection")
    child["models"]=[actual or "unknown"]
    if not actual:
        data["complete"]=False
        print("WORKER MODEL UNVERIFIED")

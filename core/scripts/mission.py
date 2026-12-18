"""Local, single-writer record for one agreed unit of work. Python 3.10+."""
import argparse
from datetime import datetime, timezone
import json
import re
import secrets
from pathlib import Path
import sys
from uuid import uuid4
from storage import role_key,digest,encode,read,decode,save,exclusive,sealed,load_state
from evidence import need as require, nonempty,prepare,verify

MODES = ("lite", "research", "full", "strategy", "investigation")
ACTIONS = "init preflight lock packet draft child replace-reviewer handback host-run salvage status check audit submit verify review challenge retry pause resume stop finish fail blocked sync".split()


def validate(plan):
    require(isinstance(plan, dict) and plan.get("mode") in MODES, "invalid mode")
    for key in ("agreement", "reply", "owner", "scope"):
        require(nonempty(plan.get(key)), "missing " + key)
    require(plan.get("approved") is True, "approval required")
    cases = plan.get("cases")
    require(isinstance(cases, dict) and cases and all(
        nonempty(k) and nonempty(v) for k, v in cases.items()), "need named checks")
    require(type(plan.get("independent")) is bool, "set independent explicitly")
    if plan["mode"] in ("research", "full", "strategy"):
        require(plan["independent"], "independent review required")


def fileproof(path):
    data = path.read_bytes()
    require(data.strip(), "empty evidence")
    return {"file": str(path.resolve(strict=True)), "sha256": digest(data)}


def recheck(state,*,retry=False):
    for item in state.get("execution_files", []):
        require(fileproof(Path(item["file"])) == item, "execution evidence changed")
    drift=None
    items=[(Path(state["evidence_root"])/v["relative"],dict(file=v["file"],sha256=v["sha256"]),"attachment changed")
           for v in state.get("attachments",[])]
    items.extend((Path(v["file"]),v,"file changed since capture") for v in state["proof"].values())
    for path,expected,message in items:
        actual=fileproof(path)
        if actual!=expected:
            require(retry and actual["file"]==expected["file"],message)
            drift=message
    return drift


def authority(plan):
    cap=plan.setdefault("max_retries",0)
    require(type(cap) is int and 0<=cap<=5,"max_retries must be 0..5")
    require(plan.get("cost_display","on-demand") in ("off","on-demand","detailed","always"),"invalid cost display")
    if "required_env" in plan:
        require(plan.get("contracts") and all(x.get("env")==plan["required_env"]
                for x in plan["contracts"].values()), "wrong acceptance environment")
    if plan.get("execution"):
        require("limits" in plan,"explicit role limits required for dispatch")
    if "limits" in plan:
        limits=plan["limits"]
        require(isinstance(limits,dict) and set(limits)=={"parents","builders","reviewers","source","unit"},
                "specify session and role limits with approval source and unit")
        require(all(type(limits[k]) is int and limits[k]>=0 for k in ("parents","builders","reviewers"))
                and nonempty(limits["source"]) and nonempty(limits["unit"]), "invalid limits")
        if plan.get("execution"):
            require(limits["parents"] and limits["builders"] and
                    (not plan["independent"] or limits["reviewers"]), "dispatch exceeds approval")


def roles(state,plan=None):
    if plan and (state.get("exit_proof") or "review_ticket" in state or
                 any("failed_reviewer" in e or "exit_proof" in e for e in state.get("history",()))):
        from execution import role_host
        require(role_host(plan,"reviewer")!="codex","unverified legacy Codex exit, preserve seat or stop")
    return dict(parents={state[k] for k in ("parent_id","bridge_id") if k in state},
                builders=set(state.get("builders",[])),reviewers=set(state.get("reviewers",[])))


def direct(state):
    if "children" in state:
        return set()
    labels=set()
    for e in state.get("history",[]):
        if e["action"]!="review":
            continue
        if "direct_reviewer" in e:
            label=e["direct_reviewer"]
        else:  # Older records: trust only the exact accepted review.
            item=e["evidence"]
            raw=Path(item["file"]).read_bytes()
            require(digest(raw)==item["sha256"],"unverified prior reviewer")
            doc=decode(raw)
            label=doc["reviewer"] if doc["independent"] else None
        if label is not None:
            labels.add(label)
    return labels


def check_roles(plan,state,inherited):
    active=roles(state,plan)
    for key,ids in active.items():
        ids.update(inherited.get(key,()))
    active["reviewers"].update(inherited.get("direct",()))
    active["reviewers"].update(direct(state))
    active={k:{role_key(v) for v in ids} for k,ids in active.items()}
    owners=inherited.get("owners",set())
    require(not owners.intersection(r.strip().casefold() for r in active["reviewers"]), "past owner cannot review")
    require(not active["parents"] & active["reviewers"], "past parent cannot review")
    require(not active["builders"] & active["reviewers"], "past builder cannot review")
    if "limits" in plan:
        for key,ids in active.items():
            require(len(ids)<=plan["limits"][key],key+" limit exhausted")
    return active


def previous(plan,inherited=None):
    """Only inherit from a completed, unchanged predecessor."""
    current=plan
    visited = set()
    spent = 0
    while "previous" in plan:
        ref = plan["previous"]
        folder = Path(ref["dir"]).resolve(strict=True)
        require(folder not in visited, "cyclic handoff")
        visited.add(folder)
        state = load_state(folder / "state.json")
        path = folder / "plan.json"
        require(ref["pin"] == state["pin"] == digest(path.read_bytes())
                and state["phase"] == "PASS"
                and ref["version"] == state["proof"]["submit"]["sha256"], "invalid handoff")
        recheck(state)
        spent += state["retries"]
        plan = read(path)
        if current.get("protocol")=="2.4":
            require(current["max_retries"]<=plan.get("max_retries",5),"cannot widen retry limit")
            for key in ("parents","builders","reviewers"):
                if "limits" in plan:
                    require("limits" in current and current["limits"][key]<=plan["limits"][key],"cannot widen role limits")
            if inherited is not None:
                # Owner labels are conflict evidence, never additional seats or cost sources.
                require(nonempty(plan.get("owner")), "unverified previous owner")
                inherited.setdefault("owners",set()).add(plan["owner"].strip().casefold())
                inherited.setdefault("direct",set()).update(direct(state))
                for key,ids in roles(state,plan).items():
                    inherited[key].update(ids)
    require(spent <= current.get("max_retries",5), "invalid retry total")
    return spent


CLOSED=("PASS","FAIL","BLOCKED","STOPPED")


def summary(plan,s,guarded):
    proof=s["proof"]
    total=s["inherited"]+s["retries"]
    result=dict(protocol=plan.get("protocol","legacy"),risk=plan.get("risk"),
                mode=plan["mode"],phase=s["phase"],retries=s["retries"],total=total,
                review_level=s.get("review_level","unverified"),
                remaining=plan.get("max_retries",5)-total,
                required_env=plan.get("required_env"),
                planned_environments={k:v["env"] for k,v in plan.get("contracts",{}).items()},
                environments={k:v["env"] for k,v in plan.get("contracts",{}).items()} if "verify" in proof else {},
                version=proof.get("submit",{}).get("sha256"))
    if guarded:
        import execution
        result.update(runner=s["runner"],children=s["children"],next_step=execution.recovery(s),
                      salvage=execution.host_summary(s.get("salvage")),
                      host_result=execution.host_summary(s.get("host_result")))
    if plan.get("challenge_protocol")==1:
        from challenge import summary as challenge_summary
        result["challenge"]=challenge_summary(plan,s.get("challenge"))
        if s["phase"]=="CHALLENGE":
            result["next_step"]="retry or stop" if s.get("challenge") else "challenge"
    if s.get("attempt"):
        result["attempt"]=s["attempt"]
        if s["attempt"]["status"] in ("INTERRUPTED","RUNNING"):
            result["next_step"]="wait" if s["attempt"]["status"]=="RUNNING" else "inspect then retry or stop"
    result.update((k,s[k]) for k in ("cleanup_warnings","missing_sources") if s.get(k))
    if s["phase"]=="C" and s.get("children",{}).get("reviewer",{}).get("status")=="failed":
        result["next_step"]="check remaining reviewer approval before replace-reviewer or stop"
    if s["phase"] in CLOSED:
        result["next_step"]="closed"
    elif guarded:
        result["next_step"]=execution.codex_error(plan,s) or result["next_step"]
    return result


def close_dispatch(plan,s,report,guarded,rc3,blind_mode,inherited=None):
    proof,ctx=s["proof"],plan["learning"]
    require(report, "missing worker report")
    data=report if isinstance(report,dict) else read(report)
    usage=data.get("usage", [])
    require(any(x.get("id")=="parent" for x in usage) and
            any(x.get("id")!="parent" for x in usage), "include parent and worker usage")
    from identity import verify_usage
    if guarded:
        import execution
        builder=execution.delivered(s,"builder",proof["submit"]["sha256"])
        require(usage[0].get("id")=="parent" and usage[0].get("source_id")==s["parent_id"]
                and usage[1].get("id")=="worker" and usage[1].get("source_id")==builder,
                "usage does not match native dispatch")
        if plan["independent"] or "reviewer" in s["children"]:
            reviewer=execution.delivered(s,"reviewer",proof["review"]["sha256"])
            require(any(row.get("id")=="review" and row.get("source_id")==reviewer for row in usage),
                    "missing independent review receipt")
        if rc3:
            ctx=dict(ctx,project=str(execution.workspace(plan)),check_review=True)
    if blind_mode:
        import blind
        require(sum(x["id"]=="review" for x in usage)==1,"one review receipt required")
        ctx["check_review"]=False
        blind.identities(plan,s,usage,ctx["project"])
        s["review_level"]="cross-family process isolation"
    if plan.get("native_receipts"):
        from blind import recheck_native
        for role,doc in s["children"].items():
            expected=s["selected"].split("/")[1] if role=="builder" else plan["reviewer_model"]
            recheck_native(s,doc,role,"cc",expected,ctx["project"],required=True)
    verify_usage(ctx,data,s)
    mark_coverage(s,usage,inherited,data.get("complete") is True)


def mark_coverage(s,usage,inherited,complete):
    inherited={k:v for k,v in (inherited or {}).items() if k not in ("owners","direct")}
    known=set().union(*roles(s).values(),*(inherited or {}).values())
    missing=known-{row.get("source_id") for row in usage}
    if missing:
        s["missing_sources"]=sorted(missing)
    if missing or not complete:
        s["partial_cost"] = True
    s["verified_usage"] = usage


def advance(plan,s,args,event,root,guarded,blind_mode,inherited):
    """Validate A/B/C evidence before the single write in main."""
    if guarded:
        import execution
    phase,proof,pin,action=s["phase"],s["proof"],s["pin"],args.action
    expected = {"submit": "A", "verify": "B", "review": "C"}
    require(phase == expected[action] and args.file, "wrong phase or missing --file")
    recheck(s)
    item = fileproof(args.file)
    if action == "submit":
        if guarded:
            execution.delivered(s,"builder",item["sha256"])
        require(nonempty(args.method) and args.method == s.get("method", args.method),
                "supply agreed --method")
        s["method"] = event["method"] = args.method
        s["phase"] = "B"
    else:
        doc = read(args.file)
        common = {"round", "pin", "version"}
        fields = {"actual"} if action == "verify" else {
            "verification", "reviewer", "reproduction", "independent", "unresolved",
            "verdict", "rechecked"}
        if blind_mode and action=="review":
            fields.add("draft_sha256")
            require(s.get("draft") and doc["draft_sha256"]==s["draft"]["sha256"]
                    and not s["draft"]["content"]["issues"],"missing draft or unresolved blind findings")
        require(set(doc) == common | fields, "unexpected or missing fields")
        require(type(doc["round"]) is int and doc["pin"] == pin and doc["version"] == proof["submit"]["sha256"]
                and doc["round"] == s["retries"] + 1, "wrong task/version/round")
        if action == "verify":
            if guarded and s["runner"]=="host":
                result=s.get("host_result",{})
                require(result.get("ok") is True and doc["actual"][result["case"]]["observed"]==result["observed"],
                        "missing passing host assessment or substituted receipt")
            require(doc["actual"].keys() == plan["cases"].keys(), "case mismatch")
            for key, result in doc["actual"].items():
                require(set(result) == {"ok", "observed", "expected"}
                        and result["ok"] is True and nonempty(result["observed"])
                        and result["expected"] == plan["cases"][key], "failed check " + key)
            if plan.get("protocol") in ("2.3","2.4"):
                s["attachments"] = verify(plan, doc, root)
                s["evidence_root"] = str(root.resolve())
            s["phase"] = "C"
        else:
            if guarded and (plan["independent"] or doc["independent"] or "reviewer" in s["children"]):
                require(execution.delivered(s,"reviewer",item["sha256"])==doc["reviewer"]
                        and doc["independent"] is True,"wrong independent reviewer")
            typed=plan.get("protocol") in ("2.3","2.4") and bool(plan.get("contracts"))
            def reviewed(v):
                if not typed:
                    return nonempty(v)
                return (isinstance(v,dict) and set(v)=={"verdict","evidence"}
                        and v["verdict"]=="PASS" and nonempty(v["evidence"]))
            require(doc["verdict"] == "PASS"
                    and type(doc["independent"]) is bool
                    and doc["rechecked"].keys() == plan["cases"].keys()
                    and all(reviewed(v) for v in doc["rechecked"].values())
                    and doc["verification"] == proof["verify"]["sha256"]
                    and nonempty(doc["reviewer"]) and nonempty(doc["reproduction"])
                    and doc["unresolved"] == [], "review incomplete")
            if plan["independent"] or doc["independent"]:
                if not guarded and plan.get("protocol")=="2.4":
                    event["direct_reviewer"]=doc["reviewer"].strip()
                    check_roles(plan,dict(s,reviewers=[event["direct_reviewer"]]),inherited)
                require(doc["independent"] is True and
                        doc["reviewer"].strip().casefold() != plan["owner"].strip().casefold(),
                        "independent reviewer required")
            if not guarded:
                event.setdefault("direct_reviewer",None)
            s["phase"] = "CHALLENGE" if plan.get("challenge_protocol")==1 else "READY"
    proof[action] = event["evidence"] = item


def builder_hosts(plan,*hosts):
    require(not plan.get("native_receipts") or set(hosts)<={"cc"},"non-blind Claude dispatch requires a same-host Claude builder")


def repair(plan,s,args,event,root,inherited,guarded,blind_mode):
    phase,proof,spent=s["phase"],s["proof"],s["inherited"]
    action,ctx,routed=args.action,plan.get("learning") or {},bool(s.get("ticket"))
    require((phase == "PAUSED") == (action == "resume")
            and nonempty(args.reason) and nonempty(args.method),
            "use resume when paused, supply --reason and next --method")
    if guarded:
        import execution
        roles(s,plan)
        execution.ready_for_retry(s)
        event["children"]=s.pop("children")
        s["children"]={}
        event["host_result"]=s.pop("host_result",None)
    s.pop("resume", None)
    require(spent + s["retries"] < plan.get("max_retries",5), "retry budget exhausted")
    old = s.get("method")
    failed = s["failed"]
    if old:
        failed[old] = failed.get(old, 0) + 1
    require(failed.get(args.method, 0) < 2, "change method after two failures")
    if routed and plan["protocol"] in ("2.2","2.3","2.4") and args.reason.startswith("quality:"):
        from ranking import worker
        tiers={worker(c):c.get("tier",0) for c in ctx["candidates"]}
        approved=ctx.get("escalate") is True and ctx["routing_mode"] in ("smart","hybrid")
        ranked=read(root/"advice.json")["routing"]["ranked"]
        higher=[r["worker"] for r in ranked if tiers[r["worker"]]>tiers[s["selected"]]]
        require(approved and higher, "no approved higher tier, pause for decision")
        if blind_mode:
            import blind
            blind.distinct(plan,higher[0])
        if "limits" in plan:
            require(len(check_roles(plan,s,inherited)["builders"])<plan["limits"]["builders"],"no additional builder approved")
        builder_hosts(plan,higher[0].split("/")[0])
        event["previous_worker"]=s["selected"]
        s.update(selected=higher[0],ticket=secrets.token_hex(12))
        if guarded:
            s.pop("builder_id",None)
        else:
            print("DISPATCH",s["selected"],s["ticket"])
    if routed and plan["protocol"]=="2.4" and "previous_worker" not in event:
        builder_hosts(plan,s["selected"].split("/")[0])
        s["ticket"]=secrets.token_hex(12)
        event["new_round"]=True
    event.update(reason=args.reason, method=args.method, prior=proof, attachments=s.pop("attachments", []))
    if "attempt" in s:
        prior=event["prior_attempt"]=s.pop("attempt")
        if "discarded" in prior:
            event.update(discarded=prior.pop("discarded"),drift=prior.pop("drift"))
    s.pop("exit_proof",None)
    s.pop("review_ticket",None)
    s.pop("draft",None)
    s.pop("challenge",None)
    s.update(retries=s["retries"] + 1, method=args.method, phase="A", proof={})


def replace_reviewer(plan,s,inherited,rc3,reason,event):
    require(rc3 and s["phase"]=="C" and nonempty(reason),"need reason and active review")
    recheck(s)
    current=s["children"].get("reviewer",{})
    require(s.get("exit_proof") and s["exit_proof"] in s.get("execution_files",[]),"missing verified exit")
    require(current.get("status")=="failed","only replace a failed reviewer")
    require(len(check_roles(plan,s,inherited)["reviewers"])<plan["limits"]["reviewers"],
            "no additional reviewer approved")
    require(not s.get("draft",{}).get("content",{}).get("issues"),"resolve prior objections first")
    event.update(reason=reason,exit_proof=s.pop("exit_proof"),failed_reviewer=s["children"].pop("reviewer"),
                 prior_draft=s.pop("draft",None))
    s["review_ticket"]=secrets.token_hex(12)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("task", type=Path)
    for option in ("--plan","--file","--report","--driver"):
        parser.add_argument(option,type=Path)
    for option in ("--pin","--reason","--method","--ticket","--reviewed"):
        parser.add_argument(option)
    parser.add_argument("--runner",choices=("host","worker"))
    parser.add_argument("--native-log",type=Path,action="append")
    args = parser.parse_args()
    # Serialize state writers across runner execution and receipt persistence.
    if args.action=="init" or not (args.task/"plan.json").is_file():
        return operate(args)
    readonly=args.action in ("status","audit","check","packet","handback")
    with exclusive(args.task/".writer",readonly) as active:
        return operate(args,active=active)


def initialize(args,root,agreement):
    require(args.plan, "supply --plan")
    plan = read(args.plan)
    validate(plan)
    # Existing pins remain readable. For new tasks require an explicit second-turn answer.
    reply = plan["reply"].strip().casefold().rstrip("。.!！ ")
    require(reply != plan["agreement"].strip().casefold().rstrip("。.!！ ") and
            re.fullmatch(r"(?:yes|approved|confirmed|確認|確定|同意|批准|可以|好|開始|照做|確認[，, ]*照(?:你|呢|原|上述|以上|啱啱|嘅|個|份|完整|最新|定好|啱先|剛才|提供|提出|所)*方案(?:開始做|執行|開始|做))", reply),
            "need separate explicit confirmation of latest plan (確認 / yes)")
    prepare(plan)
    if "features" in plan or "chart" in plan:
        from features import bind
        bind(plan)
        plan["project_root"]=str(Path.cwd().resolve())
    plan["protocol"] = "2.4"
    authority(plan)
    ctx=plan.get("learning") or {}
    if ctx:
        from preferences import policy,restrict
        plan["learning"]=ctx=policy(ctx)
        if "cost_display" in plan:
            plan["learning"]=ctx=restrict(dict(ctx,cost_display=plan["cost_display"]))
    if ctx.get("candidates") or ctx.get("dispatch"):
        import execution
        execution.validate(plan)
        plan["dispatch_protocol"]="rc3"
    else:
        require("execution" not in plan and "dispatch_protocol" not in plan, "execution requires dispatch")
    require("native_receipts" not in plan,"reserved receipt protocol")
    if plan.get("execution") and ctx["host"]=="cc" and "blind" not in plan:
        plan["native_receipts"]=1
        builder_hosts(plan,*(c["host"] for c in ctx.get("candidates",[])))
        if plan["independent"] or "reviewer_model" in plan:
            from identity import model_id
            require(model_id(plan.get("reviewer_model")).startswith("claude-"),"lock Claude reviewer_model")
    if "blind" in plan:
        import blind
        blind.eligible(plan)
        if plan["blind"]["host"]!=ctx["host"]:
            require(plan["limits"]["parents"]>=2,"bridge parent not approved")
    require("challenge_protocol" not in plan,"reserved challenge field")
    if "blind" in plan or "challenge" in plan or plan["risk"]=="R3":
        from challenge import prepare as prepare_challenge
        prepare_challenge(plan)
    plan["task_id"] = uuid4().hex
    previous(plan)
    root.mkdir(parents=True, exist_ok=False)
    save(agreement, plan)
    print("DRAFT", digest(agreement.read_bytes()))


def lock_task(root,plan,pin,spent,routed,guarded,probe):
    ctx=plan.get("learning") or {}
    record=root/"state.json"
    if plan.get("protocol") in ("2.3","2.4") and "features" in plan:
        from features import bind
        require(str(Path.cwd().resolve())==plan["project_root"],"wrong project")
        bind(plan)
    if ctx:
        from coach import scope
        scope(ctx)
    require(not record.exists(), "already locked")
    permit = {}
    if guarded:
        permit.update(preflight=probe,runner=plan["execution"]["runner"],execution_files=[],children={})
    table={}
    if ctx and ctx.get("cost_display")!="off":
        import prices
        table=prices.load()
        save(root/"prices.json",table)
        permit["price_hash"]=digest((root/"prices.json").read_bytes())
    if routed:
        from coach import opening
        opening(root,ctx,table if ctx.get("cost_display")!="off" else None)
        path = root / "advice.json"
        advice = read(path)
        selected = advice["routing"]["selected"]
        require(selected, "no eligible worker, do not dispatch")
        builder_hosts(plan,selected.split("/")[0])
        if "blind" in plan:
            import blind
            blind.distinct(plan,selected)
            permit["bridged"]=plan["blind"]["host"]!=ctx["host"]
        ticket = secrets.token_hex(12)
        advice["ticket"] = ticket
        save(path,advice)
        permit.update(ticket=ticket, selected=selected, advice=digest(path.read_bytes()))
    save(record,sealed(dict(**permit,pin=pin,phase="A",retries=0,inherited=spent,
                           failed={},proof={},history=[],started_at=datetime.now(timezone.utc).isoformat())))
    print("LOCK", pin)
    if routed:
        print("DISPATCH",selected,ticket)
    elif ctx and ctx.get("enable_learning",True):
        try:
            from coach import opening
            opening(root, plan["learning"],table)
        except Exception as exc:
            print("ADVICE BLOCKED: "+str(exc),file=sys.stderr)


def register_child(plan,s,args,root,event,inherited,rc3,blind_mode):
    import execution
    ctx,cfg,pin=plan["learning"],plan["execution"],s["pin"]
    require(args.file,"provide native event")
    recheck(s)
    doc=read(args.file)
    host=execution.role_host(plan,doc["role"])
    if doc.get("status") in ("started","resumed"):
        current_probe=read(root/"preflight.json")
        execution.prechecked(plan,pin,current_probe,cfg["runner"],live=cfg["runner"]=="host")
        require(all(current_probe[k]==s["preflight"][k] for k in ("executable","version")),"runtime changed")
    if (blind_mode or plan.get("native_receipts")) and doc["status"]=="delivered":
        import blind
        if blind_mode and doc["role"]=="reviewer":
            require(s.get("draft"),"lock first draft before final review")
        event["attestation"]=blind.attest(plan,s,doc,args.native_log,doc["role"],doc["sha256"])
    elif rc3 and doc["role"]=="reviewer" and doc["status"]=="failed":
        from native_events import confirm_exit
        require(args.native_log and len(args.native_log)==1,"one frozen native exit log required")
        path=args.native_log[0].resolve(strict=True)
        raw=path.read_bytes()
        confirm_exit(host,doc,raw)
        s["exit_proof"]=event["exit_proof"]=dict(file=str(path),sha256=digest(raw))
        s["execution_files"].append(s["exit_proof"])
    elif args.native_log:
        from native_events import observe
        context={}
        if (plan["protocol"]=="2.4" and doc["status"]=="delivered"
                and doc["role"]=="builder" and host==ctx["host"]):
            context=dict(project=execution.workspace(plan),model=s["selected"].split("/")[1],proof=s["ticket"])
            if host=="cc":
                from blind import marker
                context["marker"]=marker(s,"builder",doc["sha256"])
        signal=observe(host,doc["parent"],doc["agent"],execution.role_ticket(s,doc["role"]),args.native_log,**context)
        require(signal["started"] and signal["state"]!="incomplete","unmatched or incomplete native stream")
        if doc["status"]=="delivered":
            require(signal["state"]=="reported","native stream does not establish child handoff")
        event["native"]=signal
    execution.child(s,doc)
    check_roles(plan,s,inherited)
    if rc3 and doc["status"]=="resumed" and (blind_mode or (host=="codex" and args.native_log)):
        require(args.native_log and signal["state"] not in ("failed","unverified","errored"),"need matching live native log")
    if rc3 and host=='cc' and doc['status']=='resumed':
        from context_guard import inspect
        event['context']=inspect(args.native_log,doc['parent'],doc['agent'])
        require(event['context']['decision']!='STOP','Claude context risk, stop continuation')
    event["child"]=doc


def require_finish(plan,s):
    if s["phase"]=="CHALLENGE":
        if s.get("challenge"):
            raise ValueError("challenge failed or invalid; inspect receipt, retry or stop")
        raise ValueError("missing independent challenge; run challenge --driver <approved-file> --reviewed <submit-sha256> before finish")
    require(s["phase"]=="READY","verification or review missing")
    recheck(s)
    require(set(s["proof"])=={"submit","verify","review"},"incomplete record")
    if plan.get("challenge_protocol")==1:
        from challenge import require_pass
        require_pass(plan,s)


def seal_report(plan,s,path,routed,guarded,rc3,blind_mode,inherited):
    dispatch=routed and s["phase"]=="PASS"
    require(path or not dispatch,"missing worker report")
    if not path:
        return
    raw=path.read_bytes()
    data=decode(raw)
    if dispatch:
        close_dispatch(plan,s,data,guarded,rc3,blind_mode,inherited)
    else:
        mark_coverage(s,data.get("usage",[]),inherited,data.get("complete") is True)
    from billing import receipt
    bill=receipt(data,mode="off")
    if plan.get("learning"):
        from coach import validate_report
        validate_report(plan["learning"],data,bill,routed)
    s["report_hash"]=digest(raw)


def settle(plan,s,pending,recovered=False,retry=False):
    attempt=s["attempt"]
    event,result=pending["event"],pending["result"]
    action=attempt["action"]
    require(pending["id"]==attempt["id"] and event["action"]==action
            and attempt["round"]==event["round"]==s["retries"]+1 and event["before"]==s["phase"],
            "stale receipt")
    if recovered and action in ("challenge","host-run"):
        from execution import validate_checkpoint
        validate_checkpoint(plan,s,result)
    drift=recheck(s,retry=retry and action in ("challenge","host-run"))
    if drift:
        attempt.update(status="INTERRUPTED",discarded=pending,drift=drift)
        return
    if action=="salvage":
        result=dict(result,sha256=attempt["version"],agent=s["children"]["builder"]["agent"],
                    round=attempt["round"],delivery=False)
        s["salvage"]=event["diagnostic"]=result
    else:
        require(attempt["version"]==s["proof"]["submit"]["sha256"],"changed version")
        key="challenge" if action=="challenge" else "host_result"
        s[key]=event[key]=result
        if action=="challenge" and result["ok"]:
            from challenge import require_pass
            require_pass(plan,s)
            s["phase"]="READY"
    attempt["status"]="PASSED" if result["ok"] else "FAILED"
    event.update(attempt=attempt,after=s["phase"])
    if recovered:
        event["recovered"]=True
    s["history"].append(event)


def assessment(plan,s,args,event):
    import execution
    action,root=args.action,args.task
    record=root/"state.json"
    def begin(version):
        if action=="salvage":
            s["salvage_used"]=True
        s["attempt"]=dict(action=action,round=event["round"],version=version,id=uuid4().hex,status="RUNNING")
        save(record,sealed(s))
        def checkpoint(result):
            s["pending"]=dict(id=s["attempt"]["id"],event=event,result=result)
            save(record,sealed(s))
        return checkpoint

    recheck(s)
    if action=="salvage":
        result=execution.salvage(plan,s,root,args.reviewed,begin=begin)
        if not args.reviewed:
            print(json.dumps(result))
            return
    elif action=="host-run":
        require(s["phase"]=="B" and s["runner"]=="host" and not s.get("host_result"),
                "host assessment not authorized or already attempted")
        result=execution.host_run(plan,s,root,args.reviewed,begin=begin)
    else:
        require(plan.get("challenge_protocol")==1 and s["phase"]=="CHALLENGE" and "challenge" not in s,
                "need a fresh reviewed round and approved challenge")
        from challenge import run,summary as challenge_summary
        result=challenge_summary(plan,run(plan,s,root,args.driver,args.reviewed,begin=begin))
    settle(plan,s,s.pop("pending"))
    save(record,sealed(s))
    print(json.dumps(result))
    if action=="challenge":
        require(result["ok"],"counterexample or invalid challenge, inspect saved receipt")
    if action=="host-run":
        require(result["ok"],"host suite failed; inspect saved report")
    print(s["phase"])


def inspect_record(plan,s,args,guarded,routed,rc3):
    action,root,phase=args.action,args.task,s["phase"]
    ctx=plan.get("learning") or {}
    if action=="handback":
        require(rc3 and ctx["host"]=="cc","need Claude builder dispatch")
        recheck(s)
        from handback import recover
        print(json.dumps(recover(plan,s,args.native_log)))
        return
    if action in ("status","audit","check"):
        output=s if action=="audit" else summary(plan,s,guarded)
        try:
            recheck(s)
            if routed and action=="status":
                require(digest((root/"advice.json").read_bytes())==s["advice"],"advice changed")
        except (ValueError,OSError):
            if action!="status":
                raise
            output.update(integrity="changed",next_step="inspect changed evidence or stop",review_level="unverified")
        print(json.dumps(output,ensure_ascii=False))
        return
    if action == "sync":
        require(phase in CLOSED and phase!="STOPPED" and plan.get("learning"), "need a closed learning task")
        require(s.get("report_hash") or not args.report,"cannot introduce an unsealed report")
        recheck(s)
        if s.get("report_hash"):
            require(args.report and digest(args.report.read_bytes()) == s["report_hash"], "use original report")
        from coach import closing_report
        closing_report(root,plan,s,phase,args.report)


def operate(args,active=False):
    action, root = args.action, args.task
    agreement, record = root / "plan.json", root / "state.json"
    if action=="init":
        return initialize(args,root,agreement)
    raw = agreement.read_bytes()
    plan = decode(raw)
    validate(plan)
    pin = digest(raw)
    require(args.pin == pin, "use original --pin")
    inherited=roles({})
    spent = previous(plan,inherited) if action not in ("status", "stop", "pause") else 0
    ctx = plan.get("learning") or {}
    routed = plan.get("protocol") in ("2.1","2.2","2.3","2.4") and (ctx.get("candidates") or ctx.get("dispatch"))
    rc3 = routed and plan.get("dispatch_protocol")=="rc3"
    guarded = routed and (rc3 or plan.get("dispatch_protocol")=="rc2")
    blind_mode=plan.get("protocol")=="2.4" and "blind" in plan
    if blind_mode:
        import blind
        if action in ("packet","draft","child","replace-reviewer","review","finish","retry","resume","lock"):
            from preferences import policy
            blind.eligible(dict(plan,learning=policy(ctx)))
    if guarded:
        import execution
        cfg=plan["execution"]
        if rc3 and action not in ("check","status","audit","blocked","stop","fail","sync"):
            execution.workspace(plan)
    if action=="salvage":
        require(guarded and rc3 and cfg["runner"]=="host","need RC3 host plan")
    if guarded and action in ("salvage","preflight","lock","child","handback","submit","host-run","verify","review","resume","finish","retry"):
        execution.require_project(plan)
    if action in ("preflight","child","replace-reviewer","host-run"):
        require(guarded,"requires an RC2 dispatch")
    if action=="preflight":
        require(cfg["runner"]==args.runner, "runner not authorized")
        receipt=execution.probe(plan,pin)
        save(root/"preflight.json",receipt)
        print(json.dumps(receipt))
        return
    if args.native_log:
        require(action in ("child","draft","handback") or (rc3 and action in ("resume","retry") and ctx["host"]=="cc"),"unexpected native log")
    if guarded and action in ("lock","resume","retry","replace-reviewer","host-run","salvage"):
        probe=read(root/"preflight.json")
        execution.prechecked(plan,pin,probe,cfg["runner"],live=cfg["runner"]=="host")
    if routed and action in ("lock","submit","retry","resume","host-run","child","replace-reviewer","handback") and plan["protocol"] in ("2.2","2.3","2.4"):
        from preferences import policy
        current=policy(ctx)
        require(current["routing_mode"]==ctx["routing_mode"] and current.get("only")==ctx.get("only"),
                "settings changed, reconfirm before dispatch")
        require(not ctx["public_data"] or current["public_data"], "external data disabled")
    if action=="lock":
        return lock_task(root,plan,pin,spent,routed,guarded,probe if guarded else None)
    s = load_state(record)
    require(s["pin"] == pin, "agreement changed")
    if guarded and action not in ("status","audit","check","sync","pause","stop","blocked","fail"):
        if error:=execution.codex_error(plan,s):
            raise ValueError(error)
    if routed and action not in ("stop","blocked","fail","pause","status"):
        require(s.get("ticket") and digest((root/"advice.json").read_bytes()) == s["advice"],
                "missing or modified dispatch advice")
        if action == "submit":
            require(args.ticket == s["ticket"], "need --ticket echoed by locked worker")
    if plan.get("protocol") in ("2.3","2.4") and "features" in plan and action in ("verify","review","finish"):
        from features import bind
        require(str(Path.cwd().resolve())==plan["project_root"],"wrong project")
        bind(plan, during=True)
    attempt=s.get("attempt",{})
    if attempt.get("status")=="RUNNING" and not active:
        if not s.get("pending") or action in ("stop","fail","blocked"):
            attempt["status"]="INTERRUPTED"
        else:
            try:
                settle(plan,s,s.pop("pending"),True,retry=action=="retry")
            except (ValueError,OSError):
                if action!="status":
                    raise
                attempt["status"]="INTERRUPTED"
    if attempt.get("status")=="INTERRUPTED":
        require(action in ("status","audit","check","retry","stop","fail","blocked"),
                "attempt interrupted; inspect, then authorized retry or stop")
    phase,proof=s["phase"],s["proof"]
    if action not in ("status", "stop", "pause"):
        require(s["inherited"] == spent, "handoff changed")
    if action in ("handback","status","audit","check","sync"):
        return inspect_record(plan,s,args,guarded,routed,rc3)
    require(phase not in CLOSED, "closed task")
    event = dict(action=action, before=phase, round=s["retries"] + 1)
    if guarded and action in ("salvage","verify","review","challenge","finish"):
        for name,expected_hash in cfg["inputs"].items():
            execution.source(Path.cwd().resolve(),name,expected_hash)
    if guarded and action in ("resume","retry","replace-reviewer","host-run","salvage"):
        require(probe["executable"]==s["preflight"]["executable"] and
                probe["version"]==s["preflight"]["version"],"runner changed")
        event["preflight"]=probe
    if guarded and rc3 and ctx['host']=='cc' and action in ('resume','retry') and s.get('builder_id'):
        from context_guard import inspect
        report=inspect(args.native_log,s['parent_id'],s['builder_id'])
        require(report['decision']!='STOP','Claude context risk, stop continuation: '+json.dumps(report))
        event['context']=report
    if action in ("host-run","salvage","challenge"):
        return assessment(plan,s,args,event)
    if action in ("packet","draft"):
        require(blind_mode and phase=="C","blind review requires verified version")
        recheck(s)
        if action=="packet":
            require(not s.get("draft"),"already frozen")
            print(json.dumps(blind.packet(plan,s),ensure_ascii=False))
            return
        require(args.file,"draft file required")
        doc=read(args.file)
        blind.freeze(plan,s,doc)
        item=fileproof(args.file)
        event["attestation"]=blind.attest(plan,s,s["children"]["reviewer"],args.native_log,"draft",item["sha256"])
        s["draft"]=event["draft"]=dict(item,content=doc)
        s["execution_files"].append(item)
    elif action=="replace-reviewer":
        replace_reviewer(plan,s,inherited,rc3,args.reason,event)
    elif action=="child":
        register_child(plan,s,args,root,event,inherited,rc3,blind_mode)
    elif action in ("stop","fail","blocked"):
        s["phase"] = {"stop":"STOPPED","fail":"FAIL","blocked":"BLOCKED"}[action]
    elif action == "pause":
        require(phase != "PAUSED", "already paused")
        s["resume"], s["phase"] = phase, "PAUSED"
    elif action == "resume" and not args.reason:
        require(phase == "PAUSED", "not paused")
        recheck(s)
        s["phase"] = s.pop("resume")
    elif action in ("retry", "resume"):
        repair(plan,s,args,event,root,inherited,guarded,blind_mode)
    elif action=="finish":
        require_finish(plan,s)
        if plan.get("protocol")=="2.4":
            check_roles(plan,s,inherited)
        s["phase"]="PASS"
    else:
        advance(plan,s,args,event,root,guarded,blind_mode,inherited)
    if s["phase"] in CLOSED and action!="stop":
        seal_report(plan,s,args.report,routed,guarded,rc3,blind_mode,inherited)
    event["after"] = s["phase"]
    s["history"].append(event)
    save(record, sealed(s))
    if guarded and ("previous_worker" in event or event.get("new_round")):
        print("DISPATCH",s["selected"],s["ticket"])
    if action=="replace-reviewer":
        print("REVIEW",s["review_ticket"])
    print(s["phase"], proof.get(action, {}).get("sha256", ""))
    if s["phase"] in CLOSED and ctx and action!="stop" and (ctx.get("enable_learning",True) or ctx.get("cost_display")!="off"):
        try:
            from coach import closing_report
            closing_report(root,plan,s,s["phase"],args.report)
        except Exception as error:
            print("LEARNING BLOCKED: "+str(error)+"; use sync with original report",file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        sys.exit("BLOCKED: " + str(error))

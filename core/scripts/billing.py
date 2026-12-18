"""Mission receipts. Never infer a subscription debit from token usage."""
from decimal import Decimal, ROUND_HALF_UP
import json
import hashlib
from pathlib import Path
import re

# Retain legacy public imports.
from identity import MODELS, model_id, codex_identity, claude_child, transcript_identity, verify_usage


def money(x):
    if isinstance(x, bool) or not isinstance(x, (str, float, int, Decimal)):
        raise ValueError('invalid USD amount')
    try:
        amount = Decimal(str(x))
    except ArithmeticError as exc:
        raise ValueError('invalid USD amount') from exc
    if not amount.is_finite() or amount < 0 or amount > 1000000:
        raise ValueError('invalid USD amount')
    return amount


def usd(x):
    if 0 < x < Decimal('0.01'):
        return '<US$0.01'
    return 'US$' + str(x.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def token_rows(event):
    # Provider counters differ. Normalise once to exclusive text-token buckets.
    typ=event.get('type')
    payload=event.get('payload') or {}
    if typ=='result' and event.get('modelUsage'):
        items=[]
        for model,u in event['modelUsage'].items():
            items.append(dict(model=model,prompt=u.get('inputTokens'),completion=u.get('outputTokens'),
                input_cache_read=u.get('cacheReadInputTokens'),input_cache_write=u.get('cacheCreationInputTokens'),
                aggregate=True))
        return items
    if typ=='event_msg' and payload.get('type')=='token_count':
        stats=(payload.get('info') or {}).get('total_token_usage')
        if not stats:
            return None
        raw,cached=stats.get('input_tokens'),stats.get('cached_input_tokens')
        if type(raw)!=int or type(cached)!=int:
            return []
        output=stats.get('output_tokens')
        reasoning=stats.get('reasoning_output_tokens',0)
        if type(output)!=int or type(reasoning)!=int or not 0<=reasoning<=output:
            return []
        if stats.get('total_tokens',raw+output)!=raw+output:
            return []
        return [dict(prompt=raw-cached,completion=output, input_cache_read=cached,
                     input_cache_write=0,aggregate=True)]
    if event.get('usageMetadata') and event.get('model'):
        stats=event['usageMetadata']
        if stats.get('toolUsePromptTokenCount'):
            return []
        raw,cached=stats.get('promptTokenCount'),stats.get('cachedContentTokenCount',0)
        if type(raw)!=int or type(cached)!=int:
            return []
        return [dict(model=event['model'],prompt=raw-cached,completion=stats.get('candidatesTokenCount'),
                     internal_reasoning=stats.get('thoughtsTokenCount',0),input_cache_read=cached,
                     input_cache_write=0)]
    return None


def native(path):
    """Read one host trace. Discard messages, tool parameters and all private context."""
    models, total, session = set(), None, None
    tokens=[]
    responses={}
    incomplete=False
    with Path(path).open(encoding='utf-8-sig') as f:
        for line in f:
            if not line.strip():
                continue
            event = json.loads(line, parse_float=Decimal)
            counts=token_rows(event)
            if counts is not None:
                if event.get('usageMetadata') and event.get('model'):
                    key=event.get('responseId',event.get('step_index'))
                    from prices import quantity
                    expected=event['usageMetadata'].get('totalTokenCount')
                    key=hashlib.sha256(str(key).encode()).hexdigest() if key is not None else None
                    n=quantity(counts[0]) if counts else None
                    if n is None or (expected is not None and n!=expected):
                        incomplete=True
                        responses.pop(key,None)
                    elif key is None:
                        tokens.extend(counts)
                    elif key not in responses or n>=quantity(responses[key]):
                        responses[key]=counts[0]
                    models.add(model_id(event['model']))
                else:
                    tokens=counts
            payload = event.get("payload") or {}
            typ = event.get("type")
            if typ == "turn_context" and payload.get("model"):
                models.add(model_id(payload["model"]))
            if typ == "assistant" and isinstance(event.get("message"),dict):
                m = event["message"].get("model")
                if m and m != "<synthetic>":
                    models.add(model_id(m))
            if "step_index" in event and event.get("model"):
                models.add(model_id(event["model"]))
            sid = (payload.get("id") if typ=="session_meta" else None) or event.get("sessionId") or event.get('session_id') or event.get('conversation_id') or event.get('thread_id')
            if sid:
                if session and session != sid:
                    raise ValueError('split multi-session logs first')
                session = sid
            if event.get('event') == 'init' and event['init'].get('model'):
                models.add(model_id(event['init']['model']))
            if event.get('type') == 'result':
                models.update(model_id(m) for m in event.get('modelUsage', {}))
                if event.get('total_cost_usd') is not None:
                    if total is not None and (not sid or money(event["total_cost_usd"]) < money(total)):
                        raise ValueError("unbound or decreasing cumulative cost")
                    total = str(money(event['total_cost_usd']))
    if not session:
        session = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    other=len(tokens)
    tokens.extend(responses.values())
    for item in tokens:
        if 'model' not in item:
            item['model']=next(iter(models)) if len(models)==1 else 'unknown'
    return dict(id=session, source_id=session, tokens=tokens,
                response_keys=list(responses) if not other else [],tokens_incomplete=incomplete,
                models=sorted(models) or ['unknown'],
                kind='reported' if total is not None else 'unknown', usd=total)


def reconcile(paths):
    """Only explicit, task-specific sources. Resumed session totals are cumulative."""
    latest = {}
    for path in paths:
        row = native(path)
        sid = row["source_id"]
        prior = latest.get(sid)
        if prior:
            from prices import quantity
            def size(entry):
                return sum(quantity(t) or 0 for t in entry.get('tokens',[]))
            row['tokens_incomplete']=row['tokens_incomplete'] or prior['tokens_incomplete']
            if prior['response_keys'] and row['response_keys']:
                entries=dict(zip(prior['response_keys'],prior['tokens']))
                for k,item in zip(row['response_keys'],row['tokens']):
                    if k not in entries or quantity(item)>=quantity(entries[k]):
                        entries[k]=item
                row.update(response_keys=list(entries),tokens=list(entries.values()))
            elif size(prior)>size(row):
                row.update(tokens=prior['tokens'],response_keys=prior['response_keys'])
            row["models"] = sorted(set(row["models"]+prior["models"]))
            if prior["usd"] is not None and (row["usd"] is None or money(prior["usd"])>money(row["usd"])):
                row.update(usd=prior["usd"],kind=prior["kind"])
        latest[sid] = row
    return receipt(dict(usage=list(latest.values()),complete=False))


def receipt(data,table=None,*,mode="detailed"):
    """One scope per distinct bill. included_in denotes an already consolidated worker."""
    rows, models = {}, set()
    sources = {}
    for row in data.get('usage', []):
        key = row['id']
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',key):
            raise ValueError('invalid charge reference')
        if key in rows and rows[key] != row:
            raise ValueError('conflicting duplicate receipt')
        source = row.get('source_id',key)
        if not isinstance(source,str) or not source.strip():
            raise ValueError('invalid source')
        if source in sources and sources[source]!=key:
            raise ValueError('duplicate billing source')
        sources[source]=key
        rows[key] = row
        if not isinstance(row['models'],list) or not row['models']:
            raise ValueError('missing models')
        models.update(model_id(m) for m in row['models'])
    complete = data.get('complete') is True and bool(rows) and 'parent' in rows
    amounts, kinds = [], set()
    for key,row in rows.items():
        if 'included_in' in row:
            parent = row['included_in']
            if key=='parent' or parent not in rows or 'included_in' in rows[parent]:
                raise ValueError('invalid consolidated bill')
            continue
        kind = row.get('kind','unknown')
        if kind not in ('reported','billed','estimated','unknown'):
            raise ValueError('invalid cost kind')
        if kind == 'unknown' or row.get('usd') is None:
            complete = False
            continue
        kinds.add(kind)
        amounts.append(money(row['usd']))
    total = sum(amounts, Decimal(0))
    qualifier = '估算' if 'estimated' in kinds else ('平台報告' if 'reported' in kinds else '實扣')
    names = '、'.join(sorted(models)).replace('unknown','未提供') or '未提供'
    label = usd(total)+'（'+qualifier+'）' if amounts else ''
    cost = label if complete else ('未知（已知部分 '+usd(total)+'，'+qualifier+'）' if amounts else '未提供（USD）')
    bill=dict(models=sorted(models), usd=str(total) if complete else None,
                known_usd=str(total) if amounts else None, kind=qualifier if amounts else 'unknown',
                summary='模型 '+names+' ｜ 總成本 '+cost)


    if mode in ('off','on-demand'):
        bill['openrouter']={'usd':None}
        if mode=='on-demand':
            from prices import quantity
            deferred={}
            for key,row in rows.items():
                item={k:row[k] for k in ('models','included_in') if k in row}
                tokens=row.get('tokens',[])
                if isinstance(tokens,list) and all(quantity(t) is not None and re.fullmatch(MODELS,t['model']) for t in tokens):
                    item['tokens']=tokens
                if row.get('tokens_incomplete'):
                    item['tokens_incomplete']=True
                deferred[key]=item
            bill['deferred']=dict(rows=deferred,complete=data.get('complete') is True and 'parent' in rows)
        return bill
    import prices
    estimate=prices.estimate(rows,data.get('complete') is True and 'parent' in rows,
                             prices.load() if table is None else table)
    bill['openrouter']=estimate
    bill['platform_summary']=bill['summary']
    if estimate['lines']:
        tokens=estimate['tokens']
        amount=estimate['usd']
        sub=estimate['known_usd']
        value=usd(Decimal(amount)) if amount is not None else (
            '未知（已知部分 '+usd(Decimal(sub))+'）' if sub is not None else '未知')
        size=f'{tokens:,}' if tokens is not None else '≥'+str(estimate['known_tokens'])
        bill['summary']=f'模型 {names} ｜ {size} Tokens ｜ {value}（OpenRouter 估算）'
    if estimate['notice']:
        bill['summary']+=' ｜ '+estimate['notice']
    return bill


if __name__ == '__main__':
    import sys
    if sys.argv[1]=='reconcile':
        print(json.dumps(reconcile(sys.argv[2:]),ensure_ascii=False))
    elif sys.argv[1]=='trace':
        print(json.dumps(native(sys.argv[2])))
    else:
        print(receipt(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')))['summary'])

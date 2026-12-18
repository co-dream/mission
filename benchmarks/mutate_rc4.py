from mutate_rc3 import run

FAULTS=[
    ('identity',"text.strip()==proof if '/' in proof","proof in text if '/' in proof",'marker_00'),
    ('execution',"role in ('draft','reviewer')","role=='draft'",'recovery_05'),
    ('execution',"doc['round']==state['retries']+1","True",'recovery_03'),
    ('execution',"need(parent==state.setdefault(key,parent)","need(True or parent==state.setdefault(key,parent)",'recovery_02'),
    ('mission','if s["phase"] in CLOSED:', 'if False:', 'terminal_09'),
    ('coach',"if data.get('cause','unknown') not in CAUSE:","if False:",'report_00'),
    ('ranking','if len(eligible)>1:',"if len(eligible)>1 and ctx.get('cost_display')!='off':",'routing_00'),
    ('mission','missing=known-{','missing=set()-{','coverage_00'),
    ('mission','*roles(s).values(),*(inherited or {}).values()','*roles(s).values()','coverage_06'),
    ('mission','current.get("status")=="failed"','True','replace_02'),
    ('mission','<plan["limits"]["reviewers"]','<=plan["limits"]["reviewers"]','replace_06'),
    ('mission','not s.get("draft",{}).get("content",{}).get("issues")','True','replace_07'),
    ('mission','if s["attempt"]["status"] in ("INTERRUPTED","RUNNING"):','if False:','interrupted_02'),
    ('compat',"required or mode=='strict'","required",'fallback_02')
]

if __name__=='__main__':
    run([(m,a,b,'test_rc4_matrix.Matrix.test_'+case) for m,a,b,case in FAULTS])

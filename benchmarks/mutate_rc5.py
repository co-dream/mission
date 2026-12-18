from mutate_rc3 import run

# Change one guard at a time in a disposable copy. A crash never counts.
FAULTS=[
 ('native_events','ends==[True]','True','cc_wait'),
 ('native_events','starts==[link]','True','cc_mismatch'),
 ('native_events',"r.get('summary')==ticket",'True','cc_stale'),
 ('native_events',"outcome.get('message')==ticket",'True','codex_stale'),
 ('native_events',"result.get('response')==ticket",'True','gemini_stale'),
 ('native_events',"r.get('status')=='failed'","True",'cc_success'),
 ('native_events',"outcome.get('status')=='failed'","True",'codex_success'),
 ('native_events',"result.get('status') in ('ERROR','FAILED') and result.get('response')","result.get('response')",'gemini_success'),
 ('native_events','origin in prompt','True','continue_2'),
 ('native_events','or continuing','or False','continue_0'),
 ('native_events',"matches(result.get('response'),proof)","True",'continue_4'),
 ('mission','not active["parents"] & active["reviewers"]','True','test_blind.Blind.test_roles'),
 ('mission','pending["id"]==attempt["id"]','True','test_rc5_flow.Flow.test_recovery_4'),
 ('mission','event["round"]==s["retries"]+1','s["retries"]+1','test_rc5_flow.Flow.test_recovery_5'),
 ('mission','if missing or not complete:','if missing:','test_rc5_flow.Flow.test_coverage_6'),
 ('mission','if missing:','if False:','test_rc5_flow.Flow.test_coverage_4'),
 ('mission','integrity="changed"','integrity="ok"','test_rc5_flow.Flow.test_drift_0'),
 ('execution',"'utf8','-I','-B',entry","'utf8=0','-I','-B',entry",'test_rc5_flow.Flow.test_runner_0'),
 ('execution',"state.setdefault('cleanup_warnings',[]).append","[].append",'test_rc5_flow.Flow.test_runner_1'),
 ('mission','if dispatch:\n        close_dispatch','if dispatch or True:\n        close_dispatch','test_blind.Blind.test_fail_cost')
]

if __name__=='__main__':
    run([(m,a,b,c if '.' in c else 'test_rc5.Trust.test_'+c) for m,a,b,c in FAULTS])

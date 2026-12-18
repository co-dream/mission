"""Single isolated regressions in seat limits, exits and interrupted assessments."""
from mutate_rc3 import run

T='test_rc7_trust.Trust.test_'
R='test_rc7_retry.Retry.test_'
FAULTS=[
 ('mission','active["reviewers"].update(direct(state))','pass',T+'seats_0'),
 ('mission','active["reviewers"].update(inherited.get("direct",()))','pass',T+'seats_6'),
 ('mission','label=doc["reviewer"] if doc["independent"] else None','label=None',T+'seats_12'),
 ('mission','digest(raw)==item["sha256"]','True',T+'old_missing'),
 ('mission','k not in ("owners","direct")','k!="owners"',T+'cost'),
 ('mission','{role_key(v) for v in ids}','{v for v in ids}',T+'identity_0'),
 ('storage','return str(UUID(value))','return value',T+'identity_1'),
 ('execution',"role_key(agent) not in map(role_key,state['reviewers'])","agent not in state['reviewers']",T+'native'),
 ('native_events','[sender,*states,*item.get','[*states,*item.get',T+'timeline_0'),
 ('native_events','[sender,*states,*item.get','[sender,*item.get',T+'timeline_6'),
 ('native_events','role_key(v)==role_key(agent)','v==agent',T+'timeline_12'),
 ('mission','attempt.update(status="INTERRUPTED",discarded=pending,drift=drift)','attempt.update(status="PASSED",discarded=pending,drift=drift)',R+'recovery_1'),
 ('execution','result==dict(receipt,receipt=files[-1])','True',R+'recovery_11'),
 ('execution','result==dict(ok=full','True or result==dict(ok=full',R+'recovery_19'),
 ('challenge',"spec['sha256'] not in inputs.values()","True",R+'public_driver'),
]

if __name__=='__main__':
    run(FAULTS)

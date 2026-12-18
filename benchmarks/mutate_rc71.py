"""One fault per migration or ticket boundary. No providers."""
from mutate_rc3 import run

F='test_rc71.Finish.test_legacy_'
R='test_rc71.Dispatch.test_'
CHECK='            check_roles(plan,s,inherited)\n        s["phase"]="PASS"'
FAULTS=[
    ('mission',CHECK,CHECK.replace('check_roles(plan,s,inherited)','pass'),F+'0'),
    ('mission',CHECK,CHECK.replace('inherited','{}'),F+'3'),
    ('mission','builder_hosts(plan,*(c["host"] for c in ctx.get("candidates",[])))','pass',R+'other'),
    ('mission','builder_hosts(plan,selected.split("/")[0])','pass',R+'legacy_lock'),
    ('mission','builder_hosts(plan,higher[0].split("/")[0])','pass',R+'tier'),
    ('mission','builder_hosts(plan,s["selected"].split("/")[0])','pass',R+'retry'),
]

if __name__=='__main__':
    run(FAULTS)

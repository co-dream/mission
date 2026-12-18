"""Remove one part of the historical error barrier per isolated run."""
from mutate_rc3 import run

B='test_rc73.Binding.test_'
C='test_rc73.HistoryCLI.test_'
FAULTS=[
    ('execution',"get('state')!='errored'","get('state')=='errored'",B+'neutral_reported'),
    ('execution',"role_host(plan,role)=='codex'","True",B+'host_codex_cc'),
    ('execution',"for entry in state.get('history',()):","for entry in state.get('history',())[-1:]:",B+'history_not_last'),
    ('mission','if error:=execution.codex_error(plan,s):','if action!="child" and (error:=execution.codex_error(plan,s)):',C+'delivery'),
    ('mission','if error:=execution.codex_error(plan,s):','if action!="child" and (error:=execution.codex_error(plan,s)):',C+'resume'),
    ('mission','if error:=execution.codex_error(plan,s):','if action!="finish" and (error:=execution.codex_error(plan,s)):',C+'old_pending'),
]
fields=('pin','round','ticket','parent','agent','role')
for key in fields:
    before=','.join(map(repr,fields))
    after=','.join(repr(k) for k in fields if k!=key)
    FAULTS.append(('execution','for k in ('+before,'for k in ('+after,B+'mismatch_'+key))

if __name__=='__main__':
    run(FAULTS)

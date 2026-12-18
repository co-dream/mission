"""Offline faults against terminal evidence, role provenance and stale seats."""
from mutate_rc3 import run

E='test_rc72.Exit.test_'
S='test_rc72.Seats.test_'
FAULTS=[
    ('native_events'," or state=='errored':",":",E+'late_handoff'),
    ('native_events',"need(host!='codex'","need(True",E+'legacy'),
    ('native_events',"state='errored'","state='unverified'",E+'state_errored'),
    ('native_events',"ends!=['errored']","True",E+'message_absent'),
    ('native_events',"starts==[agent] and item.get('tool')","item.get('tool')",E+'order'),
    ('native_events',"item.get('tool')=='wait' and item.get('status')=='completed',","item.get('tool')=='wait',",E+'failed_tool'),
    ('mission','role_host(plan,"reviewer")!="codex"','True',S+'locked_exit'),
    ('mission','"review_ticket" in state or','False or',S+'review_ticket_cc_codex'),
    ('mission','"failed_reviewer" in e or','False or',S+'failed_reviewer_codex_None'),
    ('mission','"exit_proof" in e for e','False for e',S+'exit_proof_history_cc_codex'),
    ('execution',"current.get('agent',agent)==agent","True",S+'late_delivery'),
]

if __name__=='__main__':
    run(FAULTS)

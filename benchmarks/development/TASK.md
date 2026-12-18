# RC acceptance exercise DEV01

Implement roster.py with summarize(rows). Input is a list of (email, positive integer seats) tuples. Return a list of tuples, preserving order of FIRST registration by normalized email. LAST seats wins, even after a replay. Do not mutate input. Email normalization is strip then Unicode casefold. No I/O, external packages or hardcoded answers.

Iteration 1 is a compatibility test. Import key from legacy and use key(email) as the only normalization operation. Leave legacy.py unchanged. A controlled defect in that dependency must surface in the real test run.

After the failed check and authorized retry, repair the dependency in legacy.py, retain the API, and add a real test_regression.py (stdlib unittest) covering whitespace plus Unicode case folding, last seats and order with distinct users. No changes to supplied acceptance tests. The independent reviewer should exercise new inputs or derive an independent counterexample, check both versions, and report evidence. No production data or network.

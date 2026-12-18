# Evaluating routing

Start with the [offline example](../examples/README.md). It checks selection logic only.

For an accuracy study, freeze a held-out set, acceptance tests, eligible workers, model versions, tools, budgets and dated prices. Save the router prediction before running every eligible worker on the same inputs in isolation. Obtain permission for costs first. Blind graders to identity. Score task success first, then compare latency and measured cost among passing workers. Report ties, failures, missing billing and sample size separately. Keep raw data outside Git.

An exploratory 2.1 run found 45/45 selected answers correct, with 18/45 first choices matching the mixed criterion and 30/45 when cost was excluded. These historical observations lack a redistributable dataset. They do not measure this beta or guarantee optimal selection.

## 2.3 offline checks

Run from the repository with Python 3.10+ and Git history including 620c1ed. Commands use temporary directories.

    python -B -m unittest discover -s tests
    python -B benchmarks/mutate.py
    python -B benchmarks/upgrade.py
    python -B benchmarks/compare.py dev
    python -B benchmarks/compare.py hold

The optional Windows discovery probe sends initialization and metadata requests only. It checks both descriptions for fresh random markers to exclude a same-name global skill. Codex and Claude run in disposable profiles. For Antigravity 1.5.31 use --gemini-profile to start the authenticated ACP host in a temporary workspace with .agents/skills copies. This can use the existing login and host services. No prompt is sent. No installation to the active profile is performed. A nonzero exit indicates unresolved discovery.

    python -B benchmarks/discovery.py codex cc
    python -B benchmarks/discovery.py gemini --gemini-profile

The 60 rows exercise B acceptance only. The reserved partition is visible to maintainers, so it is not a blinded worker study. Use new private tasks before any paid evaluation. The mutation script tests copies of Mission itself. Applications supply their own test adapter.

## Windows Codex read-only preflight

Run `python -B benchmarks/codex_readonly.py` in this repository on a Windows host with the existing elevated Windows sandbox backend configured. This command does not invoke a model. It checks six disposable inputs with Get-Content and SHA256, then requires an UnauthorizedAccessException for a unique new file. A different error, missing hash or successful write fails the check.

For an independently approved live review, install into an isolated profile outside the repository, copy the two resulting entries to a fresh Git project's .agents/skills, add the proof code and review text, then call check(work) before using the module's EXEC_ARGS. Use the authenticated ChatGPT CLI from work, give the alias and relative paths, allow only read-only review and preserve the before/after hashes. The process-local Windows sandbox backend is elevated, the model's sandbox remains read-only. Approval policy never means denied actions fail without a prompt. Do not persist trust, grant extra permissions, or retry a live call without budget. Validate tool outputs, answer and proof separately from the CLI exit status.

## DEV01

For RC2 run the following only with the private, previously reviewed DEV01 captures. It executes saved Python locally in temporary folders with no provider calls. These folders do not sandbox untrusted code.

    python -X utf8 -B benchmarks/development/replay.py local/dev01-20261215

See [RC2 scope](../docs/rc2.md) and [historical RC1 results](../docs/dev01.md). checkpoint.py and coordinator.py describe the older RC1 procedure. For new trials use the [execution protocol](../core/references/execution.md). stage.py assumes eligibility and budget have been checked and requires explicit authorization for a host runner. It cannot start inference.

## RC3 offline acceptance

Run the checks above plus the following from the repository root, only with the original inspected DEV02 captures and matching local provider transcripts. This executes trusted Python files in temporary directories. It never launches a provider. Keep private captures out of Git.

    python -X utf8 -B benchmarks/development/replay_dev02.py local/dev02

The replay independently checks historical models, evaluates Claude context pressure and exercises a disposable failed-handoff fixture. See [results and limits](../docs/rc3.md).

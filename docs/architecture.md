# Mission 2.4.0 Architecture & Workflow

![Mission v2.4.0 Architecture and Staged Workflow](https://github.com/co-dream/mission/releases/download/v2.4.0/mission-architecture-x.png)

> Editable diagram source: [mission-architecture-poster.html](assets/mission-architecture-poster.html) · Traditional Chinese pstack deep dive: [pstack-workflows.md](pstack-workflows.md)

## End-to-End Task Flow

```mermaid
flowchart TD
  Start["Describe task in Codex / Claude Code / Antigravity"] --> Q{"Deliverable needed?"}
  Q -->|"Question only"| Direct["Direct answer"]
  Q -->|"Actionable task"| Plan["Stage 01: Plan & Lock\nSelect workflow, risk level, scope, checks & stop conditions"]
  Plan --> Gate{"Human Approval Gate\nPlan confirmed?"}
  Gate -->|"No / changes needed"| Decision["NEEDS DECISION"]
  Gate -->|"Approved"| Preflight["Check host tools, permissions, quota & pstack compatibility"]
  Preflight -->|"Missing prerequisite"| Blocked["BLOCKED"]
  Preflight -->|"Ready"| Exec["Stage 02: Execute\nIsolated worker in single / smart / manual / hybrid mode"]
  Exec --> Verify["Stage 03: Verify\nKeep every version; record passed / skipped / failed separately"]
  Verify --> Review["Stage 04: Independent / Blind Review\nOptional cross-family anonymized packet + draft lock + counterexample"]
  Review --> PassCheck{"Meets all locked checks?"}
  PassCheck -->|"Yes"| Deliver["Stage 05: Deliver & Audit\nPASS + evidence & audit trail"]
  PassCheck -->|"Defect & repairs left\n(default 0, max 5)"| Exec
  PassCheck -->|"Repairs exhausted"| Fail["FAIL"]
```

## Five Task Workflows

Mission chooses the workflow from the deliverable rather than forcing one generic prompt for every task.

| Workflow | Best for | Build / Analysis | Verification | Review & Closure |
|---|---|---|---|---|
| [lite](../core/references/modes/lite.md) | Small, reversible edits | Trace entry points (`how`, `blast-radius`) and use `tdd` when practical. | Test normal, error, reset, and existing behaviour. | Low-risk self-check with a fresh counterexample (disclosed), or independent review when required. |
| [full](../core/references/modes/full.md) | Cross-module changes, persistent data, permissions | Compare designs (`architect`), check dependencies (`blast-radius`), implement in steps. | Build, integration, regression, retry, concurrency, and recovery checks. | Independent reviewer probes for reproducible counterexamples (`interrogate`); deliver versions, evidence, and rollback steps. |
| [research](../core/references/modes/research.md) | Verifying claims or figures | State falsifiable hypotheses and gather primary sources with dates and limits. | Reopen sources, verify denominators/timeframes/definitions, and recalculate. | Independent recalculation and strongest counter-evidence; separate facts, inferences, and unknowns. |
| [strategy](../core/references/modes/strategy.md) | Comparing decisions | List viable options including status quo and deferral. | Apply uniform criteria and stress-test sensitive assumptions for ranking reversals. | Independent reviewer defends a rejected option; deliver recommendation, smallest test, and stop conditions. |
| [investigate](../core/references/modes/investigation.md) | Diagnosing a fault | Confirm symptoms (`how`, `why`) and list competing hypotheses. | Isolate variables to find first divergence; separate correlation from causation. | Challenge findings with an alternative explanation. Diagnosis alone does not authorize edits. |

## Routing Modes & Host Independence

Each supported host (**Codex**, **Claude Code**, **Antigravity**) installs independently. Installing on **any single platform** is enough to run all five workflows.

| Mode | Scope | Behaviour |
|---|---|---|
| `single` | Current model only | No delegation. Tasks that require an independent reviewer stop (`BLOCKED`) if none is available. |
| `smart` | Single host, multiple models (default) | Selects eligible local workers by tools, permissions, quota, and preferences. |
| `manual` | Single host, pinned worker | Pins one worker and effort level on the current platform; stops if unavailable. |
| `hybrid` | Cross-platform (2+ hosts) | Opt-in cross-host delegation and strict cross-family blind review (e.g., Codex builds, Claude reviews blindly) via an approved bridge. |

## Core Module Map (24 Python Modules)

Mission runs on pure Python 3.10+ standard library with zero third-party `pip` dependencies.

| Modules | Responsibility |
|---|---|
| [hosts.py](../core/scripts/hosts.py), [compat.py](../core/scripts/compat.py), [preferences.py](../core/scripts/preferences.py), [ranking.py](../core/scripts/ranking.py), [release.py](../core/scripts/release.py), [help.py](../core/scripts/help.py) | Host discovery, `pstack` compatibility checks (17 mapped skills + built-in fallback), platform preferences, candidate ranking, managed updates/restore, and local help. |
| [mission.py](../core/scripts/mission.py), [storage.py](../core/scripts/storage.py) | Staged task state machine, plan locking, receipts, and atomic persistence. |
| [features.py](../core/scripts/features.py), [regression.py](../core/scripts/regression.py), [explore.py](../core/scripts/explore.py) | Local feature impact graph, statechart references, regression tracking, and isolated test exploration. |
| [execution.py](../core/scripts/execution.py), [handback.py](../core/scripts/handback.py), [identity.py](../core/scripts/identity.py), [native_events.py](../core/scripts/native_events.py), [context_guard.py](../core/scripts/context_guard.py) | Worker dispatch verification, native handback parsing, model/seat identity checks, error/exit streams, and context guards. |
| [evidence.py](../core/scripts/evidence.py), [blind.py](../core/scripts/blind.py), [challenge.py](../core/scripts/challenge.py) | Typed acceptance contracts, anonymized blind-review packets, draft locks, and independent counterexample challenges. |
| [coach.py](../core/scripts/coach.py), [quality.py](../core/scripts/quality.py), [evolve.py](../core/scripts/evolve.py) | Local opt-in learning, quality fixtures, and read-only repository inventory/simplification audits. |
| [prices.py](../core/scripts/prices.py), [billing.py](../core/scripts/billing.py) | Offline price snapshots, optional manual price refresh, and usage receipt verification. |

## Bounded Repairs & Explicit Verdicts

- **Default repair allowance**: `0` (up to `5` pre-approved across stages).
- **Repeated failure rule**: if the same approach fails twice, stop repeating it, re-examine shared assumptions, and redesign the check.
- **Explicit closure statuses**: `PASS` (checked scope passed), `FAIL` (missed requirement), `BLOCKED` (missing prerequisite or tool/bridge), `NEEDS DECISION` (awaiting user confirmation).

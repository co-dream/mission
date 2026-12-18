# Mission 2.4.0

[繁體中文](README.zh-HK.md) · [简体中文](README.zh-CN.md) · [English](README.md)

Mission is a skill for Codex, Claude Code and Antigravity. Describe the task in chat. Mission proposes what to change, how to check it and when to stop. Once you confirm the plan, it carries out the work and reports the results, evidence and remaining gaps.

> **Author’s note:** Mission was built in tribute to [Lauren Tan (`@poteto`)](https://github.com/poteto) and her work on [pstack](https://github.com/cursor/plugins/tree/main/pstack), which inspired how I think about structured AI workflows. I am not a professional software engineer — this skill grew out of everyday hands-on trial and error. There will certainly be rough edges and unpolished design choices; thank you for your patience, and issues, critiques, or PRs are always welcome.

[Get started](#start) · [Choose models](#models) · [Commands](#commands) · [Workflow](#workflow) · [Settings and recovery](#settings) · [MIT](LICENSE)

![Mission v2.4.0 Architecture and Staged Workflow](https://github.com/co-dream/mission/releases/download/v2.4.0/mission-architecture-x.png)

<a id="start"></a>
## Get started

If Mission is installed, start a fresh chat and enter the help command for your platform. Install only on the platforms you use.

| Platform | Settings ID | Help in chat | Long name |
|---|---|---|---|
| Codex | `codex` | `$mission help` | `$codex-mission` |
| Claude Code | `cc` | `/mission help` | `/cc-mission` |
| Antigravity (Gemini) | `gemini` | `/mission help` | `/gemini-mission` |

**First installation.** Sign in to your platform and use Python 3.10 or later. If you already have the source, run just the last two lines from the folder containing `VERSION`.

```sh
git clone https://github.com/co-dream/mission.git
cd mission
python -B installer/install.py doctor
python -B installer/install.py setup
```

`doctor` checks install locations and managed files. `setup` configures one platform at a time. Select the platform and mode, then check the destination before confirming. If you find a linked or locally modified installation, stop and preserve it. See [installation](INSTALL.md).

**First task.** The chat examples use Codex. Replace `$mission` with `/mission` in Claude Code or Antigravity. Run Python commands in a terminal without a chat prefix.

> $mission plan Check the booking calendar. Merge adjacent bookings and preserve a one-minute gap. List the tests first. Do not edit files yet.

`plan` produces a proposal only. To proceed, request execution, check the latest scope, data access and budget, then confirm in a separate turn.

<a id="models"></a>
## How do I set up one or more models?

Use `$mission config` to inspect settings and `$mission models` to list eligible workers. A **platform** hosts the chat. A **model** processes a request. An **agent** is a worker or reviewer. Several agents can use the same model.

| Your setup | Mode | What it controls |
|---|---|---|
| Only the current model | `single` | No delegation. Work that requires an independent reviewer stops if none is available. |
| Several models on one platform | `smart` | The default. Selects eligible local workers as needed. A task can use just one model. |
| Choose a particular worker | `manual` | Pins a worker and effort level on this platform. Stops if the worker is unavailable. |
| Codex implements and Claude reviews | `hybrid` | Allows a cross-platform proposal. Each job needs a working bridge and your approval. |

**Set up in chat.** For one model, ask “$mission config — set this platform to Single. Show the change before saving.” For multiple models on the same platform, ask for Smart. After approval, run `$mission config` again and check `mode`. Open a new chat after installation.

### Set the mode in a terminal

Choose the case that applies and run it from the repository root. Replace `codex` with `cc` for Claude Code or `gemini` for Antigravity. Each platform stores its own preferences.

**One model.** Use the current model for a task such as checking a single function.

```sh
python -B core/scripts/preferences.py codex --mode single
```

**Several models on one platform.** Let Mission select an eligible worker based on tools, permissions, quota and preferences. This also turns off cross-platform routing.

```sh
python -B core/scripts/preferences.py codex --mode smart --preference balanced
```

**A specific worker.** Replace `gpt-example` and `low` with available values from `models`. Use the same platform ID in both places. This leaves the model hosting the conversation unchanged.

```sh
python -B core/scripts/preferences.py codex --mode manual --manual codex/gpt-example/low
```

**Cross-platform review.** Install Mission and sign in on both platforms. This example enables Hybrid on both. Alternatively, use `hybrid on` in each chat.

```sh
python -B core/scripts/preferences.py codex --mode hybrid
python -B core/scripts/preferences.py cc --mode hybrid
```

> $mission Have Codex implement and Claude review independently. Share only the anonymized spec, code and test summary. Limit each platform to one coordinator and one child. Allow one repair by the original worker. Show the data transfer and budget for approval first.

A trusted bridge can be a coordinator who checks and relays the approved material. Mission does not sign in to other accounts or purchase credit. Strict blind review stops if the bridge, model identity evidence or permissions are missing. Use `hybrid off` to return to Smart. See [Hybrid](docs/hybrid.md) and [worker selection](docs/model-routing.md).

<a id="commands"></a>
## Chat commands

Append a command to your platform prefix, for example `$mission help models`. These are chat requests. Include the task directory or ID if more than one task could match.

| Command | Action and limits |
|---|---|
| `help` · `help topics` · `help commands` | Show the starter guide, topics or command list. Use `help recovery` for interrupted work. |
| `plan` | Propose the work and acceptance checks without starting. |
| `lite` · `full` · `research` · `strategy` · `investigate` or `investigation` | Choose a workflow below, or simply describe the goal. |
| `status` · `audit` | Check the last recorded progress, roles and agent IDs, or verify the task history and evidence. |
| `pause` · `resume` · `stop` | Save progress, continue after checks, or end the task. Stopping leaves existing changes in place. |
| `review` | Inspect the specified work and report findings. Repairs need separate approval. |
| `config` · `models` | Inspect platform settings and eligible workers. |
| `hybrid on` · `hybrid off` | Request Hybrid or switch back to Smart. |
| `learning` | Supply a task directory to inspect local lessons and suggestions. |
| `evolve` | Request an inventory, simplification proposals or a version comparison. Source files stay unchanged. |
| `benchmark` | Propose a task, scoring method, models and budget before a benchmark run. |
| `cost` · `cost-status` · `cost-update` | Read a receipt, inspect the local price table or fetch OpenRouter prices once. Only an explicit `cost-update` refreshes prices. |
| `doctor` · `setup` | Check installation or configure one platform. Verify account access and quota separately. |
| `update Mission` · `uninstall` | Update or remove a managed installation. Keep the backup ID for recovery. |

For a topic, use `$mission help models`. The following topics are available.

`start` · `modes` · `progress` · `models` · `review` · `evolve` · `cost` · `learning` · `recovery` · `privacy` · `settings` · `pstack` · `advanced` · `faq`

Use `$mission evolve audit` to inventory the checkout, `$mission evolve simplify` to find duplication and `$mission evolve compare` to compare versions. A new model does not trigger an automatic rewrite.

<a id="workflow"></a>
## How the five workflows check results

Model settings determine who can work. The workflow determines what to deliver, how to test it and who must review it.

| Mode | Use it for | Checks |
|---|---|---|
| `lite` | Small, reversible edits | Check normal, error and existing behaviour. Identify any low-risk self-check. |
| `full` | Integrations, persistent data or permissions | Test interactions, retries and recovery. Require independent review. |
| `research` | Verify claims or figures | Reopen sources, check dates and denominators, then independently recalculate. |
| `strategy` | Compare options | Apply consistent criteria, vary assumptions and ask an independent reviewer to defend an alternative. |
| `investigate` | Diagnose a fault | Reproduce the failure and test competing explanations. Diagnosis alone does not authorize a fix. |

**Example.** One booking ends at 09:30 and the next starts at 09:31. The test must show that the minute between them stays available. A program that merges them fails this check even if it exits successfully.

1. **Build.** Agree on scope, examples, counterexamples and stopping conditions. The default repair allowance is zero. You can approve up to five repairs across all stages.
2. **Verify.** Keep each version. Record passed, skipped and failed checks separately. Repeat verification and review after changes.
3. **Review.** Strict cross-model blind review requires different model families. The reviewer evaluates the anonymized work against the requirements and locks a first assessment before seeing test results. Blind reviews and high-risk R3 tasks also require an independent counterexample test.

`PASS` covers the checked scope. `FAIL` means a requirement was missed. `BLOCKED` indicates a missing prerequisite. `NEEDS DECISION` waits for your choice. See the [blind review procedure](core/references/review.md).

### How Mission uses pstack

[Lauren Tan’s pstack](https://github.com/cursor/plugins/tree/main/pstack) supplies engineering workflows. Mission can use `how` to trace behaviour, `blast-radius` to locate affected features and `tdd` to reproduce a bug with a test. Strategy can compare options directly.

With the tested pstack 0.15.51 installation, Mission mapped 17 of 60 standalone skills. The five workflows name nine directly. One supports repair and seven appear in compatibility and fallback mappings. Check the task record for actual use.

[Workflow map and 24 modules (English)](docs/architecture.md) · [Traditional Chinese](docs/pstack-workflows.md) · [Install pstack](INSTALL.md#pstack) · [Fallback](core/references/fallback.md)

<a id="settings"></a>
## Settings and recovery

From the repository root, run the first line to inspect settings and the second to list options. Preferences live in `~/.mission` or the folder specified by `MISSION_HOME`. Back them up before changes.

```sh
python -B core/scripts/preferences.py codex
python -B core/scripts/preferences.py --help
```

| Option | Values and effect |
|---|---|
| `--preference` | `balanced`, `economy`, `quality` or `custom`. For custom ranking, add `--weights 55 15 10 10 10` for ability, familiarity, stability, speed and economy. The sum must be 100. |
| `--pstack` | Set a path to a separate pstack checkout. See [installation](INSTALL.md#pstack). |
| `--pstack-mode` | `auto` allows fallback by default. `strict` blocks incompatible upstream workflows. `builtin` uses built-in steps. A task requiring pstack still needs a compatible installation. |
| `--cost-display` | New profiles default to `off`. Choose `on-demand` for estimates on request or `detailed` for a summary on completion. Legacy `always` is accepted. Estimates and actual charges are separate. Missing amounts remain unknown. |
| `--learning` · `--no-learning` | Enable or disable local learning. It starts enabled. Changing core rules needs separate approval. |
| `--share` · `--public-data` · `--updates` | Control cross-project sharing, public benchmark data and update checks. All default to off. Disable with `--no-share`, `--no-public-data` and `--no-updates`. |

**After an interruption**, check `status` and verify evidence with `audit`. A Codex `errored` event does not prove that the agent exited. That agent cannot deliver in the same round. Keep the evidence and pause or stop. Codex replacement is not automatic. Work may stop when the computer shuts down.

**After an update**, restore a managed installation with `python -B installer/install.py restore codex --backup BACKUP_ID`. Substitute the platform ID and saved backup ID. See [installation and maintenance](INSTALL.md#maintenance) for details. Uninstalling preserves preferences and learning data.

[Privacy and security](SECURITY.md) · [Costs](core/references/cost.md) · [Troubleshooting](docs/troubleshooting.md) · [Changes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

[First task](docs/getting-started.md) · [Local learning](docs/self-learning.md) · [Benchmark limits](benchmarks/README.md)

## License

Mission is available under the [MIT License](LICENSE). Copyright © 2026 co-dream. The separate pstack project has [its own license](https://github.com/cursor/plugins/blob/main/pstack/LICENSE).

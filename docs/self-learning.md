# Local learning

Settings live in ~/.mission/HOST.json and local learning in ~/.mission/learning. Use an absolute MISSION_HOME for an isolated profile. Task-local storage uses PROJECT/local/Mission/learning when learning.local=true. Keep these folders out of source control.

1. Record duration, retries, outcomes and cost coverage. Keep lessons short and scrubbed.
2. Use recent evidence on comparable tasks. A mixed run stays unassigned to a single model. Runtime and reported dollar medians require three comparable observations per candidate. Verified blind exams supply quality data. Never infer item prices from a shared batch. Stale lessons need revalidation.
3. Core rules and code require explicit approval. Lessons cannot grant new permissions.

```sh
python -B core/scripts/preferences.py cc --no-learning --no-share --no-public-data --no-updates
python -B core/scripts/preferences.py cc --learning
```

The first command disables learning, shared experience, external benchmark refreshes and automatic update checks. It does not erase evidence. Task records and cost receipts still exist. Sharing allows only built-in technical lessons across projects on this computer. The public feed is [MyPriors](https://mypriors.com/). Manual refresh contacts the feed. Update checks contact GitHub.

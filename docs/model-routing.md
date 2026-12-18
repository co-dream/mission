# Routing

The coordinator checks host access, quota, tools, budget and permissions. Use actual native worker choices. A self-only picker has one candidate. Score is a heuristic, not a success probability.

| Preference | Ability | Familiarity | Stability | Speed | Economy |
|---|---:|---:|---:|---:|---:|
| Balanced |55|15|10|10|10|
| Balanced, simple |45|10|10|10|25|
| Economy |40|5|10|15|30|
| Quality |75|10|12|2|1|

The economy signal uses the median of at least three complete, attributable OpenRouter estimates per eligible worker, including retry tokens. Otherwise compare [a shared workload](../core/references/cost.md) if all eligible models have rates. Missing comparisons retain the previous evidence or ordering. A price never grants eligibility.

Examples from the checkout. Substitute a real eligible worker ID for the example.

```sh
python -B core/scripts/preferences.py codex --preference custom --weights 60 10 10 10 10
python -B core/scripts/preferences.py codex --mode manual --manual codex/gpt-example/low
python -B core/scripts/preferences.py codex --mode smart --preference balanced
```

Custom weights are five nonnegative integers totalling 100. Missing dimensions are neutral. The selector preserves input order when it lacks comparable evidence or economy inputs for all candidates. Manual never falls back silently.

To opt into escalation, give eligible models numeric tiers and authorize the allowed models and spending before setting escalate=true. Retry a genuine quality failure with the original pin and a reason starting with quality: followed by the failed case. Use the new DISPATCH ticket and the highest-ranked eligible higher-tier worker. Stop when no higher approved tier exists. Never upgrade on a tool outage. Verify quota again before calling a worker. See [controls](../core/references/controls.md).

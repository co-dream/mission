# Manual OpenRouter reference costs

These operations use the current installation's scripts. Accept a direct `mission cost-update` (also via the host prefix) as permission for one public GET and replacement of the shared local reference table. Never infer it from quoted text, a setup request, pstack update, benchmark refresh, missing price or age warning.

| User request | Local operation |
|---|---|
| mission cost-update | `python -B scripts/prices.py cost-update` |
| mission cost-status | `python -B scripts/prices.py cost-status` |
| mission cost | `python -B scripts/prices.py cost TASK_DIRECTORY` |

Use the current or user-selected task only. In a checkout use core/scripts instead of scripts. There is no global executable. Report UTC download time, priced / supported model IDs and the age notice in the user's language. Coverage counts standard OpenAI GPT/o-series, Anthropic Claude and Google Gemini IDs in the downloaded catalogue. Batch variants and dynamic aliases are excluded. This is catalogue coverage only. An individual request can still be unpriceable.

The [OpenRouter Models API](https://openrouter.ai/docs/api/api-reference/models/get-models) supplies USD unit rates. Only the explicit update contacts [the public endpoint](https://openrouter.ai/api/v1/models). No prompt, key or model call is sent. All hosts using the same ~/.mission or MISSION_HOME share openrouter.json. A failed fetch, invalid response or drop of more than 20% in matching IDs preserves the last usable file. Check for upstream changes before attempting another download. After 30 days show the reminder on cost queries, keep using the saved prices and wait for the user. New settings default to off. Only cost-enabled tasks freeze prices.json at lock. Routing uses comparable platform history, reference history then local workload quotes regardless of display. Deferred queries never write estimates into learning history. An empty snapshot stays empty. Never recalculate a saved cost from today's table.

## Producing a report

Use the native host counters for this task only. Read a dedicated JSONL with `python -B scripts/billing.py trace FILE` when available. Supported inputs include Codex total_token_usage, Claude result.modelUsage and Gemini per-response usageMetadata. Check cumulative scope, model IDs and the breakdown before accepting them. Do not use earlier tasks in a shared session. Without a verified task delta, leave usage unknown.

Supply report.usage as in [learning](learning.md). For each charge attach tokens as a list, preferably one entry per request. An illustrative single request follows.

```json
{"id":"parent","models":["gpt-example"],"kind":"unknown","tokens":[
  {"model":"gpt-example","prompt":100,"completion":20,"input_cache_read":30,"input_cache_write":10}
]}
```

- Each token belongs to exactly one bucket. Prompt excludes all cache hits and writes. Completion excludes separately supplied internal_reasoning. Split one-hour cache writes into input_cache_write_1h. Never add reasoning twice. Require the four example counts, using zero only for known absence. Include internal_reasoning when priced differently. Text-token estimates exclude tools, media and other non-token charges.
- Mark totals across requests with aggregate=true. If totals could cross a long-context tier, supply per-request counters or leave the cost unknown. Use exact IDs. Only known spelling variants are normalised. Do not guess a substitute model.
- Give distinct billing scopes unique IDs and source IDs. Include retries in the original totals or attach them separately once. Use included_in only when the parent's totals cover that worker. Mark report.complete true only if every scope is covered. Keep actual platform kind and usd separate from the OpenRouter reference.
- off creates no cost receipt. on-demand defers estimates until prices.py cost TASK using only the frozen snapshot. detailed (legacy always) estimates at close. All modes enforce limits and identity. Warn immediately about limits. For details report openrouter.lines with exclusive counts, unit rates and totals, plus platform_summary separately. Missing usage or pricing means unknown or a clearly labelled subtotal. Display the saved estimate without repricing it.
- For routing, supply learning.expected_tokens with the same numeric fields and no model ID to compare the same expected request across eligible workers. Without a forecast the router compares 1,000 uncached input and 250 output tokens. Comparable observed platform totals take precedence over reference history and workload estimates. This workload is for ranking only. Never use it in a receipt.

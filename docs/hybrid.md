# Hybrid is optional

Smart filters out other providers. Hybrid needs a trusted, already available bridge. Mission does not provision accounts, forward credentials, purchase credit or install a cross-provider transport.

From the checkout, choose one command. Substitute your own host for codex.

```sh
python -B core/scripts/preferences.py codex --mode hybrid
python -B core/scripts/preferences.py codex --mode smart
```

The second line turns Hybrid off. In chat use the host prefix followed by hybrid on or hybrid off and approve the proposed settings.

For each cross-host job show the user which provider will get which inputs and tools, the destination, budget and stopping conditions. After consent the coordinator sets cross_host=true and hybrid_approved=true inside learning. Check quota and eligibility before dispatch. Transfer only approved data. No bridge means BLOCKED or a separately approved local plan. Unverified provider identity remains unknown.

A one-task mode_override can narrow Hybrid to Smart or Single. Manual pins a local worker. The protocol cannot create an OS sandbox.

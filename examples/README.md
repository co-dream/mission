# Preview a recommendation

Run from the repository root in a default Smart profile. The example uses synthetic workers, not provider IDs.

```sh
python -B core/scripts/coach.py suggest examples/simple.json
```

Expect codex/gpt-small/low with default settings. Both candidates are marked available only for this fixture. No provider is contacted. Set available=false on a copy of the small candidate to exercise filtering.

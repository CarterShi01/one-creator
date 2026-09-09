# Provider integration migration inventory

These Python journeys are retained as targeted Provider integration probes while their invariants move into the
Cockpit Next Persona Journeys listed in `e2e/migration-manifest.json`. They are not an E2E entry and must not be used
to claim that a user-visible workflow passed.

For diagnosis only, run the module directly from the repository root:

```bash
uv run python -m tools.verification.provider_journeys.run --list
```

The code can connect to live Providers and may spend model tokens in `--mode full`. Credentials and generated receipts
remain local; the supported product acceptance command is always `bash e2e/run.sh contract|full`.

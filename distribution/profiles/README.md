# Distribution Profiles

This package materializes target-neutral Agent Profile releases from OC App
system Roles and Team business declarations. It owns profile schemas, content
addressing, release reading, and provider-facing publication; it does not own
MCP registration, credentials, or Team declarations.

```bash
uv run python distribution/profiles/ops/compile.py
uv run python distribution/profiles/ops/validate.py
uv run python distribution/profiles/ops/check_drift.py
```

System policy and skill content is owned by `oc_app/roles/system`; Team role,
skill, resource, and Hand declarations are owned by `oc_app/domains/team`.

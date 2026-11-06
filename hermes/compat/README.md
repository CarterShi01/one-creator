# Historical OC compatibility (not runtime)

This tree preserves retired OC adapters and administrative migration tools.
It is not a product entrypoint, an independent Hermes runtime dependency, or
an automatically supported migration command. No tool here should be run on
User Home without a separately reviewed legacy Catalog and maintenance plan.

No directory-wide import exemption exists. The remaining executable integration
adapters use only Hermes-native errors and small local wire-format primitives;
they do not import OC or Storage. Resident/Schedule adapter class interfaces are
retained for the separately owned integration suite. The resident mock does not
import this tree (verified in a relocated Hermes-only process).

## Non-executable historical source

Eight retired files retain their exact bytes with a .py.archived suffix:
Storage paths/provider_home, storage-ops migrate_provider/backup_snapshot and
their two selftests, Team hermes_usage, and Schedule adopt_system_jobs.
They depended on retired OC registration, SQL usage or Storage authorities and
were not native mock runtime. They are evidence, not importable modules or
supported migration commands. Do not load them with runpy/importlib/exec or
rename them back as an automatic startup or recovery action. No Catalog, Home,
activation record or data was changed. Preserve old authority and source data;
any future recovery needs a separately reviewed offline plan and explicit owner
approval. The independent mock migration continues to use hermes.mock.migrate,
which preserves the original Home and has its own role/layout preflight.

Hermes source locks now resolve checkout and patched build output below Hermes
itself. There is no ops import, enclosing vendor fallback, or dynamic source-path
injection. Moving the Hermes directory preserves canonical patch hashes/keys.

## Stage2 validation (2026-11-06)

Pre-commit validation snapshot based on HEAD 1722e214; no deployment. Serial evidence:
/tmp/hermes-owned-stage2-xz8m6d51/results.json, all six entries exit 0.

- product_source_boundary and product_artifact_gate --source: PASS; no compat exemption.
- Original mock regression: 56/56 PASS (52.553s).
- Standalone source/build: 4/4 PASS (7.580s), copied Hermes-only source,
	denied oc_app/storage/ops/distribution/cockpit imports, no compat loaded.
	Only upstream gateway classes are explicit test doubles; fresh locked upstream
	validation separately exercises the real patched functions.
- Real local Git fixture: actual clone + patch check/apply + atomic materialize
	+ reuse; original source/CRLF patch unchanged, no Git alternates.
- Fresh locked upstream four patches/native ledger + real SQL receiver: PASS.
- Six core generated artifacts compared read-only: PASS; eight mock services.

Changed runtime/build files: build/source_manager.py, mock/operate.py,
mock_runtime.py, mock/locks.yaml, api/cron_client.py. Compat changes retain
resident/schedule adapter signatures using primitives.py and native Cron errors;
the eight archival renames preserve original bytes. Tests are
test_bridge_completion.py, test_standalone_source.py, run_owned_stage2.py,
and the product-side external Agent separation tests. One-shot archival/audit
helpers were removed after validation; they are not supported entrypoints.
This snapshot covers the native/compat workstream, not the separate UI, client,
integration-suite or product-gate workstreams in the same Stage2 change.
Integration owners can keep importing the resident/schedule adapter interfaces;
old Team usage, adoption and Storage migration modules are now evidence only.

Not claimed: real Docker/image builds, upstream dependency installation, model
inference, live MCP/provider registration or production/Home migration. Mock
remains resident by design; this source separation does not stop any service.
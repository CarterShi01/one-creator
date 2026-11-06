# Stage 2 product boundary handoff

Base: 1722e21498e7123d79ae062f7f4eb719d8b79f05. Local/offline only;
no Docker build, Cython, production operation, commit, push or credential access.

## Owned changes

- Product guards renamed to product_artifact_gate.py / test_product_artifact_gate.py.
- Positive source roots/files, mandatory roots/files and shared no-mock rule.
- Central legacy_dedicated_names remains negative metadata, not silent exclusions.
- product_source_boundary.py checks Python imports in both directions, dedicated
  filenames and production UI graph. Only explicit tests/integrations are excluded.
- Panel/edge Dockerfiles COPY positive build resources, never entire web/panel roots.
- CI retains trusted source receipts and actual image gates on amd64 and arm64.
- check_product_staging.py deletes Hermes in a disposable source workspace before
  selecting/staging and running the real Application/catalog and installer imports.

## Commands (from this independent tree with the existing Python environment)

- python -B tools/verification/test_product_artifact_gate.py
- python -B tools/verification/product_source_boundary.py
- python -B tools/verification/product_artifact_gate.py --source
- python -B -u deployment/tests/check_product_staging.py --contexture-source vendor/contexture --receipts-directory /tmp/oc-stage2-trusted-receipts --deployment-suite
- python -B -u deployment/tests/run_stage2_product_verification.py

## Observed results

- Original 31 artifact tests retained; 38 total tests PASS, including red/green
  bidirectional source fixtures, missing roots, no-mock source and broad-COPY negatives.
- Materialized Contexture 27f20868: 860 staged files, Hermes zero; real catalog
  role/skill/tool = 79/62/334; four owners + minimal Project initialized; installer imports PASS.
- Deployment, DigitalOcean ingress/first-login, owner bootstrap, restore candidate,
  restore cutover, release host, public OCI, Marketplace and personal-image checks PASS.
- Exactly five services; server dependency lock unchanged, no Hermes dependency.
- Full suite intentionally remains RED until other owners finish reverse imports.
  No temporary compat/ or runtime exemptions were added to hide them.
- Recorded run: /tmp/oc-stage2-product-qi2xcwrh/results.json (live migration snapshot).

## Main-agent synchronization required

- Update check_product_entrypoints.py's old artifact-gate runner path (outside ownership).
- Update any stage1/final runners and local task labels invoking the two old filenames.
- Hermes owner must remove ops imports and product-root imports from compat runtime,
  or move genuinely integration-only modules into the explicit integrations boundary.
- Storage owner must finish the backup_snapshot provider_home dependency move.
- Re-run the final runner after all agents stop writing; current intermediate failures
  are not a final source-isolation verdict. Standalone Hermes copy/UI tests belong to
  the Hermes/UI agents. Actual image/dual-arch evidence is CI-only, not claimed locally.
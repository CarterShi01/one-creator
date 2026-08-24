---
doc: report
title: OC App single-facade P1 unified Host receipt
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_oc-app-single-facade
report_kind: acceptance
harvest: ["none: intermediate unified-host evidence retained for final acceptance"]
date: 2026-08-24
baseline_commit: d8de94a1f17d525bc0ba5c1bf217ef512c42ca83
plan: ../../briefs/oc-app-single-facade-internal-runtimes-implementation-plan.md
---

# P1 unified Host receipt

## Implemented

- `oc_app.runtime` now compiles `oc_app.app` once and serves a composed ASGI
  application instead of starting an MCP-only uvicorn internally.
- The MCP SDK's mountable Streamable HTTP application owns the single serving
  lifespan and opens the compiled Index once.
- Contexture `RestSurface` receives another runtime view of the exact same
  compiled Index; it does not receive a second lifespan scope.
- The existing 44 explicit human REST mappings moved to
  `oc_app/http/routes.py`. Cockpit Backend imports that closed route table, so
  there is one route declaration even while the old Backend process remains.
- MCP and REST share the same configured business `TokenVerifier` and required
  door scopes. REST never falls back to anonymous access when no verifier is
  configured.
- A common outer request guard enforces Host/Origin rebinding protection for
  REST as well as MCP. The MCP child retains its own SDK validation.
- `/health/live` exposes process liveness without dependency or credential
  details.
- `/v1/snapshot` and `/v1/board/card/{id}` are already composed into the new
  Host from the OC App-owned human read model. The old Cockpit Backend remains
  available until the Panel cutover phase.

## Structural evidence

`oc_app.tests.check_single_facade_host` asserts:

- `compile_application` is called exactly once;
- MCP server Index and REST runtime Index are the same object;
- the human REST surface has exactly 44 unique method/path pairs;
- unauthenticated REST is rejected;
- a forged Host is rejected with 421;
- an authenticated explicit REST Tool succeeds;
- snapshot projection succeeds through the unified Host;
- unpublished `/v1` routes return 404;
- the existing authenticated MCP process test still passes against the same
  runtime entry point.

## Verification

```text
uv run contexture check
  PASS — 58 roles, 48 skills, 199 tools

uv run python -m oc_app.tests.check_runtime
  PASS

uv run python -m oc_app.tests.check_runtime_http
  PASS

uv run python -m oc_app.tests.check_single_facade_host
  PASS

uv run python -m cockpit.backend.selftest_snapshot
  PASS
```

## Cutover state

No deployment port or client has switched in P1. The OC App service still
uses its existing environment-selected port (currently 8940 in Compose), while
`oc-private-edge`, Account API, Cockpit Backend, Distribution and Runner Relay
remain available. This is intentional: source parity precedes the `:8932`
cutover and deletion phases.

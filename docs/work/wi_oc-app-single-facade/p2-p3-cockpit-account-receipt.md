---
doc: report
title: OC App single-facade P2/P3 Cockpit and Account receipt
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_oc-app-single-facade
report_kind: acceptance
harvest: ["none: intermediate Cockpit and Account evidence retained for final acceptance"]
date: 2026-08-24
baseline_commit: d8de94a1f17d525bc0ba5c1bf217ef512c42ca83
plan: ../../briefs/oc-app-single-facade-internal-runtimes-implementation-plan.md
---

# P2/P3 Cockpit and Account receipt

## P2 — Cockpit REST and read models

- The canonical 44-route human REST table now lives in `oc_app/http/routes.py`.
- `/v1/snapshot` and `/v1/board/card/{id}` are served by the unified Host from
  the already OC App-owned `oc_app.read_models.human` implementation.
- Cockpit Backend imports the same route table during the rollback window; it
  no longer owns a duplicate route declaration.
- Panel's tunnel client prefers `OC_APP_BASE_URL` and retains the old Backend
  URL only as an explicit migration fallback.
- The unified path does not trust `X-OC-Principal`; it derives the caller from
  the Account-issued bearer credential.

## P3 — Account pre-auth and session authority

- Account now owns an HMAC-SHA256, versioned `oc1.*` opaque session format.
- Tokens carry only Account identity, role, epoch, issued/expiry time and a
  random ID. Verification checks signature before parsing, expiry, live
  Account status, role and current session epoch.
- `POST /v1/account/authenticate` and `/activate` are explicit pre-auth routes.
  They are body-limited and protected by a source-local failure throttle.
- `GET /v1/account/self`, `/projects` and `/session-epoch` require the shared
  OC App bearer verifier. A member cannot query another account's epoch.
- Account sessions are composed with the existing configured machine-token
  verifier, so MCP and REST use one verifier chain and one Principal shape.
- The signing secret is 32+ bytes, belongs only to OC App Account and is never
  passed to Panel. Panel stores the returned token in its existing HttpOnly,
  SameSite cookie and treats it as opaque.
- Panel forwards the opaque cookie as the OC App bearer. It sends no asserted
  principal headers on this path. The old locally signed env session remains
  only as the rollback leg while the old Account Host exists.

## Verification

```text
uv run python -m oc_app.tests.check_account_http_session
  PASS — issue, signature tamper, expiry, activate, self, member isolation,
  source-local throttle and epoch revocation

npm --prefix cockpit/panel run build
  PASS

uv run python -m oc_app.tests.check_panel_single_facade
  PASS — real OC App + real Node Panel login/cookie/snapshot/revoke chain

uv run python -m oc_app.tests.check_single_facade_host
  PASS

uv run python -m oc_app.tests.check_runtime_http
  PASS — existing MCP authentication and concurrent callers unchanged

uv run python -m cockpit.backend.selftest_snapshot
  PASS — rollback Backend projection remains valid
```

## Deployment state

`OC_ACCOUNT_SESSION_SECRET` and its TTL are declared additively in the root
Compose and environment example. `OC_APP_BASE_URL` is declared additively for
Panel. The old Account/Cockpit service variables are still required by the
current deployment file until the final topology cutover; no port has been
removed in P2/P3.

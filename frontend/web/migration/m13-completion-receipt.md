# M13 independent-product completion receipt

- Decision date: 2026-09-04 (Asia/Shanghai).
- Decision authority: Founder.
- Decision: retain `https://oc-next.enjoyapier.cloud` as the Cockpit Next product entry; leave
  `https://oc.enjoyapier.cloud` on the existing Cockpit; do not create `oc-legacy`, switch canonical origin or retire
  Legacy in the current scope.
- Governing record: ADR-0132.
- Public Next revision: `m13-20260904b`.
- Public Next `index.html` SHA-256: `719f5abbe4f6cb0ed6885d4760cd2b8cf4a6fcae5774fef58ae163a6e1913e5b`.
- Dormant rehearsal artifact: `m13-20260904a`, never activated.

Execution-boundary repair included in the closing release:

- Next production builds enable the existing top-level Omnigent OIDC handoff;
- issuer, authorization endpoints, logout return and fixed `/auth/oc-complete` return all use `oc-next`;
- Studio remains the only permitted iframe origin; no authorization/login page was added to `frame-src`;
- public desktop/mobile Firefox release checks passed after activation.

Completion meaning:

- M8–M12 product, Web/PWA, parity, route, accessibility, performance, security, supply-chain and rollback gates remain
  accepted exactly as recorded in their receipts.
- M13 is complete by explicit scope replacement, not by pretending a canonical switch or Legacy retirement occurred.
- The two public products remain operationally isolated at their existing origins.
- Canonical/Legacy preparation scripts and the staged artifact are retained only as dormant, Founder-gated evidence.
- Any future domain consolidation or Legacy retirement is a new change requiring fresh approval and verification.

Closeout verification must prove the public `oc-next` revision/API/deep link/PWA/security headers, the unchanged Legacy
title/API, the remote pointers and absence of `oc-legacy` DNS/site, a clean pushed Git state, and dormant runbook text.

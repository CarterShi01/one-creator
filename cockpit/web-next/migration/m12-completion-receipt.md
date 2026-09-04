# M12 release-candidate completion receipt

- Technical completion: 2026-09-04 (Asia/Shanghai).
- Scope: desktop Web + installable mobile Web; native iOS/Windows criteria are superseded for this release by the
  Founder scope decision, not represented as passed.
- Candidate state: all automatable parity, route, accessibility, performance, security, supply-chain and rollback
  gates passed under the unified `verify:release` run.

The closed matrix contains 25 complete Surfaces, 55 classified Actions and 37 route fixtures with zero unknowns. The
release produces a CycloneDX SBOM, third-party notice, budget report and rollback receipt. P0/P1 known defect count is
zero at candidate freeze.

## Final gate evidence

- 10 core/contract tests, 42 retained product journeys, 43 desktop/mobile Axe scenarios and 4 release-quality browser
  tests passed.
- 25 complete Surfaces, 55 classified Actions and 37 stable route fixtures passed the release audit; high-confidence
  tracked/untracked credential signatures found: zero.
- Cached npm advisory audit: zero vulnerabilities across 327 installed production/development packages. Production
  SBOM components: 25, all with license metadata.
- Production JS/CSS/service worker: 1,468,896 raw bytes and 353,487 gzip bytes. Largest minified chunk: 435,334 bytes;
  no chunk or total release budget exceeded.
- Candidate index SHA-256 prefix `26cabaf83841` activated and the injected-failure known-good rollback passed.

Two human/external gates remain outside technical completion: the Founder's concrete product experience review, and
explicit approval of the canonical domain switch. M13 additionally requires working `oc-legacy.enjoyapier.cloud`
DNS/HTTPS before the approval can be exercised.

## Unified public candidate

- Published revision: `m12-20260904a` at <https://oc-next.enjoyapier.cloud/>.
- Remote atomic pointer: `releases/m12-20260904a`; retained known-good: `m8-20260904a` and earlier milestones.
- Remote `index.html` SHA-256:
  `0e6e832e3c73e813a2d36830d5baba983f7a493aebaa9248edb7250138441c23`.
- Public root, Runtime Center deep link, non-root SPA fallback, `/api/health`, manifest and Service Worker passed.
- `sw.js` is JavaScript/no-store with explicit root scope; manifest MIME is `application/manifest+json`; hashed assets
  are immutable. CSP contains exact Omnigent frame, worker and manifest boundaries plus restrictive permissions.
- Omnigent public CSP now permits only self, canonical Cockpit and the `oc-next` preview origin.
- Firefox 152 public acceptance passed on desktop and 390×844 mobile Web: revision/deep link, logged-out admission,
  PWA headers, no document overflow and zero console errors.
- Legacy <https://oc.enjoyapier.cloud/> remained HTTP 200 with title `oc-cockpit` throughout deployment.

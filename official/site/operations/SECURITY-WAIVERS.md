# Release security waivers

## GHSA-fc5q-39xc-vjpf (expires 2026-12-18)

`picomatch@4.0.7` is transitively used by the pinned Vite build toolchain. The
advisory describes denial of service when an attacker can supply a crafted glob
to a long-running Node.js process. The OC website build uses repository-owned
configuration and file names, then publishes static files; Vite, Node.js, and
`picomatch` are not present in the deployed website.

As of 2026-11-18, upstream has no patched release. Candidate fixes remain
unmerged, so OC does not substitute an unreviewed fork. The release gate instead
enforces all of these conditions:

- the production dependency audit has no vulnerabilities;
- the only full-audit root advisory is GHSA-fc5q-39xc-vjpf;
- the exact package version and registry integrity are pinned and build-only;
- propagated audit entries are limited to the known Vite build chain;
- the waiver fails closed on 2026-12-18, or earlier if any condition changes.

Remove this waiver and return to an unqualified audit as soon as upstream ships
a reviewed fixed version.

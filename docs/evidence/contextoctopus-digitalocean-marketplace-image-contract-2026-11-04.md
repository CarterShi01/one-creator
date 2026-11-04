# ContextOctopus DigitalOcean Marketplace image contract evidence

Date: 2026-11-04

Language: English is authoritative

Scope: reproducible offline image packaging and provider-template validation.
This is not evidence of a created snapshot, live certificate issuance, a
DigitalOcean Marketplace listing, or Vendor Portal approval.

## Implemented candidate

`deployment/marketplace/digitalocean/` now provides one bounded image build:

- `image-contract.json` pins Ubuntu 24.04 amd64, Packer 1.16.2, DigitalOcean
  plugin 1.4.2, exact Docker packages, Caddy 2.11.8, the hashed host dependency
  lock, official DigitalOcean source revisions and validator checksums;
- `host_bundle.py` builds and extracts a deterministic 12-file host import graph
  with outer/inner SHA-256 checks, fixed metadata, a source-revision binding and
  an exact member allowlist;
- `marketplace.pkr.hcl` treats the cloud token as a sensitive build-only input,
  uploads only checksum-bound artifacts, runs install, cleanup and validation,
  and emits a snapshot manifest;
- `010-install-image.sh` uses the official Docker repository, verifies the
  Caddy package and Python wheels, and calls the existing digest-pinned launcher
  to acquire and signature-verify the Personal release rather than directly
  unpacking it;
- image files define a non-root Caddy service, root-only Certbot renewal, a
  permissioned Unix admin socket, a root/caddy TLS copy boundary and an
  interactive root-only SSH setup hook; and
- `900-clean-image.sh` refuses non-Packer use and clears logs, build inputs,
  DigitalOcean agent state, SSH identity, cloud-init state and machine identity.
  `990-validate-image.sh` checks the final state before executing the pinned
  official DigitalOcean image validator.

The master-only release workflow now has an explicit, default-off
`build_marketplace_snapshot` path. It creates the host bundle from the exact
workflow SHA and uses the launcher and signed release produced earlier in that
same job. Three independent conditions prevent accidental spend: the workflow
boolean, a non-empty repository secret, and the build script's literal
`CONTEXTOCTOPUS_CREATE_BILLABLE_SNAPSHOT=YES` guard. The resulting manifest is
retained, but no Vendor Portal mutation is automated.

The existing first-login module now serializes concurrent SSH sessions, copies
certificate material atomically with `0640 root:caddy` ownership, validates
renewed short-lived IP leaves, and reloads Caddy without enabling a public
admin port. The Caddyfile uses a Unix admin socket and disables HTTP/3 so the
declared firewall surface remains exactly TCP 22, 80 and 443.

## Executed evidence

The following passed from the isolated one-creator worktree:

```text
ContextOctopus DigitalOcean ingress selftest: PASS
ContextOctopus DigitalOcean first-login selftest: PASS
DigitalOcean Marketplace contract verification: ok=true, host_files=12
Packer v1.16.2 checksum: PASS
Packer DigitalOcean plugin v1.4.2 initialization: PASS
Packer full template validation: configuration valid
Caddy v2.11.8 package checksum and generated Caddyfile adaptation: PASS
Python 3.12 clean host lock install/import and Certbot 5.4.0 startup: PASS
Ruff focused checks: PASS
Pyright focused checks: 0 errors, 0 warnings
```

The contract verifier also built the same host bundle twice and obtained
identical bytes, safely extracted every allowlisted source, parsed every Python
file, and rejected an archive with appended bytes. The first-login selftest
proved initial TLS copy, renewal replacement/reload, phase replay, the
install-returned-pairing-pending recovery path and concurrent-session lock.

## Source audit

The implementation was calibrated against primary sources current on the
evidence date:

- DigitalOcean `marketplace-partners` revision
  `b70878804ca27c01d5f5e882d26485defbaba210`;
- DigitalOcean `droplet-1-clicks` revision
  `a73703dcc2b21788caa4b0e7ab8934f3b1a8a323`;
- the official Docker Ubuntu repository and installation guide;
- the official Caddy 2.11.8 GitHub release and Caddy Unix-admin documentation;
  and
- HashiCorp's official Packer 1.16.2 release.

The official DigitalOcean validator and cleanup-reference SHA-256 values are
stored in the machine contract. The build downloads the validator only from
the pinned revision and verifies it before execution.

## Honest remaining gate

`personal-ingress` remains blocked. No DigitalOcean API token was supplied and
no billable Droplet or snapshot was created in this slice. A release operator
must still run the build using artifacts from one green master workflow, then
prove on a disposable fresh Droplet:

1. first interactive SSH setup and Account claim;
2. public CA-verified IP TLS and private Cockpit login;
3. forced certificate renewal plus Caddy reload;
4. interrupted setup replay and host reboot;
5. signed update and rollback; and
6. encrypted backup, isolated restore and business probe.

Only after those observations and Vendor Portal approval may the Home cloud
button or `personal-ingress` gate change from blocked.

# ContextOctopus Personal installer-candidate evidence

Date: 2026-11-04

Language: English is authoritative

Scope: repo-less installer packaging and local cross-architecture execution.
This evidence does not claim that the installer or Personal release has been
published.

## Implemented boundary

`deployment/personal/installer.Dockerfile` layers the reviewed Deployment CLI
over the Personal OC App image and copies fixed Docker 29.1.2, Compose 5.0.0
and Cosign 3.0.4 binaries from digest-pinned multi-architecture images. It
includes only the provider and recovery modules required by the lifecycle CLI,
runs as UID/GID 10001 by default, and has no package-manager or network
bootstrap step.

`deployment/build_personal_installer.py` produces one mode-0700 Bash launcher
for Linux amd64/arm64 and WSL2. The builder accepts only the fixed
`ghcr.io/cartershi01/contextoctopus-personal-installer` package at a SHA-256
digest. The launcher:

- checks the local Docker Engine and Compose before mutation;
- unsets `DOCKER_HOST` and `DOCKER_CONTEXT`, so ambient state cannot redirect
  installation to another daemon;
- creates only an explicit owner-private Instance root;
- runs the installer image read-only with `no-new-privileges`, all Linux
  capabilities dropped and a bounded temporary filesystem;
- exposes only the local Docker socket, Instance root, and paths explicitly
  named by lifecycle arguments; and
- forwards arguments as an array without `eval` or shell reconstruction.

The master-only release workflow now builds and pushes that runtime for
`linux/amd64,linux/arm64` with SBOM and maximum provenance, binds the launcher
to the resulting OCI index digest, emits a SHA-256 sidecar, attests the
launcher, and retains it with the signed Personal release candidate. Its
sidecars now contain only the digest and basename rather than a transient
GitHub Runner path. The same job builds and attests the closed official-host
package described in the release-host evidence.

## Executed evidence

The complete Deployment selftest passed, including safe launcher assembly,
mode, syntax, hardening markers, fixed-package enforcement and partial-output
cleanup. The Personal image contract, focused Pyright checks and workflow YAML
parse also passed.

Two real local image paths were exercised:

| Architecture | Build and runtime observation |
| --- | --- |
| amd64 | OC App and installer images built; Docker 29.1.2, Compose 5.0.0 and Cosign 3.0.4 executed; the lifecycle CLI generated a real local plan; the nested client reached the host Docker Engine. |
| arm64 | OC App and installer images built through registered QEMU binfmt; Cosign reported `linux/arm64`; the non-root lifecycle CLI generated the same plan; Docker client 29.1.2 reached host Engine 29.5.0. |

The ARM64 installer image reported user `10001:10001`, the expected Python
entrypoint and a 158,342,471-byte local image size. These local sizes and
manifest digests are observations, not release identities.

## Remaining gates

The release remains blocked and Home correctly emits no install command until:

1. the fixed workflow completes successfully on `master`, producing real OCI
   indexes, SBOM, provenance, release signature and attestations;
2. the installer GHCR package is publicly pullable;
3. the launcher, checksum and signed Personal archive are sent through the
   restricted receiver and independently retrieved from
   `oc.enjoyapier.cloud/releases` (or the future dedicated release host) with
   byte identity;
4. the approved remote HTTPS ingress is available; and
5. the provider Marketplace snapshot and interactive first-login wrapper pass
   their separate acceptance.

macOS native Docker Desktop launcher behavior is not claimed by this candidate;
the current launcher fails honestly outside Linux/WSL2.

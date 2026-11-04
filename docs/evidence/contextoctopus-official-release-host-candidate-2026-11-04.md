# ContextOctopus official release-host candidate evidence

Date: 2026-11-04

Language: English is authoritative

Scope: deterministic Personal publication packaging, restricted transport,
atomic static-host receipt and live host preparation. The current public base
is `https://oc.enjoyapier.cloud/releases`; the future dedicated domain does not
yet exist. This evidence does not claim that a Personal release, GitHub Actions
candidate or public GHCR image exists.

## Outcome

The missing official-host publication mechanism is now implemented without
creating a second product service. The release host is a static distribution
origin and owns no Account, Instance, Plan, Component or customer data. One
version is one immutable `/personal/<semver>/` directory containing exactly:

- `publication.json`;
- the checksum-bound installer and its portable SHA-256 sidecar; and
- the signed Personal archive and its portable SHA-256 sidecar.

There is no mutable `latest` pointer. Home continues to use explicit
server-owned publication values and remains fail-closed while any value,
Marketplace URL or public gate is absent.

## Producer and receiver

`deployment/release_host.py` uses only the Python standard library so the exact
reviewed file can be installed root-owned behind an OpenSSH forced command. The
producer validates the launcher version and digest-pinned installer runtime,
the Personal archive's closed member set and identity, both sidecars, source
revision and timestamp. It emits deterministic gzip/tar bytes and a manifest
binding filenames, sizes and SHA-256 digests.

The receiver bounds compressed and expanded bytes, member count and per-file
size; rejects links, devices, paths, duplicate names, PAX overrides and extra
files; and revalidates the complete package after extraction. It uses an
owner-only staging root and an advisory lock to serialize writers. The final
directory is created by same-filesystem rename and made read-only. An identical
retry returns `already-published`; a different package for the same version is
rejected. A crash after rename but before permission hardening is repaired by
the identical retry.

`deployment/release-host/install-host.sh` installs a dedicated locked-password
publisher account and root-owned receiver. Its one authorized key uses
OpenSSH's `restrict` and exact forced command. The checked-in Nginx site exposes
only versioned files, denies the private incoming directory and listings, sends
immutable cache and security headers, and reserves certificate issuance as a
separate reviewed operation.

## CI boundary

The manual master-only workflow now:

1. writes portable checksum sidecars without Runner paths;
2. builds and attests the closed publication package;
3. retains that package with the original candidate;
4. performs no release-host mutation by default; and
5. only when `publish_official_release=true`, writes the dedicated key into an
   ephemeral mode-0600 directory, uses a pinned `known_hosts`, invokes the
   fixed remote command and verifies the returned receipt against the retained
   package.

The DigitalOcean snapshot toggle remains independent. Publishing static bytes
does not claim that a provider image or the complete Home offer is ready.

## Executed evidence

`deployment/tests/selftest_release_host.py` passed with these observations:

- two builds from the same inputs were byte-identical;
- the five-member set and portable checksum grammar were exact;
- atomic publication and identical retry passed;
- different bytes for the same version were refused;
- path traversal, excess members and a Runner-absolute checksum were refused;
- two concurrent receiver processes produced exactly one `published` and one
  `already-published` result;
- the receiver rejected a missing forced-command identity;
- a fake pinned-SSH transport completed the package-to-receipt loop; and
- the transport did nothing without its literal external-mutation guard; and
- the public verifier proved five-file byte identity and rejected both a
  redirect and a missing HSTS policy.

Focused Ruff and Pyright completed with zero findings. Bash syntax, workflow
YAML parsing, a real Nginx 1.24 configuration parse with an isolated test
certificate, and the complete Deployment selftest passed.

## Live host-preparation evidence

The reviewed fallback installer prepared `211.159.154.240` without publishing
a test release. The exact pre-change Nginx site remains recoverable at
`/home/deploy/contextoctopus-release-host-backups/20261104T062913Z-oc-cockpit`.
Host Nginx validation and reload succeeded.

The dedicated `contextoctopus-release` account owns only its mode-0700 home and
SSH directory plus `/var/www/contextoctopus-releases`. The receiver is
root-owned and mode 0755. Incoming staging is mode 0700, the public root and
empty `personal` directory are mode 0755, and no `1.2.3-rc.1` test directory or
other release version was created.

The publisher key fingerprint is
`SHA256:DYEYy+baDorFN2A54O82QII/98pqonLSfJd8zFPWtwk`. The public host Ed25519
fingerprint observed through the established trusted tunnel, the host's own
key and the retained CI pin is
`SHA256:e1DANDZ0rltcYIBOOJv9G+mPOsagSfrDw3XYAirlJqs`. Through that trusted path:

- the exact `publish-personal-release` command with empty input reached the
  receiver and failed as `publication package is empty`;
- an attempted `id` command still reached the forced receiver and failed as
  `release receiver requires the exact forced SSH command`;
- the private incoming URL and a nonexistent artifact returned public 404;
- the fallback release location returned immutable cache and security headers;
  directory listing remained disabled; and
- the website root, `/app` and `/api/health` all remained HTTP 200 after reload.

The current Codex container cannot connect directly to public TCP 22 and uses
the established `172.17.0.1:2222` transport. This does not weaken the CI host
pin: the retained `known_hosts` entry for `211.159.154.240` was constructed
from the matching already-trusted Ed25519 key, not trusted from an unauthenticated
network scan.

## Remaining live gate

Host preparation and the two public 404 isolation probes are complete. Before
any Home install option can be advertised as available:

1. dispatch the master workflow and review its first OCI indexes, SBOM,
   provenance, Sigstore bundle and attestations;
2. configure the reviewed GitHub key, host pin and repository variables, then
   enable official publication deliberately and retain its verified receipt;
3. retrieve all five public files without redirects and compare them byte for
   byte with the workflow artifact; and
4. complete the separate Marketplace snapshot and ingress acceptance.

Until those external observations exist, `release-ci` remains an honest
machine-readable blocker and Home emits no installation command.

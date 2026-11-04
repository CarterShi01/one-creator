# ContextOctopus official release-host candidate evidence

Date: 2026-11-04

Language: English is authoritative

Scope: deterministic Personal publication packaging, restricted transport,
atomic static-host receipt and live host preparation. The current public base
is `https://oc.enjoyapier.cloud/releases`; the future dedicated domain does not
yet exist. Personal release `0.1.0-rc.1` now exists at that fallback base. Its
four product GHCR packages remain private until their one-time, irreversible
GitHub visibility confirmations are completed, so Home does not yet advertise
the installer.

## Outcome

The official-host publication mechanism is implemented and has published its
first immutable version without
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
2. always emits keyless Sigstore bundles for the Personal archive, installer
   and closed publication package;
3. retains that package with the original candidate;
4. proves the installer and every release image are anonymously readable at
   their exact digest, without ambient Docker or GitHub credentials;
5. performs no release-host mutation by default; and
6. only when `publish_official_release=true`, writes the dedicated key into an
   ephemeral mode-0600 directory, uses a pinned `known_hosts`, invokes the
   fixed remote command and verifies the returned receipt against the retained
   package.

GitHub Artifact Attestations are an additional public-repository index, not the
only provenance evidence. GitHub rejects that feature for a user-owned private
repository, so those three Actions steps are capability-gated while the
portable Sigstore bundles remain mandatory. The first attempted run exposed
this documented platform restriction before any publication; the corrected
run signed and retained every candidate byte.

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

`deployment/tests/selftest_public_oci.py` now supplies the offline red/green
oracle for the remaining visibility gate. It parses the exact closed
publication, derives the installer plus five runtime references, accepts only
repository-scoped anonymous Bearer challenges from the expected registry token
realms, and rejects a private token response, an unsafe realm, an unsupported
registry and a mismatched `Docker-Content-Digest`. The production offer script
was exercised against the real retained `0.1.0-rc.1` package while the product
packages were private: it failed before SSH with `publication OCI images are
not anonymously pullable`, and the Home release version remained empty.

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

## First immutable publication

GitHub Actions run `41790926496` built four `linux/amd64` and `linux/arm64`
OCI indexes from source revision
`2991d526ed7208e8c81e4e2ff3a7f091fecc1274`, assembled release
`0.1.0-rc.1`, produced the three portable Sigstore bundles and retained the
closed candidate artifact. Marketplace creation was false and no provider
resource was created.

The public Runner could not reach the intentionally private server SSH ingress
and timed out on `211.159.154.240:22`. The exact retained Actions artifact was
therefore downloaded and sent through the already-trusted
`172.17.0.1:2222` tunnel using the same dedicated publisher key and exact
forced command. The receiver returned `published`; its receipt binds source
revision, version, installer and archive SHA-256 values and URLs.

The public verifier then downloaded all five files without redirects and
proved exact byte identity, exact length, immutable cache policy, HSTS and
`nosniff`. The important public digests are:

- installer:
  `1df2471684ebc4fb930312e994e96a0259b99d878eedc8cd61f991c87ed08bca`;
- Personal archive:
  `bd3860c78c8847936887b6d7b951fd857eab63a7c0384c3228e72e6f24b7a293`;
- publication package retained from Actions:
  `90b1be19a0d9718bb650aa0440ea335a76616b6d974be1eb0fd4207fd863e1ec`.

The publisher now accepts an explicit validated port and bounds connection and
server-alive timeouts. Automatic CI publication remains deliberately disabled
by default; a future network slice may supply a reviewed reachable restricted
ingress without changing publication bytes or receiver authority.

## Remaining live gate

Host preparation and immutable static publication are complete. Before Home
can advertise the verified local and existing-server install options:

1. change the four product GHCR packages from private to public in GitHub's
   package UI (GitHub exposes no supported REST visibility mutation and warns
   that public cannot be reverted to private);
2. prove unauthenticated pull of each exact digest in the published release;
3. publish the already-verified installer/archive values into Home; and
4. separately complete Marketplace snapshot, ingress and listing acceptance
   before enabling only the recommended-cloud option.

Until the OCI visibility observations exist, Home emits no installation
command. Marketplace does not block the verified local or existing-server
routes, but it remains unavailable independently.

# Official Personal release host

Status: **receiver, fallback route and Personal `0.1.0-rc.1` are live**.

The initial public base is the already reviewed
`https://oc.enjoyapier.cloud/releases`. The future
`https://releases.contextoctopus.com` origin will serve the same bytes and
layout after that domain exists; it is not a second protocol or service. The
release host owns no Account, Plan, Instance or customer data. Each Personal
version is one immutable directory on disk:

```text
/personal/<semver>/
  publication.json
  contextoctopus-installer-<semver>
  contextoctopus-installer-<semver>.sha256
  contextoctopus-personal-<semver>.tar.gz
  contextoctopus-personal-<semver>.tar.gz.sha256
```

There is deliberately no mutable `latest` URL. Home receives the exact
installer URL, installer SHA-256, release URL and version from the reviewed
publication receipt. It exposes local and existing-server installation only
after every digest-pinned OCI image is anonymously retrievable. Marketplace is
an independent requirement for the recommended-cloud option only.

## Trust and mutation boundary

`deployment/release_host.py` is a standard-library-only producer and receiver.
The receiver accepts a bounded tar stream, rejects links, traversal, duplicate
or extra files, validates the inner Personal archive and portable checksum
files, then atomically renames one version into place. A retry with identical
bytes succeeds; a retry with different bytes is rejected. Existing versions
are never deleted or replaced.

The CI key must be dedicated to this one purpose. The checked-in host installer
creates `contextoctopus-release` and writes an OpenSSH `authorized_keys` entry
with `restrict` plus a forced command. The key cannot request a PTY, forward a
port, select another command or obtain an interactive shell. The account owns
only `/var/www/contextoctopus-releases`; the reviewed receiver remains
root-owned.

## One-time host preparation

After the operator has generated a dedicated Ed25519 key pair, the existing
public edge can be prepared end to end with:

```bash
CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES \
  deployment/release-host/install-fallback-edge.sh \
  /absolute/path/to/contextoctopus-release-publisher.pub
```

This uses the established Docker-mediated host administration path, retains an
exact Nginx backup, installs the restricted receiver and adds only the
`/releases/` route to the existing `oc.enjoyapier.cloud` TLS server. It rolls
the Nginx site back if validation or public smoke checks fail. The lower-level
`install-host.sh` remains available to a root operator on a new host.

Store the dedicated private key in the GitHub Actions secret
`RELEASE_PUBLISH_SSH_PRIVATE_KEY`.
Pin the host's real SSH host key, without `ssh-keyscan` inside the publication
job, in `RELEASE_PUBLISH_KNOWN_HOSTS`. Configure repository variables
`RELEASE_PUBLISH_HOST=211.159.154.240` and
`RELEASE_PUBLISH_USER=contextoctopus-release`.

`oc.enjoyapier.cloud.nginx.conf` is the active shared-edge snippet. The future
dedicated-site template remains `releases.contextoctopus.com.nginx.conf`;
certificate issuance and its enablement remain separate reviewed operations.

## Publication and acceptance

The manual release workflow defaults both external mutations to false. With
`publish_official_release=true`, it builds and attests one deterministic
publication package, sends it over the pinned SSH connection, and verifies the
JSON receipt against the locally retained package. The repository secret and
variables must already exist.

Before Home is unlocked, independently retrieve all five URLs below
`https://oc.enjoyapier.cloud/releases/personal/<version>/` over public HTTPS,
reject redirects, verify the two checksum files and compare the bytes with the
retained workflow artifact. Then review the GitHub artifact
attestations and the Sigstore bundle embedded in the Personal release. Prove
that the launcher image and every image in `release.json` are anonymously
readable at the exact digest. The Marketplace URL is independent; static and
OCI publication do not imply that the provider image passed live acceptance.

The byte and response-policy comparison is executable rather than a manual
check:

```bash
python3 deployment/release_host.py verify-publication \
  --receipt /absolute/path/to/contextoctopus-publication-<version>.receipt.json \
  --package /absolute/path/to/contextoctopus-publication-<version>.tar.gz
```

It refuses redirects and requires HTTP 200, the exact retained bytes,
`public, max-age=31536000, immutable`, HSTS and `nosniff` for all five files.

The anonymous image proof deliberately bypasses ambient registry credentials:

```bash
python3 deployment/public_oci.py \
  --publication-package /absolute/path/to/contextoctopus-publication-<version>.tar.gz
```

It exchanges only repository-scoped anonymous Bearer tokens with GHCR or
Docker Hub and requires the registry's `Docker-Content-Digest` to equal every
signed reference. `cockpit/operations/publish-personal-offer.sh` runs both
verifiers before opening SSH or changing production Home configuration.

Run the complete offline acceptance with:

```bash
uv run --frozen python deployment/tests/selftest_release_host.py
uv run --frozen python deployment/tests/selftest_public_oci.py
```

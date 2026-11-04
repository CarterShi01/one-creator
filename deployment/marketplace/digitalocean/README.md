# DigitalOcean Marketplace image

Status: **build candidate, not published**. This directory is an executable
image contract; it is not evidence of a completed Packer build, a Marketplace
listing, or a live Droplet acceptance run.

## Product boundary

The image is a thin host appliance around the same ContextOctopus Personal
release used by local and existing-server installations. It contains:

- exact Docker Engine, Caddy and host-only Python dependencies;
- a checksum-bound launcher whose embedded installer image is immutable;
- a signed, digest-pinned Personal release acquired through that launcher;
- the 12-file host-only first-login import graph;
- hardened Caddy and Certbot units; and
- one interactive root SSH hook which resumes until setup is durably ready.

It contains no Account, Instance identity, owner binding, model credential,
Agent credential, work data, certificate, or reusable DigitalOcean token.
The provider token is a sensitive Packer build variable and is never passed to
a guest provisioner. Hermes, Prefect and Omnigent Server are not host packages.

## First-use sequence

1. DigitalOcean creates a Droplet from the approved snapshot and regenerates
   machine identity and SSH host keys.
2. The owner opens an interactive root SSH session. `/etc/profile.d` invokes
   the fixed first-login wrapper; non-interactive sessions and non-root users do
   not trigger it.
3. A non-blocking host lock permits one setup session. Reconnecting resumes the
   same owner-private phase receipts.
4. Certbot obtains a short-lived certificate for the Droplet's public IP on
   port 80. Root copies only the certificate and key into a `root:caddy` `0750`
   directory with `0640` files.
5. The existing installer prompts for the model credential in the terminal,
   starts the loopback-only Personal release, and persists that credential only
   in the private Instance.
6. Caddy runs as `caddy`, binds only public 443, and exposes its admin API only
   through `/run/contextoctopus-caddy/admin.sock`. A public CA-verified health
   observation must match the prepared leaf certificate.
7. Existing Account pairing and `finish-setup` complete the sole WorkOS owner
   handoff. The official Home receives neither the model key nor work data.

The twice-daily Certbot timer runs as root because standalone HTTP validation
and private-key handling require it. Its deploy hook validates the new IP leaf,
atomically replaces the least-privilege Caddy copy, and reloads Caddy through
the private Unix admin socket.

## Reproducible inputs

`image-contract.json` pins Ubuntu, Packer, the DigitalOcean plugin, Docker,
Caddy, the hashed Python lock, the official DigitalOcean image validator and
the reference source revisions. `host_bundle.py` builds a deterministic archive
from an exact allowlist and refuses symlinks, extra members, unsafe metadata,
hash changes, revision mismatch or archive tampering.

The Packer build additionally requires three artifacts from the same reviewed
master release candidate:

- `contextoctopus-host.tar.gz`, built for the exact Git revision;
- the checksum-bound `contextoctopus-installer-<version>`; and
- the signed `contextoctopus-personal-<version>.tar.gz` release.

The installer artifact performs signed release acquisition inside its
digest-pinned runtime during image construction. The image script does not
directly unpack or bypass the release verifier.

Example preparation, after the release workflow artifacts are available:

```bash
revision="$(git rev-parse HEAD)"
mkdir -p dist/marketplace
uv run python deployment/marketplace/digitalocean/host_bundle.py build \
  --source-root "$PWD" \
  --source-revision "$revision" \
  --destination "$PWD/dist/marketplace/contextoctopus-host.tar.gz"

deployment/marketplace/digitalocean/scripts/verify-packer-template.sh
```

Then run `packer build` with the required paths, SHA-256 values,
`source_revision`, `image_version`, `official_home`, and a locally supplied
`DIGITALOCEAN_API_TOKEN`. The token authorizes the disposable build Droplet and
snapshot only; it is not a product runtime credential. Do not build from a
dirty tree or mix artifacts from different workflow runs.

The master-only release workflow exposes the same operation as the opt-in
`build_marketplace_snapshot` dispatch input. Its default is `false`. When an
operator deliberately enables it, the workflow requires the
`DIGITALOCEAN_API_TOKEN` repository secret and the explicit
`CONTEXTOCTOPUS_CREATE_BILLABLE_SNAPSHOT=YES` guard, builds the host bundle from
that exact clean GitHub SHA, and consumes the launcher and signed release made
earlier in the same job. It retains only the snapshot manifest; it does not
submit or update a Vendor Portal listing.

## Gates

Offline verification:

```bash
uv run --frozen python -W error \
  deployment/marketplace/digitalocean/verify_contract.py
deployment/marketplace/digitalocean/scripts/verify-packer-template.sh
uv run --frozen python -W error \
  deployment/tests/selftest_digitalocean_first_login.py
```

The cleanup script refuses to run unless the disposable Packer marker is set.
It removes build authorization, logs, cloud instance state, SSH identity and
machine identity. The final image verifier checks exact packages and file
modes, service state, firewall policy, absence of private Instance state, and
then downloads and checksum-verifies DigitalOcean's pinned official image
validator before running it.

`personal-ingress` must remain blocked until all live gates in
`image-contract.json` pass: real Packer snapshot, fresh Droplet first login,
certificate renewal/reload, reboot, backup/restore, and Vendor Portal approval.

## Primary sources

- [DigitalOcean Marketplace partner image tools](https://github.com/digitalocean/marketplace-partners)
- [DigitalOcean maintained 1-Click images](https://github.com/digitalocean/droplet-1-clicks)
- [DigitalOcean Marketplace image requirements](https://github.com/digitalocean/marketplace-partners#supported-operating-systems)
- [DigitalOcean Packer plugin](https://github.com/digitalocean/packer-plugin-digitalocean)
- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Caddy installation](https://caddyserver.com/docs/install)
- [Caddy private Unix admin endpoint](https://caddyserver.com/docs/caddyfile/options#admin)

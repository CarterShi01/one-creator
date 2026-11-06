# ContextOctopus DigitalOcean first-boot decision

> ⚠️ **历史调研档**：本文记录 2026-11-04 的云市场首启决策快照，不是现行部署手册或生产验收。

Date: 2026-11-04

Language: English is authoritative

Status: approved implementation direction; publication remains blocked

## Decision in one sentence

The first recommended-cloud release uses DigitalOcean's provider-hosted
checkout followed by one automatic SSH first-login wizard; it does not expose a
temporary public form for model credentials and it does not ask ContextOctopus
Home to hold a cloud API token.

## Why this is the smallest safe user flow

The current DigitalOcean WordPress 1-Click follows the same familiar path:
create the Droplet with an SSH key, connect once over SSH, let the setup wizard
finish configuration and HTTPS, then use the application in a browser. Its
public documentation explicitly describes automatic first-login setup and
public HTTPS on the Droplet IP. This is a stronger product precedent than an
untrusted HTTP setup page or a novel cloud-account integration.

DigitalOcean user data runs as root during first boot, is visible in
cloud-init logs, and cannot be changed after Droplet creation. It is therefore
suitable only for fixed, secret-free preparation. DigitalOcean's link-local
metadata endpoint can provide the Droplet's public IPv4 address without giving
ContextOctopus a provider token.

Let's Encrypt made short-lived IP-address certificates generally available in
2026. Certbot 5.4+ documents a non-interactive `--ip-address` flow using the
`shortlived` profile; certificates last about six days and therefore require an
automatic renewal and reload path. The first Marketplace image must implement
and prove that renewal instead of treating initial issuance as complete HTTPS.

Primary sources:

- [DigitalOcean WordPress 1-Click first-login flow](https://docs.digitalocean.com/products/marketplace/catalog/wordpress/)
- [DigitalOcean user-data behavior](https://docs.digitalocean.com/products/droplets/how-to/provide-user-data/)
- [DigitalOcean metadata API](https://docs.digitalocean.com/products/droplets/how-to/access-metadata/)
- [Let's Encrypt IP certificates with Certbot](https://letsencrypt.org/2026/03/11/shorter-certs-certbot/)

## The user journey

```text
Home: Create a cloud instance
  -> DigitalOcean login, region, supported size, SSH key, host price
  -> create the user-owned Droplet
  -> DigitalOcean shows its public IP and SSH command
  -> first SSH login automatically starts ContextOctopus setup
  -> enter model endpoint, model, dimension and hidden API key
  -> setup obtains trusted HTTPS for the Droplet IP
  -> setup installs the same signed Personal release
  -> setup prints the Home claim URL
  -> one WorkOS login and claim confirmation
  -> private Cockpit opens at https://<droplet-ip>/cockpit
```

The user makes no deployment-architecture choice after selecting the cloud
placement. SSH is a one-time secure setup transport, not a permanent product
UI. The resulting Cockpit and lifecycle are identical to the other two
placements.

## Custody and authority

- DigitalOcean owns host checkout, host billing and the Droplet account.
- The Marketplace image owns Docker, the fixed launcher, TLS tooling and the
  first-login wrapper. It contains no Account, Instance ID, model key, Agent
  token or work data.
- Deployment owns release verification, runtime installation, lifecycle and
  one managed-ingress receipt.
- Official Home receives only the user-authorized Instance claim and product
  metadata. It never receives model credentials or a reusable DigitalOcean
  credential.
- Distribution starts only after the Instance is Ready and connects the
  user's selected external Agent.

## One public edge, not a sixth product service

The signed Personal Compose remains the same five services and exposes only
`127.0.0.1:8787`. The Marketplace host reserves public 80 for Certbot's
standalone certificate validation; Caddy owns public 443 and proxies to that
loopback edge. This preserves one public product entry and avoids making
DigitalOcean, Certbot or Caddy part of the portable Product runtime.

The earlier executor expectation that `recommended-cloud` must publish 443
from Compose has now been removed. A raw occupied port is not evidence that the
correct ingress exists. Installation is allowed only when a mode-0600
managed-ingress receipt proves all of the following:

- provider and target are DigitalOcean/recommended-cloud;
- the global public IPv4 came from the exact link-local metadata endpoint with
  redirects and proxies disabled;
- the prepared leaf covers that exact IP, is not self-signed and has the
  required short validity window;
- Caddy's reviewed configuration digest proxies only to
  `127.0.0.1:8787`;
- after runtime start, a direct system-CA/hostname-verified HTTPS probe reaches
  the expected health response and binds the live peer to the prepared leaf;
- a renewal timer plus reload hook is enabled and has a successful dry-run or
  staging observation.

The receipt is local operational evidence, not a new product entity and not an
authorization credential.

## First-login state machine

The wrapper is restart-safe and records only these states:

1. `prepared`: Docker, launcher, release and fixed TLS tools match the image
   contract.
2. `ingress_prepared`: the IP certificate, Caddy config and renewal timer are
   valid while public 80/443 remain free for the controlled start sequence.
3. `runtime_ready`: the signed Personal release is healthy on loopback; Caddy
   is started and the CA-verified public probe produces the ready receipt.
4. `claim_pending`: the Instance is registered and the secret-free Home claim
   URL is shown.
5. `ready`: Home claim, signed activation and private Owner provisioning have
   completed.

Failure never erases the Instance root. Rerunning the first-login command
resumes from observed state. Logs may contain step names, public IP, release
identity and redacted failure reasons; they must never contain the model key,
claim secret, activation lease, Account assertion or generated service keys.

## Implementation slices and acceptance

1. **Managed ingress contract — implemented.** Strict metadata retrieval, certificate and
   Caddy configuration validation, the owner-only receipt, and offline tests
   for redirect, proxy, private/reserved IP, wrong certificate, wrong upstream,
   stale renewal and symlink failures.
2. **Portable runtime correction — implemented.** Personal Compose is
   loopback-only on every placement. Cloud doctor requires a fresh owner-private
   receipt and executor binds its canonical digest before installing; a public
   Compose port, stale receipt, changed doctor observation or receipt on another
   placement fails closed.
3. **First-login wrapper — algorithm implemented.** The host wrapper reuses the
   existing hidden-terminal onboarding, installer, pairing and `finish-setup`;
   it does not copy those rules into shell. Install creates or resumes the Home
   claim but defers the human handoff until Caddy starts and the public edge is
   certificate-bound. Owner-private phase receipts, an Instance-owned
   first-boot completion receipt, pairing-failure recovery and completed-run
   replay have offline tests. The image candidate now packages the fixed
   interactive root SSH hook, host lock and renewal adapter.
4. **Marketplace image contract — offline candidate implemented.** Ubuntu
   24.04, Packer, Docker, Caddy, Certbot, the digest-bound installer, signed
   release, host-only bundle and systemd units are pinned. Cleanup removes
   build credentials, machine identity and caches; a final gate runs the
   checksum-pinned official DigitalOcean image validator. No snapshot has yet
   been created from this contract.
5. **Real provider gate.** On a disposable amd64 Droplet, prove first login,
   public IP certificate issuance, renewal/reload, install, claim, Cockpit,
   reconnect, reboot, backup, isolated restore and update. Repeat portable
   runtime checks on arm64 separately even if the first Marketplace offer is
   amd64-only.

The Home cloud action remains unavailable until all five slices pass and the
Marketplace listing is published. Local and existing-server installation can
be released independently once their shared publication gates pass.

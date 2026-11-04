# ContextOctopus DigitalOcean managed-ingress contract evidence

Date: 2026-11-04

Language: English is authoritative

Scope: offline provider ingress contract and direct HTTPS observation. This is
not evidence of a published Marketplace image or a live DigitalOcean Droplet.

## Implemented boundary

`deployment/providers/digitalocean_ingress.py` implements two honest phases:

- `prepared` binds one globally routable IPv4, a six-day-class IP SAN leaf
  certificate, the exact reviewed Caddy bytes, renewal-timer state and the
  fixed `127.0.0.1:8787` upstream;
- `ready` performs a direct `/healthz` request with Python's system trust store
  and hostname verification, follows no redirect, bounds the response and
  requires the live peer certificate fingerprint to equal the prepared leaf.

Metadata retrieval accepts only DigitalOcean's fixed link-local public IPv4
URL, disables ambient proxies and redirects, uses a three-second timeout and
bounds the ASCII response to 64 bytes. The module returns a read-only Certbot
5.4+ short-lived certificate plan; it does not install packages, alter a
firewall, start Caddy or call a cloud API.

## Executed evidence

`deployment/tests/selftest_digitalocean_ingress.py` passed with warnings treated
as errors. It proves:

- exact metadata URL/method/timeout and response closure;
- private IPv4, redirect and oversized-response rejection;
- a single fixed Caddy upstream and explicit certificate paths;
- exact IP SAN, non-self-signed issuer, validity window and renewal evidence;
- malicious upstream, wrong IP certificate and inactive renewal rejection;
- system-CA/hostname-verification configuration on the public probe; and
- response closure plus wrong live peer fingerprint rejection.

Focused Ruff and Pyright checks, the full Deployment selftest and the Personal
image contract also passed. The fixed master release workflow now runs this
provider contract test before building release images.

The portable-runtime integration subsequently added the owner-only receipt
file boundary and a 30-minute freshness window. Recommended-cloud doctor emits
the canonical receipt digest; executor requires the same digest and persists
the evidence in the install receipt. Doctor requires both standalone
certificate-validation port 80 and Caddy HTTPS port 443 free before runtime
install. A real executor test installs the same loopback-only release under the
cloud target, while public Compose 443, occupied certificate-validation port,
a missing receipt, stale input, wrong placement and changed peer evidence fail.

## Remaining gate

`personal-ingress` remains correctly blocked. The next implementation slices
must package the offline-verified first-login algorithm and pinned Caddy/Certbot
inputs as the Marketplace SSH/systemd service, then perform certificate
issuance, renewal/reload, reboot and end-to-end claim testing on a disposable
Droplet.

The product decision and primary sources are recorded in
[`contextoctopus-digitalocean-first-boot-2026-11-04.md`](../research/contextoctopus-digitalocean-first-boot-2026-11-04.md).

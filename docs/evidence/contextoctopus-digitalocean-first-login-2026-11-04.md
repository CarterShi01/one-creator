# ContextOctopus DigitalOcean first-login evidence

Date: 2026-11-04

Language: English is authoritative

Scope: offline dedicated-host first-login orchestration. This is not evidence
of a published Marketplace image or a live DigitalOcean Droplet.

## Implemented flow

`deployment/providers/digitalocean_first_login.py` composes existing product
boundaries in this order:

1. discover the exact DigitalOcean public IPv4 and issue the reviewed
   short-lived IP certificate while public Caddy remains stopped;
2. validate the fixed Caddy bytes, install the fixed renewal reload hook,
   enable the Certbot timer and create a fresh owner-only ingress receipt;
3. invoke the checksum-bound installer with the prepared signed release,
   hidden terminal model onboarding and `--defer-finish-setup`;
4. require the installed Personal runtime to be healthy on loopback, start the
   image-owned Caddy unit and bind a public system-CA-verified health probe to
   the prepared certificate;
5. reuse an existing claim or invoke the existing `pair` command, then run the
   existing `finish-setup` Owner handoff; and
6. persist secret-free owner-private phase receipts. A completed run returns
   immediately when the same SSH first-login command is invoked again.

No model key, claim secret, activation token or local service credential is
accepted on argv or persisted in the host phase receipts. `finish-setup` also
persists an Instance-owned non-secret completion receipt before it returns the
WorkOS login result, so the host wrapper and normal CLI share the same durable
completion boundary.

## Executed evidence

`deployment/tests/selftest_digitalocean_first_login.py` proves:

- the plan is read-only and declares hidden local model-key transport;
- Certbot is fixed to standalone HTTP-01 port 80, the exact Caddy config and
  renewal hook bytes are written with reviewed modes, and the renewal timer is
  observed active;
- the managed-ingress receipt is owner-only;
- certificate and private-key copies are atomic `0640 root:caddy` files rather
  than a reason to run the public edge as root;
- the Certbot deploy hook validates the renewed leaf, replaces those copies and
  reloads Caddy through its private Unix admin endpoint;
- an install that returns the documented `installed=true, pairing failed`
  condition is recognized through actual runtime status and resumes with the
  existing `pair` command;
- public Caddy and certificate-bound health are ready before `finish-setup`;
- phase receipts contain no model key or claim secret; and
- replay after the durable `ready` phase performs no host command or ingress
  mutation; and
- a concurrent SSH setup session fails safely on the non-blocking host lock.

The main Deployment selftest separately proves that interactive recommended
cloud install can defer `finish-setup`, and that the Instance completion
receipt prevents repeated Home polling or Owner provisioning. The release
workflow now runs both provider selftests before building any Personal image.

## Remaining publication gate

`personal-ingress` remains blocked. The pinned Ubuntu 24.04 Packer contract,
exact Caddy/Certbot units, SSH first-login hook, host-only bundle, cleanup and
official image-check gate are now implemented in
`deployment/marketplace/digitalocean/` and recorded in the companion
Marketplace image evidence. No billable image build has run. A disposable
Droplet must still prove issuance, renewal/reload, process interruption,
reboot, claim, login, backup, isolated restore and update before publication.

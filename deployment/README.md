# ContextOctopus Deployment

This directory owns the lifecycle of one user-controlled ContextOctopus server
instance. It is deliberately separate from:

- `distribution/`, which connects an Agent/Hand after an instance is ready;
- `ops/`, which converges this repository's maintainer-operated environments.

The three supported placements are entry paths to the same Personal profile,
not separate editions:

Linux server users enter through the website's one-command bootstrap. The
bootstrap downloads and verifies the fixed launcher before execution, restores
interactive SSH input through `/dev/tty`, and keeps the verified launcher in the
user-private installer cache. It reuses `existing-server`, never installs a
Linux desktop, Docker or an Agent, and does not edit the user's HTTPS edge.

`connection --target existing-server` reads the installed canonical HTTPS origin
and validates readiness/first-Owner evidence before presenting a non-secret
Windows/Mac connection card. `--json` emits `contextoctopus.viewer-connection/1`.
The desktop needs only that origin and a private browser login, not an Agent
token, Docker or WSL. Interrupted Owner setup resumes with `finish-setup`.
Website publication and the independently gated cloud entry are covered in the
[Linux center runbook](../docs/runbooks/oc-linux-center-publication.md).

```bash
python3 deployment/contextoctopus.py plan --target local
python3 deployment/contextoctopus.py plan --target recommended-cloud
python3 deployment/contextoctopus.py plan --target existing-server

python3 deployment/contextoctopus.py acquire-release \
  --release-url https://oc.enjoyapier.cloud/releases/personal/1.2.3/contextoctopus-personal-1.2.3.tar.gz \
  --release-destination /absolute/private/cache/personal-release
# Offline uses --release-archive instead. Acquisition is dry unless --apply.
# Network acquisition accepts only the reviewed fallback prefix or future
# dedicated release host; private mirrors export a signed archive and use the
# same offline verification path.
python3 deployment/contextoctopus.py doctor --target local
python3 deployment/contextoctopus.py doctor --target local \
  --release-dir /absolute/path/to/acquired-release
python3 deployment/contextoctopus.py install --target local \
  --release-dir /absolute/path/to/release --config /absolute/path/to/private-config.json
# The command above is plan-only. Add --apply only after reviewing it.
# Without --config/--model-config, an interactive local install opens one
# loopback-only Connect model page. Use --terminal-setup to keep it in the
# terminal; unattended installs use an owner-only --model-config file.
python3 deployment/contextoctopus.py update \
  --instance-root /srv/contextoctopus \
  --release-dir /absolute/path/to/release \
  --backup-evidence /srv/contextoctopus/state/receipts/backup-<operation>.json
# Update is also plan-only unless --apply is explicit.
python3 deployment/contextoctopus.py rollback \
  --instance-root /srv/contextoctopus
# Rollback is plan-only unless --apply is explicit.
python3 deployment/contextoctopus.py backup \
  --instance-root /srv/contextoctopus \
  --recovery-config /absolute/path/to/recovery-config.json
# Backup is plan-only unless --apply is explicit. Personal apply stops and
# proves all five services clean before capture, then resumes them afterward.
python3 deployment/contextoctopus.py restore \
  --instance-root /srv/contextoctopus \
  --recovery-config /absolute/path/to/recovery-config.json \
  --backup-evidence /srv/contextoctopus/state/receipts/backup-<operation>.json
# Restore is plan-only unless --apply is explicit.
python3 deployment/contextoctopus.py restore-cutover \
  --instance-root /srv/contextoctopus \
  --restore-operation <restore-operation-id>
# Review this plan first. Apply requires both --apply and the same operation ID:
python3 deployment/contextoctopus.py restore-cutover \
  --instance-root /srv/contextoctopus \
  --restore-operation <restore-operation-id> \
  --confirm-operation <restore-operation-id> --apply
python3 deployment/contextoctopus.py doctor --target existing-server \
  --instance-root /srv/contextoctopus --json
python3 deployment/contextoctopus.py status --instance-root /srv/contextoctopus --json
python3 deployment/contextoctopus.py connection --target existing-server \
  --instance-root /srv/contextoctopus
python3 deployment/contextoctopus.py owner-identity \
  --target existing-server --instance-root /srv/contextoctopus \
  --endpoint https://octopus.example.com \
  --owner-id founder --owner-email founder@example.com --owner-name Founder
# owner-identity is plan-only unless --apply is explicit.
python3 deployment/contextoctopus.py pair \
  --instance-root /srv/contextoctopus \
  --official-home https://oc.example.com \
  --cockpit-url https://octopus.example.com/cockpit \
  --instance-name "My private brain" --apply
# Open the returned /console#claim=... URL, sign in, and select Claim as Owner.
python3 deployment/contextoctopus.py finish-setup \
  --instance-root /srv/contextoctopus --apply
# This one command opens (or prints) the claim review, waits for acceptance,
# refreshes activation, provisions the private Owner, and opens the normal
# WorkOS login. Use --no-open-browser on a headless server and open the printed
# URL on your own device. Interactive install runs this same step automatically.
python3 deployment/contextoctopus.py diagnostics \
  --instance-root /srv/contextoctopus --json
python3 deployment/contextoctopus.py handoff \
  --instance-root /srv/contextoctopus --endpoint https://octopus.example.com

python3 deployment/contextoctopus.py inspect-release \
  --release-dir /absolute/path/to/release

python3 deployment/contextoctopus.py cloud-plan --provider digitalocean
python3 deployment/contextoctopus.py ingress-plan --target existing-server \
  --hostname octopus.example.com
```

`plan` is declarative and `doctor` is read-only. Without `--release-dir`, doctor
reports host readiness separately from the expected `not-supplied` release
gate. With a release directory, it validates the closed manifest and fixed
ContextOctopus release key, distinguishing an invalid/untrusted package from a trusted
install candidate. The JSON forms are stable
machine interfaces; the default form is for a human at a terminal. A doctor
report separates `host_ready` from `install_ready`, so a suitable machine can
be distinguished from a publishable product release.
Placement plans say `not-supplied` / `release-input-required`; they are not a
claim that an already published release does not exist. The website's public
file/OCI gates and a supplied release's signature determine actual availability.

`acquire-release` is the shared online/offline trust boundary used before
`install`. It accepts exactly one credential-free HTTPS URL or one bounded
local archive, an absent destination under a private parent and the trusted
ContextOctopus public key embedded in the installer. The default command only
prints the plan. `--apply`
downloads if needed, manually extracts into private staging, verifies the
closed manifest, every byte digest and the OC-owned Ed25519 signature, then
atomically commits the destination. It never treats TLS or a caller-provided
checksum as release provenance. Signature verification is offline and has no
GitHub, CI, account or external transparency-service dependency.

`install` is also dry by default. It accepts only a local release directory and
private config, verifies the pinned OC release key, runs the same doctor and
prints the lifecycle plan. `--apply` is required before it may initialize the
instance or call Compose. The public download/URL wrapper remains gated on the
first published Personal release; this command does not make the operator core
stack installable. On apply, the validated secret-bearing input is preserved as
owner-only `config/instance.json`; generated `runtime.env` is not treated as the
configuration authority. Its Compose dotenv encoding escapes backslash, double
quote and dollar explicitly, so model keys and paths are not silently changed
by interpolation.

`update` has the same dry-first contract. It loads backup evidence only from an
owner-only regular file, rejects duplicate keys, and binds that evidence to the
installed instance and current release before planning. `--apply` can execute a
same-data-format update. A data-format change remains blocked before downtime
until the Personal runtime ships its compiled trusted migration adapter. Every
target release must first validate the canonical private config against its own
schema, before Compose pull or service downtime.

`rollback` is a separate dry-first action for an operator-requested return to
the staged `previous` release. It re-verifies that release's fixed signing
identity, requires the exact same data-format version, validates canonical
config and Compose before downtime, then starts and probes the previous release
before swapping pointers. If it fails, it restarts and probes the current
release and leaves pointers unchanged. It never claims to restore data; a
data-format change must use verified isolated restore instead.

`backup` exposes the current release's exact owner plan and validates the
owner-only recovery config plus the fixed recovery recipes. For the closed
five-service Personal release, `--apply` invokes the compiled Compose adapter:
it verifies the exact service set, requires every stopped container to report
ExitCode 0 before capture, and restores all services through `up --wait` even
after a failed capture. Other runtime shapes remain gated; the CLI never turns
a checkbox into source-stopped evidence. `restore` accepts only the resulting
instance-and-release-bound evidence. It is dry-first and `--apply` can restore
each owner into a new private isolated directory through fixed trusted argv.
For the exact five-service Personal release, it then starts restored
OpenViking, Kanboard and OC App services on an operation-owned network with no
published ports and exercises Account, Project, Work, Experts and content
reads. A green receipt permits—but never performs—one separately confirmed
`restore-cutover`. That action retains the original three data roots, rebinds
OpenViking at the live endpoint, restarts all five services and repeats the
same probes. Any failure restores the original roots and credential and must
re-probe the original runtime before reporting an automatic rollback.

`handoff` is available only for a ready, identity-matching instance. It emits
the existing OC Client `connect` argv and an endpoint, never a shell string,
device code or credential. Local instances require loopback HTTP; remote
instances require HTTPS. Its receipt says Deployment is complete and
Distribution is still the next owner, so connecting an Agent cannot be
misreported as part of the server install.

`owner-identity` reuses Account's existing first-owner identity protocol;
Deployment does not create another user store or identity type. The dry run
proves that the instance is ready and that the browser origin is loopback for a
local instance or HTTPS for a remote instance. `--apply` runs one fixed command
in the signed `oc-app` image, preauthorizes the Owner email, and returns the
same WorkOS login entry used by every human. No local password or bootstrap
secret is created. Account accepts the operation only while the authority has
no users and permanently closes it after the first Owner is established.

`pair` starts only after the Instance is ready. It creates an owner-only local
Ed25519 identity, proves possession to official Home, and stores the one-time
exchange secret only in mode-0600 Instance config. The returned browser URL
puts the human code in a URL fragment, so it is not sent in the HTTP request or
WorkOS return route. Home stores only keyed/digested forms of the short code,
nonce, and claim secret. `claim-status` uses a new signed nonce on every poll;
replay, another key, a second Account, expiry, or an already linked Instance
fails closed. Once accepted it durably writes the non-secret binding before
removing the local claim secret and returns the existing `owner-identity`
inputs. The signed registration also binds the public Cockpit URL, so official
Home cannot later hand an identity to a substituted origin. Remote Cockpits
must use credential-free HTTPS; only loopback may use HTTP. These
commands do not copy Project, Work, Expert, or Agent data into official Home.

`finish-setup` is the normal user path after an interrupted or non-interactive
install. Its dry run returns only the restart-safe claim review. `--apply`
opens the fragment URL when a local browser is available, otherwise leaves the
same URL visible for another device; it then uses Home's bounded retry interval
until acceptance, refreshes the signed activation, invokes the existing
first-Owner Account protocol, and opens the single WorkOS login URL. The
lower-level `claim-status`, `activation-refresh`, and `owner-identity` commands
remain operator diagnostics, not extra user decisions. Timeout is bounded and
re-running resumes from the persisted non-secret Instance binding.

`activation-refresh` proves possession again with a fresh signed nonce, checks
the official response and activation signature locally, then atomically writes
mode-0600 `config/activation-cache.json`. The private OC App reads that cache;
business requests do not call official Home. A valid lease remains usable
during its bounded offline grace window. Missing, tampered, or expired evidence
falls back to Free rather than stopping read, export, backup, restore,
diagnostics, update, or the private Instance itself.

`diagnostics` produces a bounded support artifact from owned state. It includes
release pointers, redacted Compose/probe status, disk headroom, configuration
file safety and allow-listed lifecycle receipt fields. It never reads log
bodies, configuration values or receipt extensions. The output is marked safe
to share only after the user reviews it; no diagnostic upload is automatic.

`ingress-plan` is review-only glue for an existing server. It emits Nginx and
Caddy snippets that proxy the single loopback product edge, plus a TLS/DNS
checklist. It never edits or reloads the user's edge, changes a firewall, or
publishes the internal OC App/MCP port.

`inspect-release` verifies the closed manifest shape, local artifact digests,
official-registry digest-pinned images, local-only health probes and declared
complete owner recovery. It then verifies `release.json` against
`release.signature.json` and the pinned ContextOctopus Ed25519 public key. A
missing signature or wrong key is non-success; matching hashes without a
trusted signature do not establish release provenance.
The portable structural contract lives at
`deployment/schemas/release.schema.json`; the Python loader additionally
enforces duplicate-key rejection, safe real files, size limits, byte digests,
product-loopback-only `8787` probe URLs without query/fragment, and cross-field
recovery rules that JSON Schema alone does not prove. A signed release still
cannot turn readiness checks into requests to another host-local service.
Image, probe and recovery-owner counts are bounded before pull or probe work is
planned.
Before Compose receives the file, the loader also rejects `include`,
`extends`, `env_file`, `label_file` and service/top-level config or secret file
inputs. Rendered-model validation remains a second gate, so Compose cannot read
an unsigned host path before the policy sees it.
The schema and Python gate share the exact loopback probe and UTC timestamp
shape; schema-only consumers therefore cannot accept a package that this
installer rejects on those portable fields.

`deployment/acquire.py` is the shared offline/download-package boundary for
future installers. It manually extracts a bounded archive into a private
staging directory, rejects traversal, links/devices, duplicates, undeclared
files and expansion limits, validates every manifest digest, then verifies the
fixed ContextOctopus release key. Only a fully trusted release is atomically committed
to its absent destination. HTTPS or an archive checksum alone is not release
provenance. Its URL layer accepts only credential-free public HTTPS without a
query/fragment, rejects localhost, `.local` and non-public IP literals,
revalidates the final redirect URL, bounds both declared and actual bytes, and
stores the response only in a 0600 temporary file before entering the same
archive trust gate. A private mirror uses the explicit offline archive path
instead of silently turning the root installer into a host-local HTTP client.

Backup and restore do not introduce a second archive format. A Personal release
names the three trusted business-data owners `oc-owned`, `kanboard-owned`, and
`openviking-content`; `deployment/recovery.py` maps those IDs to the existing
`ops/recovery/` recipes with fixed argv. `kanboard-owned` covers the Work SQLite
authority and uploaded attachment tree, rather than silently treating Kanboard
as disposable provider state. An update backup keeps all selected writers
stopped through the capture window and then performs a
retrieval, decryption and owner verification pass. The current engine records
per-owner capture times and intentionally does not claim an atomic cross-owner
checkpoint. Update planning never accepts a caller-supplied `backup_ok` flag:
the product evidence must bind the current immutable release, the trusted
capture run and one successful `decrypted-owner-verify` receipt for every owner
declared by that release. It also binds the private instance and one backup
operation, so evidence cannot be replayed across two instances on the same
release.

`deployment/backup.py` is the product coordinator, not another archive engine.
Under the instance maintenance lock it requires a trusted, compiled writer
adapter to return exact pause-and-drain evidence, invokes only fixed
`ops/recovery` argv, performs a separate decrypted owner verification for every
release owner, explicitly resumes writers, and only then persists product
evidence. A failed owner check or failed resume never writes the green receipt.
`deployment/personal_maintenance.py` is that adapter for the exact Personal
service set; an unknown service, duplicate/missing container, non-zero exit,
unhealthy resume, or untrusted Docker path fails closed. After the observed
clean stop it uses the same digest-pinned Kanboard image, with a fixed `chown`
entrypoint, to return the provider-owned data bind to the non-root Instance
owner for capture. The upstream entrypoint restores runtime ownership when the
stack resumes. A UI checkbox cannot substitute for this observed drain evidence.
Failed capture, owner verification, pause or resume writes a redacted
`backup-attempt` receipt with `update_evidence: false`; this both prevents a
blind operation-ID replay and keeps failure evidence from unlocking update.

`deployment/restore.py` consumes that exact instance-bound backup evidence and
invokes one fixed trusted restore per owner. Every target is absent and lives
under a new private `backups/restores/<operation>` directory. Partial results
are retained and recorded, but never become green. Non-Personal release shapes
remain `business_probes: not-run` and cannot cut over. The exact Personal shape
uses `deployment/personal_restore.py` and
`deployment/restore_business_probe.py`; only a validated redacted receipt sets
`business_probes: passed` and `cutover_allowed: true`. It still does not touch
live data. `deployment/restore_cutover.py` requires the restore operation ID as
the explicit confirmation, swaps only the three declared roots, preserves the
originals below the operation evidence tree, writes a separate receipt, and
automatically restores and probes the original runtime on every post-move
failure.

`deployment/instance.py` owns the on-disk instance boundary. Initialization is
explicit, idempotent for the same instance ID and target, mode `0700`, and
fails closed around unknown files or symlinks. Release directories are
immutable inputs; only `current` and `previous` relative pointers move. A code
rollback may swap those pointers only after the lifecycle decision has proved
that the data format did not change. Because the two filesystem pointers cannot
be renamed as one syscall, a failed `current` rename compensates the already
changed `previous` pointer before reporting failure; injected-failure coverage
proves the old pair is retained instead of silently losing the rollback slot.

`deployment/executor.py` is the guarded first-install engine used by the future
public installer. Before Compose starts, it requires the exact trusted signing
identity, validates private config mode/schema, stages the verified bytes,
renders Compose to JSON, and rejects build contexts, container names, devices,
privileged/host namespaces, unowned storage, external networks, unpinned images
or target-inappropriate public ports. It only runs `config`, `pull`, `up` and a
scoped `down` on failed startup; it never invokes a shell, arbitrary release
hook, global prune or build. The public URL/download wrapper remains gated until
a real Personal runtime passes this engine end to end; the local signed-release
CLI already uses this executor for release and CI validation.

All lifecycle Docker calls intentionally ignore ambient `DOCKER_HOST` and
`DOCKER_CONTEXT`. They may use the local user's Docker credential/config
directory, but a doctor run against this host cannot silently turn into an
install, rollback or owner command against a remote daemon selected by an
environment variable.

The portable rendered model must expose exactly one loopback product edge on
`8787` for every placement. OC App/MCP remains internal to the Compose network,
and any Compose-published public port or internal `8932` port is rejected. On
recommended-cloud, the Marketplace host's separately verified ingress uses
public 80 for standalone certificate validation while Caddy owns public 443
and proxies only to the loopback edge. Doctor requires both ports free before
preparation and install. Doctor and installer then require the same fresh,
owner-private managed-ingress receipt; occupied ports or a caller-supplied
boolean are never treated as ingress evidence.

`deployment/providers/digitalocean_first_login.py` is the dedicated-host
first-login algorithm. It reuses the same installer and Account flow instead
of adding cloud-specific onboarding: model credentials travel only through the
hidden terminal prompt, install defers the human handoff until Caddy is serving
the verified public edge, then the wrapper resumes pairing and `finish-setup`.
Owner-private phase receipts make rerunning the same SSH command safe, while
`finish-setup` now persists its own non-secret completion receipt before
returning the WorkOS login URL. The algorithm and interruption paths are in
release CI. `deployment/marketplace/digitalocean/` now pins and offline-verifies
the Packer image, host-only source bundle, Docker/Caddy/Certbot packages,
hardened systemd units, interactive SSH hook, disposable-build cleanup and
official DigitalOcean image check. A real snapshot and fresh-Droplet issuance,
renewal, reboot, recovery and Vendor Portal review remain publication gates.

`deployment/update.py` uses the same closed Compose policy under a single
instance maintenance lock. It stops the current release only after target
validation and pull. Same-format startup/probe failure restarts the previous
release; after a trusted in-process data migration has been attempted, failure
leaves services stopped and writes `restore-required` evidence. A release can
never supply a shell command or migration hook. Until a compiled, trusted
Personal migration adapter exists, data-format-changing updates fail before the
maintenance window begins.

The recommended-cloud path starts with a provider-hosted DigitalOcean
Marketplace checkout. The user pays DigitalOcean directly and ContextOctopus
does not receive a cloud API token. The Marketplace image will contain Docker,
the verified installer, its trusted release verifier and an interactive
first-login wrapper
only—never an instance ID, owner, model key, Agent credential or work data.
Until the candidate image is built, live-accepted and approved,
`deployment/providers/digitalocean.py` defines a
short, secret-free cloud-init preparation bridge. Once the signed installer
declares the exact acquisition interface, the bridge can verify and stage a
Personal release with the real `acquire-release` command. It deliberately does
not call `install`, invent non-existent CLI flags or claim to provide first-run;
those remain blocked until the first-login wrapper is live-accepted and the
Marketplace image is published.

## Current gate

The repository's current root Compose stack is a source-built operator
environment. It contains deployment-specific Tailscale, Windows bridge,
multiple resident Agent and host-path assumptions. It is not a Personal
release. The CLI therefore reports `personal-runtime-not-published` unless an
explicit signed release is supplied; it never treats the operator stack as a
Personal release.

The reviewed minimum is OC App + same-instance Cockpit + Kanboard +
OpenViking, followed by one external Agent through Distribution. Omnigent,
Prefect and enterprise services are deferred optional depth. A supplier-specific
Agent is not a deferred Deployment component: it connects through the public
OC contract from its own package, and a Personal release containing its service
or image is rejected. This keeps Deployment independent of replaceable Agent runtimes.
`deployment/personal-runtime.json` is the machine-validated selection and its
current blockers; it prevents optional core-host topology from drifting back
into the Personal first-run path.

The OC App part of that selection now has a dedicated release boundary in
`deployment/personal/`: a digest-pinned base, hash-locked wheel dependency
closure, content-addressed Contexture source input, reviewed source allowlist,
non-root runtime and a static contract validator. It deliberately contains no
external Agent, Prefect, Omnigent or SkillOpt runtime. This resolves the OC App image
and dependency-lock blockers, but does not make the complete Personal runtime
publishable while the remaining machine-readable gates are present.

The same boundary now includes the five-service Compose and closed user config
schema. First-run creates all private bind sources and service credentials,
then executes reviewed SQL activation, Instance-scoped OpenViking account
provisioning and content binding commands from the pinned OC App image before
the complete stack starts. Users never provide internal service secrets, and
OC App never uses the provider root key as its data credential. The isolated
five-service live drill is executable and green. Interactive local install now
opens a one-shot, loopback-only **Connect model provider** page over the same
validation algorithm. It uses a random path, same-origin cookie and CSRF token,
strict CSP, bounded request body, no request logging, no secret echo and no
cache; it closes after one valid submission. If no browser opens, setup falls
back to the hidden terminal prompt. The headless mode-0600 model file remains
available through `install --model-config --official-home`; model keys never
belong on argv or in official Home. `install --release-url` now consumes the same trusted URL emitted
by Home, verifies it in an ephemeral owner-private acquisition root, and
remains mutually exclusive with `--release-dir`. An applied install registers
the healthy Instance with Home automatically and returns its one-time claim
URL. If registration is temporarily unavailable, the installed private data
and services are retained and the result contains one structured retry action.
For `existing-server`, the same local prompt asks for that machine's public
Cockpit HTTPS origin; unattended runs provide `--private-public-origin`
explicitly. This placement value also remains local and is not a model secret.

The install engine and its dry-first CLI are implemented. The controlled
deployment machine now builds a digest-pinned amd64/arm64 installer runtime
containing the fixed Docker/Compose clients and the embedded OC public release
key, then emits an architecture-neutral launcher. The launcher is bound to that
digest, ignores ambient remote Docker selection, runs read-only without Linux
capabilities and mounts only the local Docker socket plus explicitly requested
paths. It therefore installs without a Git checkout, an external signature
binary or curl-to-shell execution inside the runtime.

The official-host path now has a separate closed publication package and a
standard-library receiver under `deployment/release-host/`. It accepts only a
bounded five-file set through a dedicated OpenSSH forced command, serializes
concurrent writers, atomically creates `/personal/<version>/`, treats identical
retries as success and refuses divergent overwrite. Formal candidates are
built and signed only on the controlled deployment machine. Static publication
requires a separate explicit mutation and a dedicated restricted SSH key.

The historical `0.1.0-rc.1` bytes are not a current install offer because they
use the retired external-registry and CI-signature route.
`deployment/public_oci.py` independently parses a new closed publication and
uses only anonymous reads against the official OC registry; it requires the
installer plus every runtime dependency to return the exact manifest digest.
The controlled release builder and the Home offer publisher both run this
guard, so ambient Docker credentials cannot make a private image look public.
Home continues to emit no install command until this anonymous six-image proof
passes. Marketplace snapshot acceptance gates only the recommended-cloud
placement and does not hold local or existing-server closed. The signed release must
contain pinned OCI image digests, a config schema, data-format version, health
probes and owner recovery compatibility.

See [the canonical instance deployment design](../docs/design/50-delivery/instance-deployment.md)
and [the execution plan](../docs/briefs/contextoctopus-private-deployment-execution-plan.md).
The three user journeys and their present release gate are summarized in the
[private deployment runbook](../docs/runbooks/contextoctopus-private-deployment.md).

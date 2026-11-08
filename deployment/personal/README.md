# Personal release inputs

This directory owns the immutable inputs for the self-hosted Personal profile.
It is a product release boundary, not an operator checkout:

- `oc-app.Dockerfile` builds one non-root OC App image without repository bind
  mounts or optional Agent/orchestrator SDKs;
- `panel.Dockerfile` builds the private API and official-handoff verifier with
  no runtime npm dependency, while `edge.Dockerfile` bundles the Cockpit web
  release and a non-root product edge;
- `compose.yaml` is the product-neutral, same-machine five-service selection:
  edge, Panel, OC App, Kanboard and OpenViking. It exposes only loopback 8787;
  approved remote HTTPS ingress remains a separate release gate;
- `requirements.in` lists exact direct Python dependencies and
  `requirements.lock` closes their transitive hashes;
- `config.schema.json` keeps user input to placement-derived public settings
  and one OpenAI-compatible embedding provider. Instance service credentials
  are generated locally and cannot be supplied by the user;
- `deployment/onboarding.py` reduces that schema to one owner-only local model
  file plus placement. It fetches only Home's public Ed25519 handoff key and
  derives public origins, allowed hosts and cookie policy without sending the
  model key to Home or placing it on argv;
- `deployment/browser_onboarding.py` gives interactive local installs one
  responsive **Connect model provider** page on a random loopback path. Its
  cookie/CSRF/CSP/body/redaction gates feed the exact same validator, close
  after one valid submission, and fall back to the hidden terminal prompt when
  a local browser is unavailable;
- the tracked Contexture source lock and patch are materialized before the
  image build; the Dockerfile accepts only that content-addressed path;
- `deployment/personal_first_run.py` creates the closed bind-source layout,
  stable mode-0600 Instance credentials and rendered OpenViking configuration.
  `deployment/openviking_bootstrap.py` creates or safely rotates one
  Instance-bound OpenViking account and retains only its user key for OC App.
  The installer then runs fixed SQL and content-provider initialization
  commands from the verified OC App image before starting the full stack;
- `deployment/first_boot.py` closes the restart-safe human handoff after that
  stack is ready: it opens or prints the fragment-based Home claim, waits for
  Account acceptance, refreshes the signed Plan activation, preauthorizes the
  verified identity as the private Owner, and returns the one WorkOS login URL.
  It creates no local password and never sends private work or model secrets to
  Home;
- `deployment/personal_maintenance.py` stops that exact five-service set for a
  backup, accepts only clean exit-code-zero observations, and resumes it through
  Compose health before the backup operation can report success;
- `deployment/build_personal_release.py` copies only the reviewed Compose/config
  inputs, requires the exact five digest-pinned images, emits the portable
  manifest and validates it again through the consumer before signing;
- `installer.Dockerfile` packages that same lifecycle client with pinned Docker
  tooling and the ContextOctopus release public key.
  `deployment/build_personal_installer.py` emits a small checksum-bound launcher
  which accepts only the official website registry's digest-pinned installer
  image, rejects ambient remote Docker selection, and mounts only
  the Docker socket plus explicit user paths. Neither artifact needs a source
  checkout on the target machine;
- `deployment/providers/digitalocean_ingress.py` owns the provider-specific,
  secret-free managed-ingress contract: exact link-local IPv4 metadata,
  reviewed IP-TLS Caddy bytes, short-lived certificate/renewal evidence and a
  certificate-bound public health observation;
- `deployment/providers/digitalocean_first_login.py` composes that contract
  with the existing installer, pairing and `finish-setup` commands. Its
  owner-private phase receipts and the Instance-owned first-boot completion
  receipt make interruption/retry executable without persisting model secrets.
  `deployment/marketplace/digitalocean/` packages it in a pinned Packer image
  candidate with hardened services, cleanup and offline validation. It is not
  yet a built, live-accepted or published Marketplace service;
- `.github/workflows/release.yml` performs source verification only and has no
  registry write permission or signing/publishing authority. The controlled
  deployment machine runs `deployment/release-host/build-official-release.sh`:
  it builds amd64/arm64 OC App, Panel, edge and installer images, mirrors the
  provider images into the official website registry, signs with the externally
  held OC Ed25519 key, and retains the publication package. Anonymous
  exact-digest verification of that official registry remains the local and
  existing-server gate; the provider first-boot image remains a separate
  recommended-cloud gate.

Deployment owns installation, update, health, backup, restore and Instance
pairing. Distribution starts only after the Instance is ready and connects an
external Agent. Hermes is not a Personal Deployment service.

Validate the current image inputs from the repository root:

```sh
python3 ops/source_manager.py prepare --id contexture
python3 deployment/personal_image.py
docker build -f deployment/personal/oc-app.Dockerfile \
  --build-arg SOURCE_REVISION="$(git rev-parse HEAD)" \
  -t contextoctopus-personal-oc-app:verify .
```

On an isolated Docker host with the five exact images already present, the
opt-in end-to-end oracle is:

```sh
OC_PERSONAL_COMPOSE_LIVE=1 python3 deployment/tests/live_personal_compose.py
```

It uses a unique Compose project and temporary Instance, an offline
OpenAI-compatible model fixture, one selectable loopback test port, and removes
only its own containers and data. It does not pull images or spend model tokens.

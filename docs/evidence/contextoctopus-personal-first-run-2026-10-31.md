# ContextOctopus Personal first-run acceptance evidence

Date: 2026-10-31

Language: English is authoritative

Scope: the five-service Personal first-run algorithm and its isolated Docker
acceptance. This evidence does not publish the installer, release manifest or
remote HTTPS profile.

## Accepted boundary

The accepted first-run sequence is:

1. create an owner-only Instance layout and stable local bootstrap state;
2. initialize and explicitly activate the empty SQL authority;
3. start the pinned OpenViking service;
4. create an Instance-scoped OpenViking account or rotate its key after a
   retry/unknown outcome;
5. atomically expose only that user key to OC App;
6. establish the fresh content binding;
7. start edge, Panel, OC App, Kanboard and OpenViking and probe the product
   edge.

The root provider key and deterministic account seed remain in mode-0600 local
bootstrap state. They are not user input, runtime data credentials, receipts or
diagnostic output. The model endpoint, model name, model key and dimension are
also local Instance inputs and never cross into official Home.

## Executed evidence

`deployment/tests/selftest_deployment.py` passed with executable coverage for:

- generated-state ownership and schema;
- least-privilege create and retry rotation;
- unsafe provider endpoints and unsafe tmpfs rejection;
- fixed command order and runtime environment replacement;
- secret absence from receipts and canonical user input;
- failed content binding followed by a successful retry.

The follow-on local onboarding oracle also passed for a mode-0600 model input,
public Home key discovery without model material, Ed25519 key-ID verification,
automatic local origin/host/cookie derivation, rejection of remote HTTP and
non-private files, a redacted review result, and the derived-config CLI install
plan. The official request is a bodyless GET and contains no model key. The
applied-install oracle also proves automatic post-health claim registration,
the returned first-boot result, and the absence of a second manual pairing
step in the happy path.

A real Chromium desktop/mobile review subsequently accepted the loopback-only
browser form, native submission, CSRF/origin policy, secret-free success DOM,
keyboard semantics, and zero console errors.

`deployment/tests/live_personal_compose.py` then ran on the isolated
`beijing-idea-factory` Docker host using a unique project, temporary Instance,
the exact pinned Kanboard/OpenViking artifacts already present, release-shaped
OC images, and a network-isolated OpenAI-compatible model fixture. The final
result was:

```json
{"cockpit_status":200,"health_status":200,"home_redirect_status":303,"model":"offline-protocol-fixture","ok":true,"paid_tokens":0,"secrets_disclosed":false,"service_count":5}
```

The acceptance exposed and fixed four release defects rather than masking
them: alternate host UID/GID traversal of the immutable OC image parent,
Compose tmpfs long syntax, the provider root/user credential distinction, and
Nginx runtime rendering on a read-only filesystem. It also accepts both array
and JSON-lines status output across Docker Compose versions. The test tears down
only its labeled Compose project, model fixture and temporary Instance.

## Remaining publication gates

This was a source-overlay acceptance of the final Dockerfile/Compose behavior;
a registry-published multi-architecture image with SBOM, provenance and
Sigstore evidence is still required. The browser model-provider form, packaged
first-boot wrapper that opens and completes the registered claim, and closed
writer drain are now implemented and tested. The remaining publication gates
are the remote HTTPS profile, runtime restore business probes/cutover, first
green signed release workflow, and three-placement lifecycle drills recorded
in `deployment/personal-runtime.json`.

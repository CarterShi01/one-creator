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
- the tracked Contexture source lock and patch are materialized before the
  image build; the Dockerfile accepts only that content-addressed path;
- `deployment/personal_first_run.py` creates the closed bind-source layout,
  stable mode-0600 Instance credentials and rendered OpenViking configuration.
  The installer then runs fixed SQL and content-provider initialization
  commands from the verified OC App image before starting the full stack;
- the signed multi-architecture release manifest and public installer remain
  the next release artifacts assembled from these inputs.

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

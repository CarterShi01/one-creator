# ContextOctopus Personal release-candidate evidence

Date: 2026-10-31

Language: English is authoritative

Scope: offline release assembly and the reviewed CI publication contract. This
evidence does not claim that a public release exists. The standalone installer
candidate added on 2026-11-04 is recorded separately in
[`contextoctopus-personal-installer-candidate-2026-11-04.md`](contextoctopus-personal-installer-candidate-2026-11-04.md).

## Implemented boundary

`deployment/build_personal_release.py` requires the exact edge, Panel, OC App,
Kanboard and OpenViking image names and digest-pinned OCI references. It copies
only the reviewed Personal Compose and configuration schema, records their byte
digests, emits the two supported architectures, one loopback product probe and
the complete recovery owner set, then loads the result through the same strict
consumer used during installation. An invalid version/timestamp, missing image,
resident Hermes reference or invalid consumer contract removes the partial
destination and fails closed.

`.github/workflows/release.yml` is manual and refuses non-master refs. It:

1. runs source, image and deployment selftests;
2. builds and pushes amd64/arm64 OC App, Panel and edge OCI indexes;
3. requests BuildKit SBOM and maximum provenance for each image;
4. passes only resulting digests plus the reviewed Kanboard/OpenViking digests
   to the release builder;
5. signs `release.json` keylessly using the exact workflow identity already
   pinned by the installer verifier;
6. creates the four-file bounded archive, records its checksum, produces a
   GitHub build-provenance attestation and retains the candidate artifact.

## Executed evidence

The deployment selftest assembled and reloaded a complete candidate, checked
the five image identities and rejected a Hermes replacement while proving its
partial destination was removed. Python compile, Ruff, Pyright and the Personal
runtime manifest gate passed. The workflow YAML parsed locally.

The workflow has not yet been dispatched, so no published multi-architecture
digest, SBOM, provenance, Sigstore bundle or candidate archive is claimed here.
GitHub artifact retention is also not official publication. The later
official-host slice now provides the reviewed, opt-in step that can place the
same immutable bytes under the existing `oc.enjoyapier.cloud/releases` edge
and later the dedicated `releases.contextoctopus.com` origin; its
implementation and offline evidence are recorded in
[`contextoctopus-official-release-host-candidate-2026-11-04.md`](contextoctopus-official-release-host-candidate-2026-11-04.md).
No public bytes are claimed until that step has run and independent HTTPS
retrieval matches the retained candidate.

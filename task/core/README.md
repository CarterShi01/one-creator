# Task Core

Human-reviewed protocol pins and OC extension schemas live here. A2A core
objects are not copied or edited in this repository.

- `task-plane.yaml` pins the normative A2A proto and records SDK compatibility.
- `task-plane.schema.json` validates that pin and runtime defaults.
- `oc-task-extension.schema.json` defines only OC-owned metadata payloads.

The A2A proto is authoritative. Generated artifacts under `task/.gen/` must
carry the pinned source hash and are refreshed by the materializer.

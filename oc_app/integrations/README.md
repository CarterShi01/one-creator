# Archived provider source

This directory is not an OC App integration layer. It contains only the pinned
`chubbyskills` gitlink used as a source bundle by the ContentIngress extraction
adapter. ContentIngress business rules live in `oc_app/modules/content_ingress`;
Hermes adapters live in `oc_app/modules/agent_run` and `oc_app/platform`; the
independently deployed DMZ proxy lives in `external/dmz_proxy`.

Do not add Python application code or new integrations here.

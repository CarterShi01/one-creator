# threat-modeling

Architect owns this design-time method. It produces a reviewable threat model from authorized evidence, not a scanner, exploit, permission grant or implementation.

1. Confirm the selected system revision, intended behavior and bounded analysis scope. Use provided or authorized source/design material only. Mark stale observations, missing evidence and unavailable providers as unknown; do not probe a live system or obtain additional credentials.
2. List assets, legitimate actors, entry points, external dependencies and data flows. Draw the trust boundaries: who supplies input, who authenticates the actor, who authorizes the object/action, and which component owns durable truth.
3. For each relevant boundary, examine spoofing, tampering, repudiation, information disclosure, denial of service and privilege escalation. Include replay, cross-user/resource confusion, untrusted instruction promotion and provider failure where supported by the actual design. Do not fabricate a vulnerability or treat a hypothetical scenario as demonstrated exploitation.
4. For MCP/API tool boundaries, use `team/architect/mcp-builder` to assess the declared input, effect, permission and failure contracts. Keep business authorization with its owner; a model-supplied identity or claimed read-only flag is not authority.
5. Deliver a bounded table: asset/boundary, scenario, preconditions, impact, existing control with source evidence, control gap, recommended mitigation and residual uncertainty. Separate observed controls from proposed controls; proposed mitigation is not an implemented fix.
6. Give the human the consequential choices. New decisions, ADR acceptance, implementation, active testing and deployment each require their own authorized workflow. Do not silently expand scope, execute an attack, change policy or claim the system is secure.

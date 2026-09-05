# `hermes/patches/agent/`

Hermes Agent v0.21.0 includes the MCP 2 client, Session/Run control, durable replay,
structured API events, and workspace hardening that OC previously carried locally.
Five compatibility patches are retired. One small extension remains:

- `0001-api-server-run-metadata.patch` keeps bounded caller metadata in the
  pollable Run receipt. Cockpit uses it for principal ownership checks. Hermes
  never sends it to the model.

This directory remains the documented extension point for a future OC-specific
upstream patch. Prefer Hermes profiles, configuration, plugins, and public APIs;
add a source patch only when those extension points cannot express the requirement.
`ops/source_manager.py` will still apply and validate any patch declared by the lock.

The retired patch history remains available in Git before the v0.21.0 upgrade.

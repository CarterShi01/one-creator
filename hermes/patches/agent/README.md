# `hermes/patches/agent/`

Hermes Agent v0.21.0 includes the MCP 2 client, Session/Run control, and workspace
hardening that OC previously carried locally. Five compatibility patches are
retired. Two focused extensions remain:

- `0001-api-server-run-metadata.patch` keeps bounded caller metadata in the
  pollable Run receipt. Cockpit uses it for principal ownership checks. Hermes
  never sends it to the model.
- `0002-api-server-structured-run-events.patch` restores the Conversation UI
  contract that upstream v0.21 does not expose on `/v1/runs`: every event gets
  a monotonic cursor and a bounded reconnect journal, while Tool lifecycle
  frames carry the native call ID, bounded arguments/result, original character
  counts, and truncation state. It uses Hermes' existing structured Tool
  callbacks and leaves the coarse progress callback for reasoning/subagent
  lifecycle only, so one Tool call produces one ordered trace.

This directory remains the documented extension point for a future OC-specific
upstream patch. Prefer Hermes profiles, configuration, plugins, and public APIs;
add a source patch only when those extension points cannot express the requirement.
`ops/source_manager.py` will still apply and validate any patch declared by the lock.

The retired patch history remains available in Git before the v0.21.0 upgrade.

---
doc: design
title: "Configurable Agent adapters and resident sessions"
status: current
summary: "One Host, a shared adapter catalog, and Provider-owned sessions."
canon_ref: runtime
last_reconciled: "2026-10-28"
---

# Agent adapters and resident sessions

Terminology: [Host](../glossary.md#host), [Hand](../glossary.md#hand),
[Adapter](../glossary.md#adapter), [Runtime Provider](../glossary.md#runtime-provider),
[principal](../glossary.md#principal), and [authority](../glossary.md#authority).

## Boundaries

- A Machine's execution environment runs one user Host service, not one service
  per IDE, Agent, Project or terminal. Multiple independent sessions use it.
- Omnigent owns execution, authorization to its Hosts, Session state, transcript,
  approvals and usage. OC owns admission, bindings and bounded Client receipts.
- MCP client registration is not a runtime adapter. VS Code Copilot connecting
  to OC does not make an arbitrary existing Local-harness conversation managed.
- A background session is created on an explicit online Host through the public
  Provider Session API. Closing its initiating terminal does not stop the Host.

## One declarative catalog

`hands/adapters/agents.json` declares identities, aliases, capabilities, compatible
harnesses, dependency modules/extras, resume semantics and one of two strategies:

1. `native`: an explicit upstream native CLI entrypoint.
2. `sdk`: upstream `run --harness <declared harness>`.

The standard-library loader rejects ambiguous aliases, shell templates and
unknown strategies. Only deployment-owned catalog data is executable configuration;
Provider inventory never becomes a command. The Client bundle ships the same
catalog, Team projects Hand descriptors from it, and Cockpit reads its public DTO
from OC App. A new Agent using an existing strategy needs a declaration, not a
copied installer, daemon or credential implementation.

## Lifecycle

- Agent-led `oc enroll --agent NAME --managed --confirmed` composes the scoped
  MCP bootstrap, selected adapter preparation, existing Host connection and
  authenticated machine binding. `--mcp-only` does not activate a Host.
  Browser device approval continues the same command with `--code`; reruns
  reuse an existing live Host and independent per-Agent credentials.
- Enrollment reads `oc.agent-enrollment-metadata/1` using the current Client
  credential. Public setup metadata and the desktop browser session cannot
  authorize execution or choose a different machine.
- `oc agent list` lists configured adapters, not live availability.
- `oc agent check <name>` separates dependencies, Provider-reported readiness and
  unverified execution. It also checks the common caller-process sandbox binary
  (Linux: bubblewrap; macOS: sandbox-exec). Neither binary presence nor a resolvable
  token proves successful sandbox activation or subscription entitlement.
- `oc agent prepare <name>` installs declared extras into the exact pinned
  Provider environment; no credentials, service definitions or sessions change.
- `oc agent <name>` keeps the interactive path; `--resume` follows Provider semantics.
- `oc agent <name> --background --request-id <id>` creates a Host-owned session
  through the same bundle protocol for every adapter. Optional `-p` submits a turn.
- `oc agent session status|send|stop <ref>` operates only on an explicitly named
  OC Client resident session whose Host matches this environment.

Creation uses a private, locked metadata-only request journal. A completed request
reuses its Session ref. An uncertain create fails closed and requires reconciliation
against the Provider request label rather than blindly posting again. Message
delivery has its own locked, metadata-only receipt. The SDK event path was observed
to allocate a new item id rather than honor the native `stable_id`; OC therefore
does not rely on that field for exactly-once delivery. Reuse `--delivery-key` on a
retry: completed delivery reuses the receipt; uncertain delivery fails closed and
requires inspection, never blind repost. No local transcript or shadow status DB
is introduced. Session state is always re-read after control actions.

## Copilot is one adapter

The pinned Omnigent version already implements Copilot SDK execution. Its optional
SDK dependency is not in the base installation. Copilot uses the shared SDK
strategy and dependency mechanism, with independent official runtime authorization;
OC never copies VS Code tokens. OC assigns a stable, path-safe provider session id,
uses the SDK's persisted session metadata to resume after process loss, and reconnects
the same history when its model, prompt, or tool configuration changes.

This provider resume does not authorize post-hoc adoption of an arbitrary Local-
harness or historical IDE conversation. Current VS Code releases can discover
repository-associated external Copilot-harness sessions from a compatible Copilot
session store. OC may expose one of its named sessions through that official path
only when Host, store, workspace-path conventions, and single-writer handoff have
been verified on the target machine. Until then, the UI must report the surfaces as
unlinked rather than copying a transcript or implying live control.

The adapter catalog reports managed-launch, original CLI, original IDE and
existing-session capabilities separately. Current supported `oc agent` entry
points create subsequent managed Sessions without another enrollment; bare
original CLI/IDE capture is marked unsupported, not inferred from MCP readiness
or Host presence. This is a visible capability boundary, not a second enrollment
step hidden in the UI.

On Windows with a WSL Host, the Linux and Windows ``~/.copilot`` directories are
different authorities. OC must not point a WSL Copilot process at a Windows
SQLite/WAL store over DrvFS/9p. A supported bridge may instead launch an official
Windows Copilot runtime through an explicitly configured SDK connection while the
Omnigent Host remains in WSL. That mode converts only repository metadata from
``/mnt/<drive>/...`` to the corresponding Windows path; it does not read, copy, or
rewrite the provider store. The runtime executable, interop behavior, IDE discovery,
and ownership handoff are target-machine acceptance gates, not inferred defaults.

## Acceptance and safety

Preserve Claude/Codex/Pi behavior, deny command injection and cross-Host control,
exercise dependency absence and ambiguous creation, verify packaging freshness,
and run two turns from separate controller processes against one Session. An idle
session with zero output/usage is not an execution pass. Runtime auth, company
policy, directory trust and tool approvals remain explicit gates. Do not enable
Project automation merely by enabling a Host or installing an adapter.

Code anchors: `hands/adapters/catalog.py:1`, `hands/adapters/agents.json:1`,
`distribution/client/agent_runtime.py:1`, `distribution/client/omnigent_host.py:1`, and
`hands/providers/omnigent/provider.py:1`.

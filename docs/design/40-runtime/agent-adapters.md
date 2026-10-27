---
doc: design
title: "Configurable Agent adapters and resident sessions"
status: draft
summary: "One Host, a shared adapter catalog, and Provider-owned sessions."
last_reconciled: "2026-10-27"
---

# Agent adapters and resident sessions

## Boundaries

- A Machine's execution environment runs one user Host service, not one service
  per IDE, Agent, Project or terminal. Multiple independent sessions use it.
- Omnigent owns execution, authorization to its Hosts, Session state, transcript,
  approvals and usage. OC owns admission, bindings and bounded Client receipts.
- MCP client registration is not a runtime adapter. VS Code Copilot connecting
  to OC does not make the current IDE conversation a managed session.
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
OC never copies VS Code tokens. A live SDK session retains multi-turn state, but
the pinned adapter advertises cold recovery, not reattachment to an IDE conversation.
Current-session transfer must be explicit context handoff, never fake live adoption.

## Acceptance and safety

Preserve Claude/Codex/Pi behavior, deny command injection and cross-Host control,
exercise dependency absence and ambiguous creation, verify packaging freshness,
and run two turns from separate controller processes against one Session. An idle
session with zero output/usage is not an execution pass. Runtime auth, company
policy, directory trust and tool approvals remain explicit gates. Do not enable
Project automation merely by enabling a Host or installing an adapter.

## Initial validation (2026-10-22)

- Local adapter, pinned-extra preparation/upgrade, Host lifecycle, MCP, panel,
  HTTP authorization and App/Worker Machine-admission tests pass.
- Copilot SDK 1.0.25 and its official matching runtime 1.0.102 were installed
  in the pinned Omnigent environment. Existing Host PID 44369 was preserved.
- Official Provider login refresh succeeded and the Provider reported the Host
  online. This does not establish Copilot authorization or entitlement.
- The official Copilot SDK reported `isAuthenticated=False`. A browser login
  attempt timed out awaiting user authorization. No resident Copilot Session or
  model turn has been created; two-process/two-turn acceptance remains pending.
- The pinned Host gate recognizes Omnigent-configured Copilot credentials,
  supported environment credentials, or an official `gh` login. It does not
  currently recognize Copilot CLI-only login in its readiness probe. Completing
  CLI login alone must not be advertised as sufficient for this Host version.
- The common minimal bundle does not provision Project/Team equipment or copy
  an IDE conversation. Task-linked execution retains the existing OC
  materialization/admission path. Native tool auditing and permission behavior
  remain the pinned Provider's contract, not an OC parity guarantee.

## Live validation (2026-10-27)

- The existing Windows official `gh` login (`kexingshi_microsoft`) authenticated
  the SDK and listed 15 models. A tool-disabled CLI canary in an empty temporary
  directory returned its random marker exactly, exit 0.
- A create-only WSL `gh` symlink points to the already installed Windows official
  GitHub CLI. The upstream Host resolves credentials through its own `gh auth token`
  integration. No IDE tokens were read, no token copied to a new file, and no Host
  service definition changed. A user-service process verified this interop path.
  This is local environment setup, not a universal cross-OS adapter policy.
- Default `linux_bwrap` setup initially failed because bubblewrap was absent.
  Ubuntu's bubblewrap 0.6.1-1ubuntu0.3 was installed in a user-owned dependency
  directory; namespace execution passed. Sandboxing was not disabled.
- Host `8246dfd7de284fb784618ca06518c8f7`, PID 374414, created Session
  `b1437604efbb47a89c87e2d303dbf751` with harness `copilot` in a neutral empty
  directory. First assistant output was `FIRST-ACK-7426`. After the first controller
  exited, an independent process sent a second message and received the remembered
  marker `RESIDENT-ORBIT-7426`. Both outputs were read back from Provider items;
  status returned idle, runner/Host online, and last_task_error null.
- No company repository or Project automation was enabled. Usage fields remain
  null; accounting, long-lived refresh/reboot recovery, and organizational licensing
  compliance are not implied by this canary. Publishing the shared Client/Team/UI
  catalog is separate from the verified local execution capability.
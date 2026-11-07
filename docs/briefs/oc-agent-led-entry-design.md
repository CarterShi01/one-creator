# OC final entry: one application, Agent-led enrollment

Date: 2026-11-07.
Status: implementation contract; deployed behavior must be verified separately.

## Product goal

The entire normal-user journey is:

1. Download OC.
2. Start OC here, or connect to an existing OC.
3. Give the displayed instruction to an Agent; the Agent executes enrollment
   locally and actively connects.

OC is not an LLM client discovering the user's Agent installation. The desktop
must not install Agent adapters, request Agent authorization codes, activate a
Host, or select Agent executable paths. These responsibilities belong to the
Agent-executed Client installer.

There is no separately named "machine assistant" product. Internal Client,
bridge, Host, credentials and receipts remain necessary, but are disclosed as
installation/authorization scope inside the single Agent enrollment journey.

## Existing-state inventory and reuse

| Existing surface | Current behavior | Final change |
|---|---|---|
| `desktop/ui` | create/join wizard plus Agent selection, code entry, execution controls | two-role shell; top-right connection controls; bottom-left account; copy Agent instruction only |
| `desktop/main.cjs` | a local setup window plus isolated Workspace/Account windows | retain isolation and account PKCE; persistent native chrome must remain visible while remote content is shown |
| `desktop/runtime.py` | joined viewer queries Client credentials and execution state, including WSL | ordinary joined viewer is HTTP-only and independent of Client/Host/WSL; explicit legacy runtime actions remain compatibility interfaces |
| `distribution/cli/oc` | bootstrap configures MCP; optional connect installs/enables a Host | one Agent-led enrollment orchestrator composes existing transactions with explicit runtime consent |
| `distribution/client/omnigent_host.py` | owned versioned runtime, per-user Host, safe reuse of an existing live Host | reuse; never call `host enable` as blind reconnect or claim old Session ownership |
| Panel setup UI | instructs user to install desktop then choose Agent in app | show Agent-executable instructions; retain private browser device approval |
| device authorization | scoped machine/Agent credential flow, browser proof | preserve authority; no desktop token as workload credential |
| runtime onboarding DTO | separate bootstrap/connect commands and optional resident prompt | expose coherent Agent-led prompt and capability boundaries, preserve legacy fields |
| Website | Windows/Mac downloads, private browser endpoint form | retain direct download; expose Linux headless install path honestly without fake binary links |
| native distribution | packaged Python controller, strict owned uninstall | preserve local-brain lifecycle; viewer uninstall must not stop independent Agent services |

## Responsibilities

- Official product service supplies public product identity and approved software
  artifacts. It does not decide private resource access or receive workload keys.
- User OC owns business authority, machine admission, resource scope, and the
  public setup instructions for that OC.
- Desktop owns local Brain installation/lifecycle only in the "Start here" role,
  plus browser presentation and human account controls. It does not bootstrap
  machine Agent execution.
- Agent-executed Client owns target detection, scoped MCP registration, declared
  adapter preparation, explicitly authorized Host activation and local receipts.
- Provider owns Agent Sessions and live control; OC consumes public contracts.
  Work, Message and Resident retain their existing domain owners.

Remote-viewer mode must not require Node Agent tools, WSL, Docker, Provider
credentials or a localhost daemon. Local-brain mode still requires the approved
Personal release and deployment prerequisites; errors remain explicit.

## Product chrome

The desktop uses a stable native shell:

- top-right: current OC mode, address, reachability and start/stop/connect/
  disconnect access;
- bottom-left: human account, sign-in, account/plan settings and sign-out;
- central content: private Workspace or connection/setup/recovery content;
- secondary navigation: Agent enrollment instruction, not Agent installation.

The native shell must not give remote pages Node, preload or management IPC.
Remote content is a sandboxed view; only the exact local main frame can use
closed native actions. Layout resize events are bounded by trusted main-process
geometry, not remote inputs. Connection status, private browser sign-in and Agent
execution status are different facts.

## Agent enrollment

The copyable instruction references the selected OC's `/setup` endpoint. That
endpoint must expose a bounded machine-readable installation contract as well
as the human page. Do not ask an LLM to invent commands from arbitrary text.
The contract identifies:

- product, version/schema and validated OC origin;
- local platform installation entrance and supported Agent names;
- separate MCP and runtime authorization scopes;
- declared capability/unsupported states;
- existing first-party browser device approval and result continuation;
- validated public release coordinates or explicit unavailability.

One Agent-led execution can install/repair the Client, register MCP and, after
user confirmation, prepare/connect the Provider Host. Re-running enrollment
uses existing receipts and an online Host rather than restarting Sessions.
Multiple Agents share one admitted machine and Host; per-Agent credentials
remain distinct. Partial MCP success with failed Host activation is reported as
partial/retryable, never full managed readiness.

Linux headless machines use this same contract and supported command-line
installer. Center Linux deployment reuses Deployment. Do not offer a Linux
desktop binary or auto-start guarantee that was not built or tested.

## Session requirement and capability gates

The requested goal is once-per-Agent enrollment, then supported daily new
Sessions automatically enter management without another enrollment step.

MCP registration alone does not satisfy this. Host presence alone does not
satisfy it. Historical transcript import does not satisfy live control.

Each adapter/entrypoint must distinguish:

1. MCP-connected;
2. managed execution available;
3. daily-entry new-session capture/control supported and verified.

Supported launch integration may reuse upstream native wrappers, official
hooks or extension APIs. Do not globally replace shell executables, inject IDE
credentials, claim all existing Sessions, or enable arbitrary-directory control.
If a target has no supported normal-entry control API, show its exact capability
instead of a green "all Sessions managed" badge. The fallback `oc agent` entry
is a managed-launch capability, not evidence of native IDE auto-capture.

No LLM is required for deterministic installation, binding, configuration or
credential rotation. Semantic assistance belongs to the Agent, not to a hidden
desktop runtime. No new Agent-specific runtime is installed in OC core.

## Two-role persistence and upgrade

Native viewer selection records endpoint/mode only. It does not copy the private
database or enroll a machine. Disconnecting a viewer removes this selection and
remote presentation, not independently installed Client/Host services.

Existing desktop-owned execution receipts remain recoverable via explicit
legacy cleanup; do not overwrite or revoke them as part of a visual migration.
Existing local Brain metadata and stopped-state restart behavior stay intact.
Offline never initializes another Brain.

## Acceptance

- A fresh PC without Docker/WSL/Agent/Provider config connects to a reachable
  private OC and opens its browser sign-in/Workspace without machine enrollment.
- Native chrome remains visible around remote content; account and connection
  controls stay in their specified locations at desktop minimum and resize.
- No renderer action can register an Agent or enable Host execution.
- `/setup` human and machine-readable contracts agree, malformed origins fail
  closed, machine approval remains distinct from human account login.
- Linux/macOS and Windows/WSL Agent-led install paths compose existing
  authorization and owned-file transactions without duplicate Hosts.
- Missing runtime/auth/prerequisites return explicit partial or failed status.
- N machines/M Agents do not require M Host services or repeated enrollment for
  subsequent supported managed Sessions.
- Namespace/version, architecture, target ownership and recovery guards remain
  covered by existing focused regression suites.
- Native real execution, original IDE new-session coverage and production
  signing are deployment-machine acceptance gates, not simulated successes.

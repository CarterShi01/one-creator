# Agent-led OC entry: implementation and local verification

Date: 2026-11-07.

Code delivered to remote `master` at `3c7be2f9`; local/remote divergence was
verified as zero. Deployment and target-machine rollout are intentionally left
to the deployment operator.

Design: [final three-step contract](../briefs/oc-agent-led-entry-design.md).
Delivery: [implementation and deployment checklist](../briefs/oc-agent-led-entry-implementation.md).

## Delivered code

The normal-user flow is download OC, start a local Brain or connect to an
existing Brain, then give its setup instruction to an Agent. There is no
desktop Agent picker, device-code input, Agent install button or Host toggle.
The renderer action allowlist prevents hidden calls to those old operations.

The native version is 0.3.0. One native window retains its top-right
role/connection control and bottom-left human account around sandboxed
Workspace/Account views. The main process owns view bounds; remote pages have
no Node, preload or management IPC. Viewer connection uses only HTTP liveness
and a browser session, without Client credential, WSL, Docker or Agent probing.
Visible viewer state refreshes periodically without changing machine authority.

Agent-side `oc enroll --agent NAME --managed --confirmed` composes existing
Client bootstrap, scoped MCP verification, adapter preparation, Provider Host
connection and admitted-machine binding. `--mcp-only` stays tool-only.
The same command plus `--code` continues browser device approval.
Existing live Hosts and unrelated native configuration are preserved.
Errors, waiting approval, partial MCP/Host results and unsupported capabilities
remain explicit.

`GET /api/setup` is the bounded anonymous contract owned by Distribution and
projected by Panel; `GET /v1/account/enrollment-metadata` is authenticated and
returns only the current Client's matching admitted machine and configured
Provider address. Both are wired into the real OC App dispatcher and generated
public gateway policy. Provider addresses retain supported base paths and
cannot carry credentials/query/fragment.

Linux Agent machines use the declared CLI flow without a desktop app.
Linux center deployment reuses Deployment; it does not require a GUI.
Python 3.12+ is an explicit Agent installer prerequisite. Pure desktop viewers
do not inherit it because their Python controller is bundled.

## Executed development checks

| Check | Executed result |
|---|---|
| Native runtime | 82 unittest cases passed, one Windows-specific owner-continuation skip |
| Native renderer/main policy | 25 Node tests passed, including closed Agent actions, exact file-frame trust, view geometry and account PKCE |
| Source Electron | 10 journeys passed; actual viewer without WSL/Agent enrollment, stable chrome, resize geometry, owner setup, errors, account callback and private view isolation |
| Current Windows package | Unpacked app built; frozen dependency/resource closure and actual packaged startup passed separately |
| Agent enrollment/Host/adapters | 58 focused unittest cases passed under existing WSL Python 3.12.16; new/retry/additional-Agent state and owned configuration/Host reuse exercised |
| Windows Agent facade | Seven real PowerShell dispatch/effect-double cases passed |
| Actual OC App setup authority | Seven tests passed through real ASGI adapters: public contract, release freshness/digest, current-client machine scope and old Windows entrances |
| Gateway | Canonical 25-entry public surface check passed and regenerated gateway TypeScript build passed |
| Panel | 27 focused setup/onboarding/native-auth/private-handoff tests passed; build passed |
| Browser UI | 33 setup/entry/core contracts passed, including unavailable/corrupt/foreign contracts and 390px/1440px setup layouts |
| Website | Ten Node tests, production build, responsive/no-JS/unavailable-catalog browser journeys and isolated nginx route/range/MIME checks passed |
| Private transport | Four gateway-route tests, four device-transport tests and actual pinned nginx syntax passed |
| Product source boundary | Native bridge/ordinary Client/Core selection tests passed; Core contains setup glue, not the Agent enrollment installer |
| Client release | Actual repo-less Client rebuilt and freshness checked; setup recognized its current enrollment module and verified artifact digest |
| Documentation | Strict current-design/provenance gate passed; unrelated nonblocking research suggestions retained |

Some earlier test attempts used Windows/POSIX-missing `fcntl` or old Python
without secure tar extraction/TOML support. Final Client tests ran on the
already available supported WSL Python, not weakened filesystem guards.
Missing Contexture/gateway dependencies were restored from the existing pinned
source and lockfile only after validation reported them absent.
The final full native suite passed in a serial run after concurrent UI checks;
isolated rechecks did not reproduce two earlier Windows-fixture failures.
The already tracked Client manifest/archive were regenerated together with
the source, so deploying this snapshot does not leave a new launcher pointing
at an archive missing the enrollment module.

## What is not claimed

- No production deployment or account billing setting was changed.
- Published download files remain the real existing 0.2.1 artifacts; the
  Website visibly distinguishes them from this new source flow. Native 0.3.0
  installers must be built/published on the deployment targets.
- Linux/macOS and Windows/WSL real Provider login, subscription entitlement,
  executable availability, directory permissions, actual model turns and
  cross-network connectivity require deployment-machine verification.
- Bare original CLI/IDE new-session auto-capture is not implemented by MCP
  registration or transcript import. The catalog reports it unsupported.
  Supported managed-launch entry points require no repeated enrollment.
  Do not treat an online Host or a connected MCP as proof of arbitrary-session
  live control.
- Existing domain owners for Work, Message, Project, Resident and Provider
  Sessions were not replaced with a shadow desktop database or parallel
  workflow engine.

## Deployment sequence

Follow the exact release/build commands and target acceptance list in the
[implementation brief](../briefs/oc-agent-led-entry-implementation.md).
In particular, publish the new Client release alongside the new launcher;
an old archive correctly remains unavailable for Agent-led enrollment.
Configure the selected OC public origin and optional execution Provider
address, deploy App/Panel/gateway/Edge coherently, then exercise one Agent
on several machines and several Agents on one admitted machine.

Recheck human account login separately from machine/Agent/Host permissions.
Any fresh native-entry integration must demonstrate two real new Sessions,
their exact identities and supported send/stop operations before removing its
unsupported capability marker.

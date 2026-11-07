# OC Agent-led entry: implementation and deployment acceptance

Date: 2026-11-07.
Contract: [product and architecture](oc-agent-led-entry-design.md).

## Delivery sequence

1. Fast-forward current remote master; preserve unrelated user files.
2. Trace desktop roles, setup instructions, Client bootstrap, Provider Host,
   device grants, workload credentials, session adapters and native packages.
3. Implement pure-viewer separation and stable native chrome.
4. Compose Agent-executed enrollment from existing Client/Host transactions.
5. Publish coherent human/machine setup contracts and Linux headless guidance;
   remove client-driven Agent installation instructions across public surfaces.
6. Validate targeted contracts and builds in the available Windows environment.
7. Reconcile current design documentation and record actual evidence.
8. Commit scoped changes and merge to remote master for deployment-machine
   rollout. Do not deploy, modify account spending limits or run CI-only
   destructive lifecycle tests on this shared development PC.

## Work ownership

- Native desktop/UI/runtime: pure connection selection, local Brain lifecycle,
  unprivileged remote presentation, account controls and compatibility cleanup.
- Distribution/Hands: Agent-led Client installation, Provider preparation,
  authorization, machine binding, session capability reporting and tests.
- Panel/Web/Website: public setup contract, approval UX and download/headless
  instructions, with existing domain authority and public gateway route policy.
- Documentation: current design sections explain only shipped behavior; this
  brief records remaining deployment checks and explicit capability gaps.

## Native implementation tests

Keep existing production `runtimeCommand`, bounded stdin JSON, safe state-root
selection and trusted decoded file-frame check. Remove Agent/execution actions
from the renderer allowlist, not merely from HTML.

Viewer role must have focused regression doubles that throw on any Client,
WSL, Docker or Host call, proving the native connection path never invokes them.
Uninstall/disconnect in viewer mode must preserve independently installed
execution capability and user data. Cover existing local-brain metadata and
legacy desktop-owned execution receipts.

Real Electron fixtures cover first run, failed prerequisites, exact remote
isolation, account system-browser return, stable chrome geometry, state recovery
and missing connection. Avoid replacing user OS URL handlers in a smoke test.

## Agent-led installation tests

Test new install, existing MCP-only Client, repeated enrollment, additional
Agent, provider unavailable/auth expired, interrupted install and failed
machine link. A live owned Host must not restart merely to add an Agent.
Unknown or foreign installations cannot be silently adopted.

Use existing adapter catalog and owned-state ledgers. Keep a stable local
bridge endpoint so future center routing changes do not require arbitrary
rewrites of M native Agent configurations.

Record native-session capability honestly per entrypoint. Verify real turn
output and controllable Session identity on the deployment machine before
claiming original IDE/CLI automatic new-session coverage.

## Public entry tests

Validate `/setup` machine-readable schema with public/private origin fixtures,
platform commands, release-unavailable state and no credential-bearing URL.
Keep browser `/link` approval, CSRF, scope and ownership checks.
Bootstrap routes must remain reachable anonymously only where current gateway
policy allows; business and runtime APIs stay authenticated.

Build both public Website and Workspace/Account UI; verify keyboard access,
failure copy and no instructions asking the OC application to discover or
install the user's Agents. Linux guidance must be a working declared installation
path, not a fabricated downloadable package.

## Implemented interfaces and deployment order

- Desktop `connect-view` records a browser-only selection; renderer Agent/
  execution actions are closed. `disconnect-view` cannot invoke old
  Agent-revocation cleanup; legacy receipts remain explicitly recoverable.
  Local `owner-continue` completes first-owner
  setup without invoking Agent registration.
- Public `GET /api/setup` is Distribution-owned, projected by Panel with schema
  `oc.agent-setup/1`. It is anonymous, bounded and contains no credentials.
  The actual Client archive digest and enrollment module must verify before it
  advertises installation as available; an old Client produces explicit
  unavailability.
- Authenticated `GET /v1/account/enrollment-metadata` uses the current
  `client:manage` credential, not a browser account token. Its
  `oc.agent-enrollment-metadata/1` projection identifies only the matching
  admitted machine and configured Provider address.
- Agent invocation: `oc enroll --agent NAME --managed --confirmed`, or
  `oc enroll --agent NAME --mcp-only`. Browser approval continues the same
  command with `--code CODE`. Claude/Codex/Pi/Copilot and generic MCP use the
  declared adapters; generic MCP without a native adapter cannot claim managed
  execution.
- The new Agent-led installer requires Python 3.12+ for secure archive handling
  and existing Codex TOML configuration. Windows viewers do not inherit this
  Agent-side requirement.

On the deployment machine, regenerate the normal release artifacts before
rollout; do not deploy a new launcher against an old Client bundle:

```sh
python3 distribution/package/build_client.py
python3 distribution/package/build_client.py --check
python3 ops/source_manager.py prepare --environment core --id omnigent
python3 distribution/package/build_omnigent_runtime.py
python3 distribution/package/build_omnigent_runtime.py --check
python3 tools/gateway/generate_public_surface.py --check
```

Build/publish through the existing release procedures, then update OC App,
Panel, public gateway/Personal Edge and Website as a coherent delivery.
`OC_APP_PUBLIC_URL` must be the selected user OC's public origin.
`OC_RUNTIME_PUBLIC_URL` is optional and identifies its execution Provider; a
missing or invalid Provider cannot be inferred from the Brain address.

The native app version is 0.3.0. Existing published desktop preview artifacts
remain pinned at 0.2.1 until native builders publish a new validated release;
the Website labels that distinction. No Mac binary from the previous runtime
is relabeled as the new viewer/installer implementation.

## Deployment-machine verification checklist

- Linux center installation with approved release and real storage/identity.
- Windows native viewer without WSL or Docker, connected to remote Linux.
- Linux/macOS and Windows/WSL Agent installation via copied instruction.
- First owner and device authorization, account-to-private SSO, provider identity
  alignment, revoked identities and off-network retry.
- Claude Code/Codex/other declared adapter: normal launch, two new Sessions,
  actual output, message/stop control, restart/resume and no duplicate Host.
- Unsupported native IDE auto-capture is displayed as unsupported, never ready.
- Multiple Agent targets on several machines preserve machine/Host scope.
- OS signing/notarization, real upgrade/uninstall and independent data custody.

Local validation cannot establish production identity credentials, real
subscription entitlement, cross-network connectivity or arbitrary native IDE
Session control. The delivery record must enumerate what actually ran.

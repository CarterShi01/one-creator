# Unified OC desktop implementation and acceptance plan

Date: 2026-11-06
Design: [unified product contract](oc-unified-desktop-design.md).

## Ordered work

### Phase 0: baseline and research

- Preserve unrelated untracked work and current published page routes.
- Inventory Deployment/Distribution and actual Windows/macOS prerequisites.
- Compare desktop hosts using upstream documentation.
- Record current release, identity and provider gaps without upgrading
  research proposals into current design.

### Phase 1: control facade

- Add a packaged Python entry using stdin JSON rather than a shell console.
- Persist one product connection role at a time; refuse silent brain switches.
- Delegate installation and service control to Deployment.
- Delegate device enrollment, adapter registration and Host control to
  Distribution/Omnigent; never create another execution implementation.
- Return stable error codes, pending authorization and offline states.
- Test isolated roots, retries, mutation confirmation and role boundaries.

### Phase 2: Windows/macOS desktop

- Add a trusted, small local onboarding/lifecycle UI.
- Keep that UI available before backend startup and after failure.
- Add establish/join, prerequisite checks, local service control, connection
  actions, execution consent and safe Workspace opening.
- Use a separate unprivileged window for the unchanged existing Workspace.
- Add clear quit/background semantics and a visible background control entry.
- Prevent a renderer or remote page from executing arbitrary native actions.

### Phase 3: one product distribution

- Bundle the facade as a native executable and owned static launchers.
- Package Windows and macOS through native CI.
- Provide the same facade for headless machine join without installing a brain.
- Document existing WSL/Docker prerequisites rather than claiming native parity.
- Keep account, credential and installation ledgers compatible.
- Require trusted Personal release metadata for a production local installer.

### Phase 4: user-journey simulation and native acceptance

- Exercise a center with N workers and M agents through actual facade handlers.
- Include reconnect/retry/offline/refusal/role switching and revocation failures.
- Exercise the Electron application, not just its individual pure functions.
- Build a Windows application/package locally if tools permit.
- Add macOS native build/test CI; a declared workflow is not an executed result.
- Run existing targeted Deployment/Distribution regressions where touched.

## Verification commands

The desktop package README supplies executable commands and exact dependency
versions once implementation lands. The baseline runtime test command is:

```text
python3 -m unittest discover -s desktop/runtime_tests -v
```

### Implemented source map

| Surface | Owned files | Responsibility |
| --- | --- | --- |
| Native host | `desktop/main.cjs`, `desktop/preload.cjs`, `desktop/lib/` | Trusted local controls, bounded runtime calls, unprivileged Workspace, single visible window, explicit background/exit |
| External onboarding UI | `desktop/ui/` | Establish/join, recoverable prerequisite errors, separate owner/device authorization, optional execution consent |
| Unified facade | `desktop/runtime.py` | One role/endpoint, private metadata, state locking, existing Deployment/Distribution orchestration |
| Scoped local lifecycle | `deployment/start_stop.py` | Validate owned instance/Compose scope before starting or stopping; never stop a remote brain |
| Windows bridge | `distribution/client/product_rpc.py`, `distribution/cli/oc.ps1` | Structured WSL operations, existing Client authority and owned Host; no human-log parsing |
| Owned bridge bundle | `distribution/package/build_product_bridge.py` | Build `oc-product.pyz` from owned static source; no client credentials in the archive |
| Payload boundary | `distribution/package/build_client.py`, `deployment/product-source-manifest.json` | Native-only RPC stays out of normal Client/Core payloads; the owned bridge retains its complete implementation |
| Native bundle | `desktop/build_runtime.py`, `desktop/scripts/build-runtime.cjs` | Native Python executable, bridge archive, adapter catalog, static launchers and Deployment resources |
| Release gates | `desktop/scripts/release-gate.cjs`, `desktop/scripts/verify-signed-resources.cjs` | Approved public release coordinates, final verifier hash, native signing and notarization gates |
| Platform validation | `.github/workflows/desktop-validate.yml` | Windows x64 native developer build/test job; macOS validation is manual (hosted macOS runners cost 10x and are not funded by the free allowance) |

### Platform paths

- macOS uses the native packaged facade and existing POSIX Client lifecycle.
  Its local deployment plan supports Darwin through the real doctor; Linux-only
  cloud/server plans are not bypassed.
- Windows uses the native packaged facade for visible control and metadata,
  and the owned standard-library bridge for existing WSL Client authority.
  Windows local establishment delegates to the approved digest-pinned Personal
  installer/container, not a bypass of Linux deployment checks.
- WSL bridge code is included in the OC installation. A user must not have to
  wait for a newly invented server bundle endpoint just to load that bridge.
- Additional supported MCP targets reuse the admitted machine and Host.
  A registration declaration is not evidence that an arbitrary IDE conversation
  became managed.

### Reproducible component checks

```text
python3 -X utf8 -m distribution.tests.selftest_omnigent_connect
npm --prefix desktop test
npm --prefix desktop run test:ui
npm --prefix desktop run dist
npm --prefix desktop run dist:check
```

The existing POSIX MCP and Bash argv selftests should run in the actual POSIX
environment (macOS, Linux, or Windows' WSL), not the legacy Windows `bash.exe`
shim or a native HOME fixture that ignores USERPROFILE. Windows acceptance also
executes the real Windows PowerShell 5 parser and installed-script encoding test.
The installed PowerShell facade keeps a UTF-8 BOM while JSON/TOML remain UTF-8;
explicit UTF-8 reads preserve users' non-ASCII configuration.

### Production inputs

Stage approved public assets under `desktop/release-inputs/`:

```text
personal-release.json
tools/cosign.exe       (Windows)
tools/cosign           (macOS)
tools/COSIGN-LICENSE   (upstream verifier notice)
```

The public metadata contains `releaseUrl`, `cosignSha256`, and, for the Windows
installer/container route, `installerImage` and `installerVersion`. `officialHome`
is the approved public HTTPS origin for canonical private configuration and
the existing account/owner flow. It must not
contain model keys, client credentials, private config paths or builder-home
paths. Developer request inputs may select a local owner-private config file.

The native wizard submits `modelProvider` with the existing openai-compatible
provider, endpoint, API key, model name and explicit vector dimension. The same
backend produces the owner-private canonical config; it does not invent a
dimension or obtain credentials from an Agent. Windows performs this generation
inside the approved installer/container. A private config file is an alternative,
not an additional requirement or a public release resource.

The real edge syntax gate is:

```text
node deployment/tests/check_personal_nginx.mjs
```

It reads the pinned nginx image from the existing Dockerfile, generates the same
allowlist, and runs `nginx -t` with read-only config mounts, no network and no
published ports. The explicitly owned container and fixture directory are removed.

The verifier digest describes final OS-signed bytes. Both pre-packaging and
post-signing gates validate it. Do not edit an already sealed app or disable
integrity checks to work around a signer changing the verifier.

Native acceptance must include:

| Gate | Windows | macOS |
| --- | --- | --- |
| Fresh install and first visible window | Required | Required |
| Real signed Personal install / owner authorization | Required | Required |
| Join center / approval / readonly MCP call | Required | Required |
| Shared Host with >= 3 adapters and real supported execution | Required | Required |
| Close/background/stop/relaunch | Required | Required |
| Offline/reconnect and no accidental create | Required | Required |
| Upgrade and data-preserving uninstall | Required | Required |
| OS signing / notarization | Required for release | Required for release |

## Known external blockers at baseline

- No local macOS host is available in this Windows session. Native Intel and
  Apple Silicon acceptance was subsequently executed through the same private
  repository's isolated CI; see the [executed record](../evidence/2026-11-06-unified-oc-desktop.md).
- Approved desktop release inputs have not been staged. The repository release
  list was empty, but a separate official release host is a different authority;
  its absence is not inferred from that list.
- Signing identities and Apple notarization credentials are not supplied.
- Real N-machine credentials, live provider authorization and approved release
  trust artifacts cannot be fabricated.

These are not reasons to omit implementation or tests. They are reasons not to
claim a fully accepted production release when only developer builds and
simulations have passed.

## Completion report rules

Report implemented code, executed commands, observed outcomes and remaining gates
separately. Do not call a mocked provider a live run. Do not call configured CI a
passed Mac build. Do not deploy/publish or modify existing user installations
merely to obtain evidence.

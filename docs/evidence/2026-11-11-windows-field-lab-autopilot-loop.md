# Windows Field Lab — Linux Autopilot live repair loop

Date: 2026-11-11  
Project: `windows-field-lab`  
Machine: `machine://vm-0-13-ubuntu`  
Worker: OC Autopilot + local signed-in Codex

## Accepted result

The central OC can now dispatch a bounded automatic Task to this Linux machine,
where OC Autopilot starts the local Codex, keeps the Work lease alive, runs the
repository checks, publishes `findings.md` and `acceptance.md`, and submits the
Task through OC's evidence gate. The accepted revalidation Task reached `done`;
its final timeline records revision `57baffc27f7ba1c097ab822d30f8efee83bcbffb`,
26/26 README unit tests, an online `machine://vm-0-13-ubuntu` registration with
`codex` and `windows-field-lab`, unchanged pre-existing worktree state, and no
credential disclosure.

This proves the first half of the Field Lab loop:

```text
central OC Task
  -> Linux Autopilot lease
  -> local Codex session
  -> repository test + OC dispatch observation
  -> findings / acceptance publication
  -> central OC completion gate
  -> Task done
```

It does not yet claim a protected Windows candidate, canary upgrade, rollback,
or company-workstation daily-use acceptance.

## Defects found by the real run

1. The deployed central OC uses Contexture's managed graph and opaque runtime
   refs. Autopilot still invoked symbolic paths directly. It now discovers the
   current graph, resolves each stable role/tool path, selects the read-only or
   write invocation door, and caches refs only for that MCP session.
2. A fresh slim Omnigent database could start its Host before the loopback
   server was healthy. Autopilot now starts the server, waits for health, then
   registers the Host.
3. The interactive Codex selection on this machine was not a safe resident
   default, and Omnigent 0.14's `codex-native` terminal did not expose the
   session-scoped `tools.oc` bundle. The resident path now uses the wrapped
   `codex` harness, the same local Codex login, an explicit tested model
   baseline, and the isolated OC MCP tool. A live smoke called
   `contexture_discover` through that tool before Task execution resumed.
4. The first post-change Task correctly failed 1/26 tests because its harness
   fixture still named `codex-native`. It published failing findings and
   acceptance, OC rejected completion, and the Task became `blocked`. After the
   fixture repair the exact README command passed and a new Task reached `done`.
5. A transient central `HTTP 502` arrived after the successful test run. The old
   client treated every HTTP response as a permanent lease rejection and
   stopped supervision. Server errors, throttling and timeouts are now transient
   connectivity failures; the local session remains alive for retry. The held
   lease was renewed after the center recovered and the same evidence was
   submitted successfully.
6. The wrapped Codex harness creates a private `.codex-tmp/` beside its
   workspace while a session is live. The directory is now excluded from Git,
   contains no product source, and was reduced from about 146 MiB to an empty
   directory after the six lab sessions were explicitly stopped.

## Verification

- Autopilot unit command: 27/27 after adding the transient-502 regression.
- Real OC lease-contract e2e: 1/1.
- Distribution/setup targeted Python tests: 23/23.
- Workspace query/view tests: 58/58 under Node 22.
- Workspace typecheck: pass.
- Workspace lint and architecture boundary: pass; one pre-existing
  `no-control-regex` warning remains outside this change.
- Live center Task 2: `blocked` with honest failing evidence.
- Live center Task 3: `done` with persisted findings, acceptance and submitted
  timeline receipt.

No token, installation code, account credential, or Task lease capability is
stored in this evidence.

## Next boundary

Build and install the protected Autopilot release containing these fixes, then
use the same central Project to drive a private protected Windows candidate
through deterministic health checks, an incremented upgrade, a deliberately
broken upgrade, and automatic rollback before involving the company workstation.

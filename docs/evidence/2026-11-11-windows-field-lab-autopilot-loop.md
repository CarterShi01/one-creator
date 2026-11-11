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

This initially proved the first half of the Field Lab loop:

```text
central OC Task
  -> Linux Autopilot lease
  -> local Codex session
  -> repository test + OC dispatch observation
  -> findings / acceptance publication
  -> central OC completion gate
  -> Task done
```

The same session later installed the protected Autopilot build, dispatched a
fresh packaged-engine Task, and completed the private Windows canary and
rollback work described below. It still does not claim signed public release,
clean-machine onboarding or company-workstation daily-use acceptance.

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
7. Native Windows uses equivalent short and long path spellings such as
   `CARTER~1` and `cartershi`. String equality with `realpath` incorrectly
   rejected clean release and interactive-evidence directories. The gate now
   walks every path component and rejects actual symbolic links or junctions,
   retaining the escape defense without rejecting an 8.3 alias.
8. The production Electron configuration correctly refuses a Windows release
   without an Authenticode identity. Its cross-platform test had not supplied a
   test identity when executed on Windows, so the test failed before it could
   inspect the production flags. The fixture now supplies a non-secret dummy
   thumbprint; the fail-closed signing behavior is unchanged.

## Protected Windows candidate, upgrade and rollback

The current protected x64 runtime was cross-built from revision
`56cea698e998`, verified with the native/source gates, and transferred to the
Windows lab without publishing product bytes. The production web and client
builds passed; protected runtime verification passed 90/90; the host suite
passed 56/56 on both Linux and native Windows after the Windows-only fixes.
The private installer is about 159.7 MB and explicitly reports `NotSigned`.
It remains a held lab artifact, not a public or production release.

The retained Windows Instance was first safely stopped by its installed
`--prepare-uninstall` entry point. A static baseline recorded only hashes and
public identity metadata. The versioned upgrade then completed:

```text
app:     0.4.1 (runtime 0.4.1-26ad1f60bbde)
  ->     0.4.2 (protected runtime 0.4.1-56cea698e998)
health:  ready + oc.server-info/1 + API contract 1
UI:      visible responsive native window
```

The Instance ID, creation time, native placement file, `oc.db`, installation
ID and encrypted device-session file all remained byte-for-byte identical.
The silent NSIS replacement took about 60 seconds on this Windows VPS.

The new digest-bound Field Lab steward then installed a separate `0.4.3`
canary and injected a failure after its real startup and server health probe.
It safely stopped the rejected canary, reinstalled the independently hashed
`0.4.2` rollback artifact, repeated runtime/server and preservation checks,
and relaunched the visible Client. The receipt ended as `rolled-back`, the
process exit was the expected non-success code 2, all six preservation checks
were true, and the final machine state was `0.4.2`, ready and responsive.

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
- Installed protected Autopilot doctor: all checks passed; its fresh packaged
  Omnigent server and Host paths resolve inside the installed runtime.
- Live center Task 5: `done`, no active lease, with packaged-engine dispatch
  and acceptance evidence.
- Protected Windows product gate: pass; native runtime/source gates: 90/90.
- Host contract tests: 56/56 on Linux and 56/56 on Windows.
- Private `0.4.1 -> 0.4.2` Windows upgrade: pass with all six preservation
  checks and a responsive visible Client.
- Injected `0.4.3 -> 0.4.2` automatic rollback: pass with receipt
  `rolled-back`, expected exit 2 and all six preservation checks.
- Central `work://task/6` now holds the company-workstation daily-use
  acceptance checklist as a manual, unattended-false Task; Linux Autopilot
  cannot mistake it for an approved automatic rollout.

No token, installation code, account credential, or Task lease capability is
stored in this evidence.

## Next boundary

The private technical loop now reaches a recoverable Windows canary. The next
authority remains deliberately human-gated: obtain the commercial
Authenticode identity, build one signed candidate from an immutable source
revision, acquire it through the preview-protected official website on a clean
Windows workstation, complete local Instance creation/Owner claim/Agent
connection, and let the real daily Test Agent produce the first redacted report
back to the central Project. Only after that pass should the candidate reach
the company workstation or the public download contract.

## Observer-to-center report handoff

The remaining report edge is now executable rather than a prose convention.
`oc-autopilot field-report validate|submit` accepts only the bounded
`oc.windows-field-observation/1` object. It rejects unknown fields,
credential-shaped content, transcripts, unsafe evidence names, unredacted
evidence and linked input files before making a network call. A defect
fingerprint deliberately ignores run time and free-disk drift; a successful
daily run includes its observation ID so separate healthy runs remain visible.

A report generated from the actual Windows VPS state was validated offline and
submitted to the live center. It created `work://task/7` as `manual`,
`unattended=false`, with no allocation or lease. Re-submitting the same report
returned the same Task through its idempotency key. Submitting it twice in
existing-Task mode added exactly one fingerprint-marked comment. The Task body
contains the canonical redacted JSON and evidence hashes, but no evidence
bytes, transcript, installation code, token or account credential. The full
Autopilot suite now passes 32/32 tests, including validation, secret rejection,
Task creation and comment deduplication.

Task 7 is only a Windows VPS mechanism observation and its founder verdict is
still `未演练`; it remains ready for human review. `work://task/6` remains
untouched and reserved for the first real company-workstation daily-use round.
The official OC Automation package matrix is still Linux x86_64/arm64, so the
current honest topology is:

```text
Windows Observer Agent
  -> writes one redacted schema-bound JSON report
  -> connected Linux Autopilot validates and submits it
  -> central OC manual Task/comment (idempotent)
  -> Linux repair worker + private Windows canary/rollback
```

This closes the durable report path without pretending that a protected
Windows OC Automation binary already exists. A Windows Agent already connected
to central OC may speak the same Task/comment contract directly; a formal local
`oc-autopilot` command on Windows remains a separate product-package gate.

The report implementation was then built through the official protected
Autopilot pipeline from revision `31b697e71956`. Both Linux release artifacts
passed the signed publication verifier; the x86_64 artifact is about 55 MB and
contains the proprietary Autopilot modules as native code. The artifact was
installed offline on the center machine, the resident user service was
restarted, and `oc-autopilot doctor` passed every connection, MCP, engine,
Agent and service check. Running `field-report validate` and `submit` through
that installed runtime returned the existing Task 7 with
`deduplicated=true`. The center therefore uses the packaged implementation,
not the repository interpreter, for the next report round. The artifacts were
kept private and were not copied to the website publication tree.

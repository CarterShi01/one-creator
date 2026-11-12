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

## Authenticated Windows model-Agent round

The disposable Windows machine later had a usable signed-in Codex CLI. Codex
added the local Instance's streamable HTTP MCP endpoint and completed the
Instance's browser OAuth flow; no Bearer value was copied into its MCP config.
One interactive model session discovered the live Contexture Work surface. A
write was not silently auto-approved: Codex displayed its normal MCP mutation
gate, and each of the two bounded writes used `Allow once`.

The first write created local `work://task/3` as a manual, no-Project Task and
read it back as `ready`. The second listed its comments, added exactly
`MODEL-AGENT-MCP-E2E: PASS`, and read one comment back. A separate ephemeral,
read-only model session then independently returned `pass=true`, Task 3,
`ready`, and comment count 1. The old `brain-mcp` connection was explicitly
disabled for every run and the Agent worked in a new empty trusted directory.
This closes the previously missing model-backed Agent checkbox without
pretending that a scripted HTTP client was a model Agent.

The resulting healthy observation was generated on Windows with founder
verdict `未演练`, validated by the installed protected Linux Autopilot, and
attached to central `work://task/7`. The first submission added one new
fingerprint-marked comment; two subsequent submissions returned
`deduplicated=true`. Task 6 remains untouched for the real company workstation.

That report initially exposed an over-broad secret detector: the plain safety
phrase `bearer token` looked like a credential. No network write occurred. The
rule now rejects `Authorization: Bearer ...` and sufficiently long
credential-shaped Bearer values while allowing ordinary explanatory prose;
the regression is in the 34/34 passing Autopilot suite.

## Autopilot upgrade recovery

Installing the first corrected protected runtime exposed a second real upgrade
defect. Historical configuration pinned Omnigent to loopback port 6767, while
its managed server now used a healthy dynamic loopback port. The server stayed
up but its Host was offline, and the old bootstrap waited on the obsolete port.
The center was recovered without changing its OC credential or Project map.

The engine now fails clearly for an explicitly configured unreachable server,
and in automatic mode binds an offline Host to the exact healthy server it
discovers from its private state root. Revision `9352e8e09e0e` was built as
signed protected x86_64/arm64 artifacts and installed privately. For the final
acceptance, the Host daemon was deliberately stopped while the server remained
healthy; only `oc-autopilot.service` was started. The new runtime restored the
Host automatically, `doctor` passed every check, Codex was again driveable,
and the central report still deduplicated. No website artifact was published.

## Direct-MCP onboarding candidate and semantic canary

Source `d3747ad46604` changed setup from an optional Client-first path to the
product's direct OAuth MCP path. `/api/setup` now returns the Instance's own
`/mcp` endpoint, streamable HTTP transport, authorization-code PKCE and the
exact native `codex mcp add` / `codex mcp login` commands. This contract does
not depend on the optional OC Client, WSL or a copied access value. The setup
API, strict TypeScript contract, web UI, web build and Playwright setup flow
passed their repository suites.

A source-free Linux x86_64 candidate was built as
`0.4.1-rc.11-d3747ad46604`; its isolated native service completed nine live
probes with only `oc-app` running. It has not replaced the center's system
service because that operation requires root authority unavailable to this
session. Nothing was copied into the website publication tree.

The same protected runtime became the private Windows app `0.4.3`, runtime
`0.4.1-d3747ad46604`. Its 159,871,963-byte installer has SHA-256
`ddae274c8ca559a873a173084f8d26d0d9886190d27aafb9a10e4f7bc0c4b688` and
remains intentionally `NotSigned`; it is a private canary, not a public
release. Independent package validation passed before installation. The exact
installer remains retained on the controlled Windows lab host under
`C:\Users\cartershi\codex-workspace\oc-windows-candidate-56cea698e998\frontend\client\host\dist`.

The first real upgrade transaction found an invalid acceptance rule: normal
OAuth/SQLite activity changed the `oc.db` byte digest even though
`PRAGMA quick_check` was `ok`, identity rows remained and all three existing
Tasks plus their comment remained present. The previous runtime was restored,
but the byte-digest false failure also prevented the old steward from resuming
the application automatically. Revision `97d4948d5` replaced that rule with a
read-only database integrity probe and nondecreasing counts across 18 durable
identity and business tables. Instance ID, creation time, native placement,
installation ID and encrypted device-session bytes still require exact
equality.

The repeated transaction was accepted: app `0.4.3.0` reached `ready`, server
schema `oc.server-info/1` remained compatible, every preservation check was
true and there were no durable-row regressions. After local OAuth
reauthorization, a separate ephemeral read-only Codex model session queried
the upgraded Instance and returned Task 3 as `ready` with exactly one comment.
The 56-test Host suite and the focused 8-test release suite pass.

The accepted and recovery receipts were referenced only by safe filename and
SHA-256 in a schema-bound observation. Installed protected Autopilot added its
fingerprint `022a60afd616362e44590ac067fa02189fe77b52e5f0a101cf476d83e30d0b76`
once to central `work://task/7`; an immediate replay returned
`deduplicated=true`. Founder verdict remains `未演练`, and Task 6 remains
reserved for the real company-workstation round.

## Persistent local automation budgets

OC Autopilot `0.1.1` adds three local limits that the center cannot raise:
`max_tasks_per_day` (default 8), `max_task_minutes` (default 180), and
`min_free_disk_gb` (default 5). The daily counter and its local calendar day
are stored with the private runner state, so a restart cannot reset the
allowance. A whole-task timeout stops the Agent session and returns the Task as
blocked for a person; insufficient workspace disk releases the lease without
consuming the allowance and pauses claims for the existing backoff interval.
The existing maximum rounds, restarts and claim backoff remain in force.

The driver/config/state suite covers day rollover, persistence, wall-time
handoff, low-disk refusal and no-budget-consumption on refusal. The combined
Autopilot unit suite passes 36 tests and the real OC MCP driver test passes.
Provider token/cost accounting is intentionally not claimed: it requires
trusted usage data from each Agent adapter rather than an estimate from turn
count.

The first protected build attempt was deliberately stopped when its manifest
reported `0.1.1` but the internal wheel still carried `0.1.0`. No partial
release survived. Revision `8407d317e` made project metadata derive from
`oc_autopilot.__version__` and made the controlled wheel builder fail if the
resulting wheel filename differs. A direct wheel build then produced exactly
`oc_autopilot-0.1.1-py3-none-any.whl`.

The clean revision `8407d317ea82dc8347cceb8c0da8d747d2599755` produced and
signed both protected private packages. Independent release and archive
verification passed:

- `oc-autopilot-0.1.1-linux-x86_64.tar.xz`: 55,512,996 bytes, SHA-256
  `b67ec76026b090d4ca470a15fc5358045557ebec0df57ac753f189be5b157566`;
- `oc-autopilot-0.1.1-linux-arm64.tar.xz`: 46,884,088 bytes, SHA-256
  `deeaa19c3f334fbddb092b73310619a317ac816b937c9188d7caab02158394d8`.

The x86_64 archive was installed offline on the Linux Fixer and its user
service restarted on the new immutable runtime. `oc-autopilot --version`
returns `0.1.1`; `doctor` passes center MCP, protected local engine, Codex and
service checks; persisted status reports day `2026-11-12`, `0/8` started tasks,
180 minutes per task and 5 GB minimum free disk. At that checkpoint the
immediate `9352e8e09e0e` runtime remained available for rollback, while the
older `1ae8ebfd4a7d` runtime and artifact were removed. These private bytes
were not published to the website.

## Explicit observation-to-repair route

OC Autopilot `0.1.2` adds the missing governed edge between the Observer's
manual Task and the Linux Fixer. `field-report route` requires the exact
validated report fingerprint, the selected source Task, a locally mapped Git
Project and `worktrees=always`. It verifies that the fingerprint already
exists in that Task's description or comments and that the source itself is
not unattended. Severity `none`, a changed fingerprint, detached evidence and
automatic-Task chaining all fail before task creation.

An accepted route creates one idempotent automatic repair Task pinned to the
Fixer machine and named Agent. Its prompt and acceptance explicitly prohibit
merge, website publication, download exposure and founder acceptance. Unit
coverage proves the positive machine-pinned route and every refusal above;
the combined Autopilot suite passes 39 tests. No synthetic defect was inserted
into the live center merely to make this gate look exercised; the first real
company-workstation defect remains the correct live route input.

Clean revision `ee4a4ed8a3cd2704fa9ee2e04ac34ac2f3d53666` was then built and
signed as protected OC Autopilot `0.1.2`. Release and archive verification
passed for both private packages:

- `oc-autopilot-0.1.2-linux-x86_64.tar.xz`: 55,506,656 bytes, SHA-256
  `94a8669275879950e800bfe5b0bbadce5753d584efaff899a9556be437a4b898`;
- `oc-autopilot-0.1.2-linux-arm64.tar.xz`: 46,879,028 bytes, SHA-256
  `903d2e482ad049dd64104519d11cd5119ad900639b89bfac287c3896fb7a6e8b`.

The Linux Fixer upgraded offline with no held Task, set `worktrees=always`,
restarted on the immutable `0.1.2` runtime and passed `doctor`. A validated
severity-`none` report was submitted to the protected `route` command with its
exact fingerprint and Task 7 as a target; the command returned the required
local refusal before any Task creation. The temporary report was deleted.
`0.1.1-8407d317ea82` is now the immediate rollback runtime and artifact, and
the older `9352e8e09e0e` pair was removed. Nothing was published publicly.

The Windows canary was then re-observed after the upgrade, OAuth authorization
and subsequent Agent use rather than only at install time. `OC.exe` remained
running as app `0.4.3` with runtime `0.4.1-d3747ad46604`; the live setup
contract still returned its loopback `/mcp` endpoint, streamable HTTP and
authorization-code PKCE. A read-only database probe returned
`PRAGMA quick_check=ok`, three retained Tasks and one retained comment.

That healthy regression observation was validated by the installed protected
`0.1.2` Autopilot and added once to central `work://task/7` with fingerprint
`90d44db8fc457cd79dc17699e69c6aeb9436d0bd9ca0c6f72e0c752c29bee607`;
an immediate replay returned `deduplicated=true`. It closes the private
canary's upgrade-to-reobservation loop, but remains VPS evidence with founder
verdict `未演练`, not the company workstation's lived-experience acceptance.

## Deterministic Windows daily observation

`windows-field-observe.ps1` now produces the bounded observation locally from
the installed app/runtime, native Instance ID, OS posture, loopback health,
the exact direct-MCP setup contract and a read-only SQLite `quick_check` plus
Task/comment counts. It uses the bundled Python, deletes its temporary probe,
writes the report atomically, reads no conversations or credentials, and has
no upload implementation. Static release coverage requires those properties.

The first real Windows PowerShell 5.1 run failed closed before writing a report:
the old engine interpreted non-ASCII source through its local code page. The
collector was changed to pure ASCII source and constructs the schema's Chinese
founder verdict from Unicode code points; a regression requires every script
byte to remain ASCII. The repeated 5.1 run succeeded against the installed
canary with app `0.4.3`, runtime `0.4.1-d3747ad46604`, direct MCP true,
`quick_check=ok`, three Tasks and one comment.

Protected Linux Autopilot `0.1.2` validated that exact generated report and
added fingerprint `2cc487062899e89101d223fdc7c96eb80272f29615fa6c5b4723ec1649ff0b38`
once to central `work://task/7`; immediate replay deduplicated. This closes the
deterministic Windows observation-to-center edge on the VPS. It does not claim
the inaccessible company workstation or a founder verdict.

## Central direct-MCP runtime deployment

On 2026-11-12 the retained private-cloud Instance was backed up and upgraded
in place from `0.4.1-rc.10-e140ffbe079a` to
`0.4.1-rc.11-d3747ad46604`. The pre-upgrade archive is
`pre-direct-mcp-d3747ad46604-20261112.zip` (43,064,019 bytes, 5,428 files).
The Instance ID remained `10b3cd0fee6d2c8ef45c7e80a72d1bd1`, Owner claim
remained ready, native doctor passed all six checks, both supervised services
were healthy, and systemd reported zero restarts after the cutover.

The public setup contract now advertises
`https://carter-oc.enjoyapier.cloud/mcp` as Streamable HTTP with OAuth
authorization-code PKCE and browser confirmation. An unauthenticated external
initialize request returned `401`, a Bearer challenge, and protected-resource
metadata scoped to `oc:mcp`. The download contract deliberately remained
`software.state=unavailable`; this deployment did not expose the unsigned
private installer.

An independent Windows host then repeated the public-origin probe without a
Tailscale path. It resolved the same direct endpoint, Streamable HTTP and OAuth
PKCE contract, observed the expected unauthenticated `401`, and confirmed that
the software state was still unavailable.

The real company workstation requires no Tailscale address or inbound operator
connection. Its Observer initiates outbound HTTPS to the central MCP endpoint,
while its Test Agent and named observation target use the workstation-local
loopback MCP endpoint. Both browser confirmations use the same OC account; no
new user-visible credential model was introduced.

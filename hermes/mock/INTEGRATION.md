# Hermes independent mock implementation handoff

Base: 2ac0b08a0a78beeb5dabfd48f5af50aca3e7dbd9. No commit/push/deployment.

## Direct-dependency closure correction (2026-11-06, current)

The independent render now owns thirteen declared services, not only the eight
Hermes processes. LangBot and its plugin runtime, RSSHub and its poller, plus
optional n8n are in the same Hermes-prefixed lifecycle and private bridge. Their
container names, Core network and OC Storage mounts are removed. LangBot/RSSHub
state is copied into the independent Hermes state root; n8n remains opt-in through
`--enable-n8n`. Private preflight requires the migrated connector directories and
transport credentials. `migrate.py --direct-component` applies the same absent-
destination, stopped-writer, digest-reviewed, source-preserving copy rule.

Older eight-service statements below are historical implementation evidence and
must not be used as the current deployment contract.
The current Agent materialization key is
`c3dccc550a9f24ea46091ba2165939ffc75a9063651a5c011e131f692f438606`;
the older key recorded below predates the final source-ownership layout.
Current direct-dependency regression: 58/58 PASS; the standalone rendered
thirteen-service Compose and both raw connector fragments pass Compose config.

## Six safety fixes (2026-11-05, latest validation)

All six requested bugs are implemented in this worktree, only under hermes/.
No OC/storage/deployment/frontend/ops source was edited in this follow-up.
No Docker daemon, real model, live Home/data migration, deployment, commit or push.

1. Private launch: exact single parsed file feeds a controlled child environment;
  ambient Compose/interpolation values cannot override it. Local socket and empty
  Docker config are explicit; any ambient Docker controls fail closed.
2. Preserved Home: conflicting old credentials/launch bindings fail before config
  writes without printing values. Locked upstream dotenv, reload and profile
  secret scope keep private launch precedence on repeated reads. Files remain.
3. Migration: explicit role + home/state shape maps conversation to role root and
  resource Homes to role/home. Full state preserves receipts/workspaces. Startup
  and private preflight reject missing native config rather than seed a new Home.
4. Cron startup never reconciles schedules or pauses retired same-name jobs.
  Reconciliation remains a separate explicit owner operation, not startup work.
5. Native cron/executions committed transitions supply stable execution IDs for
  queued/running/terminal reports; tick counts never supply per-job success.
  Manual execution uses this same ledger, including silent no_agent success.
  Startup/ticker replay repairs committed-ledger/outbox gaps without reexecution.
6. Resource orphan recovery writes idempotent interrupted evidence through the
  existing outbox before replacing receipts; existing running acknowledgements
  and wire sequence survive restart. Interrupted is normalized to OC unknown.

Latest regression: 56 unittest cases PASS in 49.472s, including six new safety
tests. Actual CLI -> private preflight -> fake Docker process captures environment;
wrong Home layout prevents Docker invocation. Five-role Home/full-state copy,
credential no-rewrite, real Cron main paused/edited jobs unchanged, and running
already acknowledged in real OC SQL -> two restarts -> exactly unknown sequence 2.
Fresh locked tarball + all FOUR patches apply PASS. Actual upstream dotenv/reload,
secret-scope, tick/run_one_job/body, no_agent run_job and SQLite execution ledger
functions run with provider/model/storage side-effect boundaries replaced.
Manual/scheduled x model-boundary/no_agent x success/failure = eight distinct
stable runs, each three transitions; all delivered to real OC SQL report receiver.
Lost ack retries identical wire arguments; replay/ledger-write-gap/dead-owner
unknown recovery PASS. No real model or native production script was executed.
Six existing generated core artifacts verified read-only; eight mock services.
Core stack SHA256 baf54fd0cb872dfe6dea562f56d07b6bf8a06f58bc71c0ff7696725b797eba69.
Hermes/ops AST and scoped diff check PASS; editor reports no errors in edited Python.

Locked agent commit: 29112bef099274229cadff79cdff7bf7b99c4b77.
Agent materialization key: 920abdc1946070fbed8d345c4cfc8b1a75e2e865537ececc0f80a1dffccbf753.
New 0004 patch SHA256: 2f93bffa82577d5576dbe3e4c5b652c44fbf11121f30c4804fd8f9d0c5efd61d.
WebUI remains 3e8e425337a2a0d6d61fe8ee99fc949460604d4e, key
4a4fa6ff65373605130b4eb4e164275190b09c9b4f88f52060461884878c0731.
HEAD remained 2ac0b08a0a78beeb5dabfd48f5af50aca3e7dbd9; no staging/publishing.

Remaining validation is integration-only: actual Docker image/source-volume/UID,
WebUI/HTTPS, ordinary live provider identities and public MCP admission. Those
are NOT substitutes for the six fixes above. Model inference and production data
were deliberately not exercised. Dependencies outside source patches still lack
fully pinned OCI digests. Native ledger replay follows upstream bounded retention
(1000 terminal rows), not unlimited historical backfill; do not delete native
ledgers/outboxes during upgrade. Legacy pre-wire-mapping lost acknowledgements
still need receiver-receipt review as explained below.

## Critical delivery correction (2026-11-05, supersedes earlier validation)

The original 40 tests missed a real protocol violation: evidence AUTOINCREMENT
was incorrectly sent as each target's generation/sequence. The old schema-only
receiver oracle did not enforce the SQL ledger. Do not treat those tests as proof
that a mixed Provider/Connection/Definition/Run queue could drain.

The outbox now commits an immutable wire_reports mapping before network I/O:
local evidence sequence -> kind, target_ref, per-target wire sequence, disclosed
tool ref, full arguments and expected payload digest. New targets start at 1;
each target advances independently. Replays preserve observed_at, idempotency key,
generation/sequence and every argument across restart and lost acknowledgements.
Only an exact typed receipt marks the corresponding local evidence row delivered.
An OS file lock covers allocation, transmission and acknowledgement across processes;
the lock releases on process exit without a timed lease that could overlap a send.
SQLite transactions are short and do not hold a database write lock during HTTP.
This assumes one local filesystem outbox, not a distributed/network-filesystem lock.

Acknowledged legacy rows seed their historical wire numbers without rewriting them.
An old-version send whose response was lost before this mapping existed cannot be
reconstructed reliably; inspect that receiver receipt before upgrading such an
in-flight outbox. Never delete/reset the receiver ledger to conceal a conflict.

MCP now initializes, sends notifications/initialized and carries negotiated protocol
and server session headers. The local HTTP fixture rejects calls missing those
headers. Actual Contexture SystemAPI discover/open over the real OC ResidentRole
also drives report_refs in a new contract test (not invented disclosure JSON).
Full OC composition with the shared installed Contexture currently fails on unrelated
Team ExplicitSchemaTool version skew; the focused real ResidentRole compilation
avoids that unrelated import, not the actual disclosure implementation.

New real ResidentApplication + SqlResidentReportRepository tests cover 17 mixed
events across three jobs and two runs per job, independent Run 1->2 transitions,
restart, wrong/lost ack on local row 5 / wire sequence 2, and two spawned delivery
processes. Product imports exist only in tests, not mock runtime source.

Offline startup audit found and fixed bootstrap replacing all MCP headers and
losing Contexture-Select (which prevented role profile validation). It now preserves
headers and explicitly selects the custom model provider. Agent image source is made
world-readable at build time for owner-UID startup and the WebUI source volume;
there is no ninth root/preparer service. Existing stale named source volumes still
require owner inspection on upgrades; this change neither deletes nor resets them.
Eight-container entrypoints, environment/mount wiring and actual role profile
contracts are tested offline. Image build, upstream WebUI, runtime UID access,
live MCP authorization and inference are NOT certified without host integration.

All corrections in this follow-up are confined to hermes/. No OC/storage/ops or
other-domain edits, deployment, live credentials, data migration, commit or push.

Final follow-up regression: original 40 + 6 new tests = 46 PASS in 36.468s,
exit 0, using hermes/tests/run_separation.py via the isolated bridge test task.
Editor diagnostics for modified delivery/client/bootstrap/new test modules: none.
Shared interactive terminal output was unreliable; its silent diff invocation is
not counted as a verified diff-check result. No container was started or built.

## Changed files (this agent only)

- hermes/mcp_client.py; hermes/reported.py; hermes/reporting.py
- hermes/conversation_reporting.py; hermes/resource_agents/service.py
- hermes/resident_sender.py; hermes/native_reporting.py
- hermes/patches/agent/0003-native-metadata-reporting.patch; hermes/build/agent/source.lock.yaml
- hermes/mock_runtime.py; hermes/mock_bootstrap.py; hermes/mock_job.py
- hermes/mock/operate.py; hermes/mock/locks.yaml; hermes/mock/INTEGRATION.md
- hermes/mock/facade.py; hermes/mock/preflight.py; hermes/mock/migrate.py
- hermes/tests/test_bridge_completion.py; hermes/tests/run_separation.py
- hermes/tests/check_native_patch.py; hermes/tests/check_generated.py
- hermes/instances/cron/backend.py; hermes/instances/cron/domain.py
- hermes/instances/cron/jobs.py; hermes/instances/cron/run_now.py
- hermes/instances/cron/service.py
- hermes/instances/cron/system_jobs/scripts/cron-runtime-audit.py
- hermes/instances/cron/system_jobs/scripts/idea-top3-message.sh
- hermes/instances/information/client.py; hermes/instances/information/officer.md
- hermes/tests/test_separation.py; ops/tests/test_external_agent_separation.py
- ops/environments/core.yaml; ops/deploy/oc.py
- ops/source_manager.py; ops/generate_runtime.py; ops/compose/stack.yml (generated)
- ops/deploy/provision_information.py; ops/deploy/provision_notebook.py

Other agents' changes outside this scope were observed in this shared worktree
and were neither edited nor reverted by this agent.

## Offline and owner-operated commands

From repository root, using a Python with PyYAML:

- `python hermes/mock/operate.py plan`: five roles, source locks, materialization keys.
- `python hermes/mock/operate.py render`: standalone Compose YAML on stdout.
- `python hermes/mock/operate.py migration-plan`: non-destructive ordered cutover plan.
- `python hermes/mock/operate.py build --confirm-runtime`: fetch pinned sources,
  apply existing locked patches via source_manager, build only mock image tags.
- `python hermes/mock/operate.py up --env-file /private/mock.env --confirm-runtime`.
- `python hermes/mock/operate.py verify --env-file /private/mock.env --confirm-runtime`.
- `python hermes/mock/operate.py stop --env-file /private/mock.env --confirm-runtime`.

Runtime commands in this historical handoff had not been executed. Render uses absolute read-only Hermes
artifact mounts; no OC private modules, database, Contexture or team profile mounts.
Current render declares thirteen services: the earlier eight plus five direct dependencies.
External router/gateway/Omnigent remain unchanged. Mock bridge network is independent.
Existing five native Homes must be owner-copied offline with original data retained.
Do not run two Cron writers against the same Home. No automated deletion/migration.

## Public identities and configuration

Required: HERMES_MOCK_STATE_ROOT (absolute, separate from original OC storage),
HERMES_OC_BASE_URL, HERMES_OC_MCP_URL, HERMES_MODEL, HERMES_MODEL_BASE_URL,
HERMES_MODEL_API_KEY, HERMES_<ROLE>_OC_TOKEN and HERMES_<ROLE>_API_KEY for
CONVERSATION/CRON/INFORMATION/TEAM (Notebook was retired, ADR 0151). Tokens are existing ordinary identities,
not generated privileged registry entries. Old ops provision_information/notebook
fail before reading any env file. No API_SERVER_KEY shared with OC product.

Optional: HERMES_MOCK_AGENT_IMAGE/HERMES_MOCK_WEBUI_IMAGE isolate update tags;
HERMES_IDEA_TOP3_REF is an owner-confirmed public operation ref.
Required per-role HERMES_<ROLE>_PROVIDER_ID names an independently registered
agent-reported Provider bound to that ordinary role principal. Declare only its
native.<role> offer ceiling. Public operation refs are discovered/opened at runtime;
HERMES_REPORT_REF is no longer used. Authorization failures retain pending evidence.
Unconfigured report endpoint retains durable pending evidence. Missing Idea Top3
public operation blocks that existing job rather than invoking an internal worker.
All five copied/new Homes are bootstrapped with the same explicit model/base URL,
environment-referenced model key and ordinary MCP identity. The original Home is
not mounted or modified; profiles, sessions, jobs and other native files are preserved.

## Existing Resident reporting API (no new receiver)

Sender walks contexture_discover/open disclosed Resident roles and selects the
existing providers/report-observation, automations/definitions/report,
automations/runs/report, connections/report-observation tools by role/name. Their
actual refs are never synthesized. kind selects one API with its existing arguments.
Existing receipt kind/target_ref/sequence/payload_digest must match the precise
public schema digest before local durable acknowledgement. Per-instance queue,
stable observed_at, ordered delivery, replay key and Provider binding survive restart.
Missing permission, wrong receipt or lost response leaves the oldest item pending.
The private provider-reported envelope is local storage only, not an OC wire schema.

Resources report discovered capabilities, MCP connection, runs with token counts,
native Cron/Team definition inventory. No prompts/outputs/credentials egress.
Conversation now hooks the actual locked native _set_run_status implementation.
Queued/running/approval/terminal transitions become metadata-only evidence; session
IDs become private native definition IDs, usage only admits bounded token fields.
It never opens transcript/output/error/credential fields for reporting. Adjacent
equal snapshots are suppressed durably while approval -> running cycles remain.
Gateway and WebUI native API in-process paths both load the source hook. Independent
reporter delivers the same queue. Passive connection health is not OC MCP readiness.

## Main-agent integration boundaries and remaining blockers

- Core runtime selection no longer contains Hermes, mandatory model keys or cron
  hook. Existing source lock declarations remain for packaging consumers; mock
  loads its own lock list using the identical SourceLock key and build path.
- OC app/runtime and distribution source ownership must remove residual Hermes
  mounts/images/imports; intentionally not edited by this implementation agent.
- Product core n8n/information-connectors fragments, features and probes are removed.
  Retained upstream source lock discovery is not a runtime selection or hidden option.
- Historical ops selftest_deploy_plan/provision tests assert the old mandatory
  Hermes contract and need owner-coordinated migration; new targeted separation
  tests exercise current core plan and in-memory generator without writing artifacts.
- Real native upstream runtime API compatibility, network identity/authorization,
  model execution, Docker builds, persisted live job cutover and full production
  tests remain unverified. No Contexture materialization was required or performed.
- Source Git commits and patch hashes are locked; overlay apt/npm/pip dependencies
  remain inherited existing unpinned dependencies, not a reproducible OCI digest.
- Existing schedules/Inbox/Tasks are not deleted. Model-consuming system schedule
  reconciliation is not run automatically by core; owner can invoke existing
  reconcile script only inside the independent Cron container after review.

## Validation

Latest targeted separation + Information/Notebook/Conversation clients: original
29 plus 11 new regressions = 40 tests PASS, 11.934 seconds, exit 0 (final rerun). Includes actual
Resident four-method schema/receipt oracle, opaque discovery, fake HTTP private
login/native turn, CSRF/origin/content/size rejection, copy preservation/staleness,
five-model configuration, snapshot cycles and source preparation CRLF/rename.
All three upstream patches apply to the exact locked tarball. Actual native function
fixture execution and class binding checks PASS (no model/agent instantiated).
Six actual core artifacts regenerated/byte-verified; core stack contains no Hermes
or n8n services. Hermes/ops AST and limited git diff --check PASS.
Latest generated core stack SHA256: 64200802829cc69ba2c1063bde402e6adf723a27d27bd8ae7cb34db8a0528cd5.
This consumes current other-owner fragments without editing those fragment sources.
Offline mock plan executed successfully; Git diff --check passed. HEAD unchanged.
Initial broad discovery was interrupted by another shared-terminal command; it is
not counted as a pass. SQLite ResourceWarnings identified in the 25-test run were
fixed by closing every connection. A strict 25-test rerun passed but existing
Conversation HTTPError fixtures emit destructor ResourceWarnings (404/429);
final normal-mode 29-test rerun passed without SQLite connection warnings.
No Docker, production/paid model, secrets, source acquisition or deployment tests.

## Actual private runtime entry and owner copy commands

The generated Compose contains mock-facade (loopback 8788 by default), serving the
actual absolute HERMES_MOCK_UI_DIST directory. Build the separate frontend artifact
with VITE_API_BASE=/api; it must share the facade origin, not OC origin/cookies.
Set HERMES_MOCK_ORIGIN to the exact dedicated HTTPS origin (or localhost:8788 for
local-only testing), plus HERMES_MOCK_PASSWORD (24+ chars). Browser opens that origin,
logs in through the private browser prompt as user owner, then receives a dedicated
HttpOnly/SameSite=Strict cookie. Login/API POST requires exact Origin and JSON;
CSRF does not depend on OC cookie or referrer. /api/assistant/{capabilities,sessions,
turns,runs/...} routes only to this mock Conversation native API with its private key.
Native SSE flows only to the authenticated browser, not to OC/reporting storage.
No OC context/body/credential injection. Upstream WebUI remains independently
available on loopback 8787 with its own HERMES_WEBUI_PASSWORD (24+ chars).
Neither address has been deployed or started by this change.

Owner migration commands (run once per role, use absolute paths):

  python hermes/mock/migrate.py preflight --role cron --source-type state --source /old/cron-state --destination /new/mock/cron --manifest /private/cron-copy.json
  python hermes/mock/migrate.py copy --manifest /private/cron-copy.json --confirm-manifest-sha256 <preflight-digest> --writers-stopped

Direct dependency state uses the same safety contract:

  python hermes/mock/migrate.py preflight --direct-component langbot --source /old/langbot-data --destination /new/mock/langbot --manifest /private/langbot-copy.json
  python hermes/mock/migrate.py preflight --direct-component rsshub-poller --source /old/rsshub-state --destination /new/mock/rsshub-poller --manifest /private/rsshub-copy.json

Preflight creates only the new private manifest, not destination data. Copy requires
the reviewed manifest digest and explicit stopped-writers assertion, creates absent
destination exclusively and verifies source/destination hashes and permissions.
Old data is never removed/moved/overwritten. Stale source, existing destination,
escaping symlink, unknown special file or incomplete prior copy fails closed.
Safe Home-relative/container-Home symlinks and internal hardlinks are preserved;
manifested stopped-runtime Unix sockets are omitted rather than forged. Failed copies
remain for owner inspection, never auto-cleaned. Live SQLite/cron/gateway writers
must actually be stopped by owner; --writers-stopped is not process proof.
Credential filenames/hashes are private manifest metadata; do not publish it.

Select the actual source shape explicitly. Conversation only accepts `--role
conversation --source-type home`: native config/sessions/jobs stay directly under
`/new/mock/conversation`. For cron/information/notebook/team, prefer `--source-type
state` when migrating an existing resource state root: `home/`, `receipts/` and
`workspaces/` are copied together without renaming or losing receipts. A standalone
old native Home uses `--source-type home`: it is copied into `/new/mock/<role>/home`,
with new empty sibling receipts/workspaces (only when no old resource state exists).
Do not pass a state root as a Home or vice versa. Private preflight requires the
actual config at the runtime mount location; missing config is not auto-created.
Existing destination, nested state/Home mismatch and symlink Home fail closed.

The private launch file must be a regular non-symlink file with no group/other
permissions. Only its single non-interpolating parse supplies Compose values;
shell credentials, UID/GID, project, image/state overrides and Compose controls
are not inherited. UID/GID default to 1000 only when absent from this file.
All ambient Docker configuration is rejected; the command pins the local Unix
socket with an empty private Docker config, never a saved/remote context.
Copied Home `.env` and `.op.env` are preserved. Conflicting launch values cause a
secret-free failure before config rewrite. Explicit mock mode bypasses upstream
dotenv/external-secret/managed-env mutation, reload cleanup and profile secret
scope precedence on every reload; it does not delete old credentials.

No data migration command was executed. Existing jobs/sessions remain untouched.
Five ordinary registered identities and provider IDs, independent copied/new state,
chosen model config and actual dist are required before mock up. Preflight rejects
shared identities/IDs, missing artifact/Home/password and credential-bearing URLs.
If OC storage root is supplied, overlapping mock state is rejected explicitly.

## Remaining live-validation gates (not missing receiver implementation)

This agent changed only Hermes/ops files (including its source lock and generated
ops outputs); OC App/storage/distribution/frontend assembly remains other owners.
Live Provider registration must be agent-reported, bound to the corresponding
ordinary principal, with declared native.<role> ceiling. No permissions are granted
from claimed evidence. Successful local fake API/schema checks do not prove public
MCP admission or production receiver durability after the other agent's assembly.

Native hooks observe concrete runs from the time this source is running; they do
not invent old terminal executions or upload historic transcripts. Old Home/Run
content stays native. A historical backfill needs separately reviewed native receipt
metadata availability, not an invented GET list-runs endpoint (upstream has none).
The passive Conversation reporter checks availability only; run evidence comes
from the patched native function, not from idle/health/token guesses.

Docker image builds, source-volume UID/read permissions, upstream WebUI startup,
private HTTPS routing, destination ownership and actual five-role runtime tests are
deployment-host checks. No model inference, live OC write, copy, container start,
commit or push was performed. Overlay npm/apt/pip versions remain inherited from
existing images; source commits/patches are locked, not full OCI dependency digests.

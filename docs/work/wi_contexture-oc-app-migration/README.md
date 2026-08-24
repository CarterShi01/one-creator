---
doc: plan
title: Contexture oc_app migration ledger
status: done
owner: one-creator
workitem_ref: workitem://one-creator/wi_contexture-oc-app-migration
harvest: ["design: Contexture Roles and Tools are the OC App application model"]
---

# Contexture `oc_app` migration ledger

This directory is a temporary migration accounting surface, not a runtime
registry.  A capability may advance only with the corresponding fixture,
consumer conclusion, cutover route, and evidence recorded in
`capabilities.yaml`.

## Frozen starting point — 2026-08-22

- one-creator revision: `3942d860` (`handoff(2026-08-22-contexture-domain-migration-planning): 001 dev 交接子领域迁移规划`)
- Contexture revision: `ff8f443` (`refactor(case-study): rebuild oc-goal around Contexture controllers`)
- runtime used for the new application checks: Python 3.12.3, uv 0.11.20, local Contexture `0.6.0`
- frozen DomainSurface catalog: 11 domains, 53 operations, 28 resources, 18 object shapes; receipt: `tools/migration/baselines/oc-app-domain-surface.json`
- `capabilities.yaml`: all 81 catalog operations/resources at `discovered`.  Coverage is complete; characterization and cutover are deliberately incomplete.

## Existing baseline failures (not caused by `oc_app`)

Before any legacy writer route changed, these commands were run against the
starting revision:

```bash
python3 tools/verification/agent_interface_gate.py offline --report-dir /tmp/oc-contexture-baseline
bash brain-mcp/run-selftests.sh
```

The first stopped at `domain-surface-drift`: `.gen/domain-surfaces.v2.json`
was stale against `DomainSurfaceCatalog`.  The complete Brain self-test run
ended `FAILED` with exactly `selftest_domain_manifests.py` (`DomainSurface
release drift`) and `selftest_mounts.py` (41 passed, 3 failed).  These are
baseline defects; the migration must not regenerate the catalog or alter
mount configuration merely to make its own receipt green.

## Current, isolated `oc_app` receipt

### First-class application acceptance

For the current functional-migration scope, the required acceptance is the
eleven peer `oc_app` Roles, not every retained historical Brain/Cockpit/Runner
facade.  Run:

```bash
uv run python tools/migration/check_oc_app_first_class.py
```

It compiles the actual application root, runs each Role's direct contract
tests, and rejects production imports from the legacy domain roots.  It is the
deletion gate for the migrated application code; declaration truth (YAML,
Markdown, Storage) remains in its existing authority rather than becoming a
data-migration requirement.

```bash
uv run python -m oc_app.tests.check_goal_domain
uv run python -m oc_app.tests.check_architecture_domain
uv run python -m oc_app.tests.check_infra_domain
uv run python tools/migration/check_goal_objectdb_differential.py
uv run python tools/migration/check_project_objectdb_differential.py
uv run python -m oc_app.tests.check_project_intent_domain
uv run python -m oc_app.tests.check_project_intent_use_cases
uv run python tools/migration/check_project_intent_objectdb_differential.py
uv run python -m oc_app.tests.check_workitem_model
uv run python -m oc_app.tests.check_workitem_repository
uv run python -m oc_app.tests.check_workitem_use_cases
uv run python -m oc_app.tests.check_brain_workitem_bridge
uv run python -m oc_app.tests.check_workitem_domain
uv run python tools/migration/check_workitem_objectdb_differential.py
uv run python -m oc_app.tests.check_team_domain
uv run python -m oc_app.tests.check_team_write_domain
uv run python -m oc_app.tests.check_notebook_adapter
uv run python -m oc_app.tests.check_notebook_domain
uv run python -m oc_app.tests.check_desk_use_cases
uv run python -m oc_app.tests.check_activity_use_cases
uv run python -m oc_app.tests.check_memory_use_cases
uv run python -m oc_app.tests.check_memory_work_unit_domain
uv run python -m oc_app.tests.check_brain_memory_bridge
uv run python -m oc_app.tests.check_brain_notebook_bridge
uv run python -m oc_app.tests.check_brain_desk_bridge
uv run python -m oc_app.tests.check_architecture_infra_differential
uv run python -m oc_app.tests.check_brain_architecture_infra_bridge
uv run python -m oc_app.tests.check_team_consultation
uv run python -m oc_app.tests.check_brain_team_bridge
uv run python -m oc_app.tests.check_application_root
PYTHONPATH=brain-mcp uv run python brain-mcp/tests/selftest_disclosure_resources.py
uv run contexture check
uv run contexture list
python3 tools/migration/oc_app_baseline.py --check
python3 tools/migration/oc_app_ledger.py --check
python3 tools/migration/oc_app_all_application_ledger.py --check
```

All commands above pass.  The Goal checks use temporary SQLite files, so they
do not open or mutate the configured production Object DB.  The differential
fixture writes with legacy `ObjectRows`, reads and CAS-updates with the new
Repository, then reads again with `ObjectRows`; it proves row-format
interoperability, not a writer cutover receipt.

The default Contexture application compiles 11 peer Roles, one Skill, and 71
Tools.  Its command Controllers include all currently cut-over Project Intent,
Team, Memory, and WorkItem operations; Host policy/approval/audit and runtime
ports remain explicit Channels rather than hidden imports from Brain Managers.

Goal has cut over all seven Resource addresses. The new presentation reads the
same central Object DB through `ObjectDbGoalRepository`; Brain continues to
supply constructive egress projectors and the founder check, so security policy
has not been copied into the domain. The ContextPack and SessionEnvelope use
cases are also compared as complete objects to the legacy compiler on one
imported Object DB.

Architecture has a read-only declaration-view slice. Its three controllers
(`map`, `locate`, and one-hop `impact`) read the generated architecture model
directly through an `oc_app` infrastructure adapter; they do not import the
legacy Manager or create a writable system-model authority.

Infra now has the equivalent read-only declaration slice: its `query` tool
preserves the overview, directed graph traversal, expectation projection, and
procedure-gap computation over the existing YAML authority and Team catalog.
No Infra YAML writer was moved or added.

Project follows the same temporary-DB differential: legacy `ObjectRows` writes
the `project` and `project_member` representation, the new Repository reads and
CAS-updates it, then legacy code reads the result again.  A legacy row without
`components` is intentionally interpreted as the established all-enabled
default, while an explicit components declaration remains strict.

The Project Resource index and individual declaration now use that Repository
through the Brain bridge. Their parity fixture covers both founder and partner
scope, including absence of a private project and the partner egress shape.
`repo://` document reads now use the Project document adapter as well. Its
materialized-workdir lookup and authenticated project scope remain Brain
injections; UTF-8 budgeting and traversal prevention are adapter behavior and
have a direct handler test. Project Context/Session now use migrated
ContextPack/SessionEnvelope use cases; their project-scope guard and subject
egress projection remain Brain injections, and their complete outputs are
compared to the legacy compiler. The Project resource facade is consequently
marked `cutover` in the all-application account.

WorkItem now has the same temporary-DB interoperability receipt, including the
legacy-normalized `execution_policy.tool_policy` document.  `oc_app` owns
aggregate reads, UUID5 request identity, deterministic Work Unit construction,
cross-domain Project/Goal checks, editable-field CAS, append-only ledger,
planner provenance and runtime binding.  Brain retains scope/visibility,
Backlog/lease/Runner ports, public error envelopes and mutation audit, but its
public create/update/accept/cancel/ledger paths now delegate to the corresponding
`oc_app` use cases through the explicit bridge.  Their runtime side effects are
tested through injected Backlog/Artifact/receipt/retirement ports; the generic
`workitem://` resource remains planned and intentionally unregistered.

The document registry, Artifact Index validation, closeout gate and harvest
vocabulary are now direct `oc_app` model contracts.  Work Unit templates,
validator, indexer and administrator scaffolder are now owned by
`docs/adr/{templates,scripts}`; their 26-case selftest and the Storage seam
exercise that new location without importing `project.workitem`.  The explicit
test-store branch of Brain wiring also invokes the OC App root-card saga rather
than loading the old Manager.  The remaining `project/workitem` retirement
slice is therefore limited to legacy manifest-schema/Manager test fixtures and
their equivalent OC App receipts, not an Hermes workspace runtime dependency.
This is a reclassification of contract ownership, not a file move: execution
evidence stays a Brain host port and Memory remains the physical Work Unit
authority.

Project Intent has a legacy-row differential proving the physical mapping of
promoted `project`, `id`, `kind` and `revision` columns.  The five read tools,
both resources, create/patch/link and lifecycle transitions now cross the
explicit Brain bridge to `oc_app` graph use cases.  Brain continues to own the
project scope gate, founder-only visibility, MCP error envelope and approval
context; every explicit write consumes the Records-owned one-use binding before
entering the `oc_app` command.

Team resolves the established Role/Resource YAML authorities with the same
selector precedence as the legacy manager.  Its Brain read resources and
hand-written facade use the migrated use cases.  The `team_upsert` facade now
delegates its YAML parsing and typed role/resource declaration writes to the
comment-preserving, whole-document-validated `oc_app` writer; Brain retains
the explicit-human approval and mutation-audit envelope.

All five `team://` Resource handlers now also call the migrated Team use cases
through the Brain bridge. The Resource self-test invokes each registered
handler and compares its parsed result with the legacy URI surface (roster,
one role, project surface, scoped surface, and project × hand candidates).
The Team YAML files remain the single declaration authority.  The host-bound
writer performs comment-preserving text surgery, whole-document schema
validation, injected cross-file validation, rollback, and roster-projection
refresh as one boundary; the Brain facade supplies its approval/audit context.

Notebook has a lazily opened Markdown/Git adapter with isolated-vault tests.
Its Capture controller now carries every legacy capture field (including author
and context metadata), while Brain remains the owner of the external mutation
envelope.

Desk's port is deliberately backed by Storage's principal-scoped Desk
authority.  Its read/write controllers are part of the default Application
root; Brain supplies the authenticated principal, audit sink and mutation
contract for its public facade.  No Desk controller accepts a caller-provided
principal.

Activity now has typed LWW telemetry objects, a central Object DB adapter, and
an Activity Role whose clock is supplied by its host channel.
The receipt proves its new presence, candidate, project-activity, panorama, and
overview projections against the legacy pure API. The Role is present in the
default Contexture application, including the read-only `activity-query`
controller. Its panorama projection requires an explicit
`activity_panorama_facts` channel (Infra seats, Work facts, and Team
placements); the running Probe/Runner/Brain facade remains responsible for
producing those authenticated runtime facts and the production server clock.

All four Activity host tools now call `oc_app` through the explicit Brain bridge.
For `activity_beat`, `activity_scan`, and `activity_dismiss`, the host still owns
the authenticated-principal mutation envelope and audit receipt, while the
bridge resolves the current principal and passes the server clock into the new
Object DB use cases. `activity_query` also receives host-owned Infra-seat,
live-work, and Team-placement facts for its cross-boundary projection; the
default Contexture controller exposes the same query contract through its
explicit facts channel.
The one-release `work_runner_heartbeat` / `work_runner_nodes` compatibility
surface uses the same injected bridge ports for beat, presence and schedulable
projection; it retains only the legacy wire shape plus Work-owned kick water
marks, not a second Activity store or `ActivityManager` fallback.

Storage recovery has a repository-level receipt in
`storage/storage-ops/selftest_object_db_backup.py`: it writes an actual
`oc_app` Activity aggregate, creates and verifies a SQLite backup, restores to
an empty target, and reads the aggregate through a fresh `oc_app` repository.
Desk/provider snapshot and durable Git backup drills remain separate Storage
receipts. These are local recovery proofs, not production observation evidence.

Memory is now fully cut over at its MCP facade: project/global Markdown append
(including compact, locked ADR ingestion), work-unit open/write/read/list,
full-text search, and disposable cache export all cross `oc_app` repositories
and use cases.  The adapters retain Markdown as truth and treat the optional
index as derived; a broken index falls back to a deterministic filesystem scan.
Brain still owns authenticated identity, project-membership visibility, WorkItem
scope, approval and public response envelopes. `learn_deposit` remains outside
this slice because it is a cross-domain Reflux workflow that also owns the
pending digest, usage telemetry, and downstream Team draft production.

Memory now has a separate `oc_app` model/repository/use-case slice over the
same Storage Catalog authorities. Its model layer contains its own stable URI
validation and does not depend on Storage internals; the adapter alone resolves
physical paths. The receipt exercises project/global authorization and durable
append formatting using an isolated Storage root. Cockpit's `memory_write` and
`memory_ingest_adr` now use the explicit bridge while continuing to derive
project scope/founder status and apply the existing explicit-human-confirmation
and audit contract.

The first real host consumer cutover is now Memory's read-resource provider:
`brain-mcp/app/memory_resources_api.py` derives visibility exactly where it did
before, then constructs the `oc_app` Memory resource adapter through the explicit
temporary host bridge. Its URI, block shape, truncation metadata, and fail-closed
scope behavior remain covered by both the legacy Brain resource self-test and a
new bridge receipt. The same receipt differentially compares the legacy and
new filesystem-search/cache results and invokes the actual Memory MCP facade.

Desk's `desk://` resource path is also cut over at the safe seam: Brain MCP
still resolves the current authenticated principal and supplies the resource
presentation, while `oc_app` creates the principal-bound Storage Desk and
executes its read use case. This deliberately leaves Desk mutation auditing in
`brain-mcp/app/desk_api.py`; no caller can choose a principal through the new
application layer.

Architecture's three queries and Infra's single graph/procedure query are now
served through the `oc_app` adapters. Before that host switch, their complete
map/locate/impact and Infra overview/traversal outputs were differentially
checked against the legacy APIs; this caught and corrected an otherwise subtle
human-readable Infra finding drift. They remain read-only declaration views.

Team has now moved the fully characterized `team_surface` and `team_resources`
Brain tools through `oc_app`: project/global roster filtering, organization
selector narrowing, routing contract and resource candidates are compared to the
legacy implementation. The ordinary `team_roster` role/detail/filter branch is
also cut over after full Role/MCP-grant/fallback differential coverage. Its
`manifest=True` and keyword-consult modes are now also cut over after Hand/tool
projection and scoring-protocol differential coverage; all `team_read.py` tool
branches now pass through `oc_app`.

## Second account: non-catalog application boundaries

`all-application.yaml` is the required second account for host systems outside
DomainSurface. Its reproducible source scan currently covers 270 first-party
boundary sources: Brain MCP hand-written facades/composition root, application
use cases (including the retained private-tunnel ingress adapter), scheduler code, Cockpit host/view consumers, Runner sources, and
operator CLIs. In addition to historical `*_api.py` names, it discovers every
Brain source that actually registers `mcp.tool`, so `team_read.py`, `dispatch.py`
and similar hand-written hosts cannot disappear from the account. It excludes third-party `node_modules`, generated browser
bundles, tests, and bytecode. Every entry is initially only *discovered*:
inventory is not proof of a migrated consumer. Characterization must identify
the exact invoked operations, target owner, cutover/rollback route, and
behavior evidence. Run `--refresh` after an intentional source-layout change;
it preserves existing decisions and makes unaccounted source drift fail
`--check`.

## Deployment acceptance receipt — 2026-08-22

The real Host was deployed from this checkout: both Brain MCP services were
recreated after rebuilding `one-creator/hermes-agent:cc` with MCP 2.0.0. Each
container mounts this checkout's `oc_app/` and sibling `../Contexture` at
`/one-creator/oc_app` and `/opt/contexture`, both read-only, and has
`PYTHONPATH=/one-creator:/opt/contexture`.

Actual streamable-HTTP MCP verification on both deployed endpoints completed
`initialize → tools/list`. The orchestrator then successfully served
Architecture, Project Intent, WorkItem, Desk and Activity reads; an expendable
`migration-acceptance-20260822` Activity heartbeat was written and read back.
The deployed process also proved `mcp=2.0.0`, 11 Contexture roots, and the MCP
compatibility contract. `board://one-creator/mine` and a WorkItem `/context`
resource were read over the live wire; the intentionally unregistered generic
`workitem://…` URI correctly returned Unknown resource.

Storage backup/restore and rollback observation are deliberately **not** used
as a blocker for this test-data deployment, by explicit product direction. No
legacy deletion has occurred, and no claim of a backup/restore drill is made.
The deployer must still run that drill before treating the Runtime/Deletion
gates as complete.

After recreating both services, retain the JSON output and exit status of:

```bash
python3 tools/migration/check_oc_app_deployment.py \
  --storage-root "$OC_STORAGE_ROOT" \
  --snapshot-root "$OC_STORAGE_SNAPSHOT_ROOT"
```

This gate is deliberately red until both containers expose the new application
from the same checkout that runs the command, expose the matching sibling
Contexture revision, and the Storage backup/activation gate is green.

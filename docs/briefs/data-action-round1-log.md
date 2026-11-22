# 数据 + 动作：第一轮实施日志

> 逐包实施记录，由各阶段执行者写成，原文保留（英文为主）。文中的 `/tmp/...` 路径是实施期间的临时目录，已不存在。
> 汇总见[交接](data-action-round1-handoff.md)。附录是实施期间使用的操作手册。

## D1 — Project Intent graph (commit bcf9225ee)

Deleted the project intent graph end to end.

**Deleted**
- Modules/code: `oc_app/modules/project_intent/` (whole), `oc_app/capabilities/project_intent/`,
  `oc_app/hosts/cli/project_intent_dream.py`, `build_project_intent_dream_command`, services wiring
  (`project_intent_repository`, `project_intent_api`, `project_intent_clock` kwarg, `project_intent_created_by_ref`,
  `project-intent://` result-ref branch), `ProjectIntentRole`, zh/en presentation, audit target scheme `project-intent`.
- MCP: Runtime Role `project-intent` + 13 Tools (14 nodes); Architecture `one-creator-business/project-intent`.
- Routes: `GET /v1/project-intent/read`, `GET /v1/project-intent/graph` (HUMAN_ROUTES 138 → 136).
- Table: `project_intent_node` via new `retired.drop.v2` (mechanism: `RETIRED_DROPS` in
  `oc_app/bootstrap/retired_schemas.py`; later packages append `retired.drop.v3`, …). Dataset `sql.intent` removed
  from `storage/core/oc-owned-resources.json`.
- Checks: `check_project_intent_{domain,graph,read_differential,repository,use_cases}`.
- Frontend: overview 「意图」 sub-tab, node drawer, `BodyReader`, CSS; `query/views/intents.ts`,
  `frontend/contract/intent.ts`, `submitIntent`/`applyIntent`/`intentRecord`/`acceptRecordSource` (dead: no caller),
  `readProjectIntentNode`, `projectIntentReadRequest`, `spaceQueries.intent`, intent types in `authority-read.ts`/
  `cockpit.ts`; surface `projects.intent-extension`, action `intent.submit`; System E2E case C013.
- Old URLs `…&extension=intent[&intent=…]` and `v=map…&ptab=intent` → project overview (route fixtures
  `retired-project-intent*`).

**Counts** Runtime MCP Role/Skill/Tool 77/67/296 (440) → 76/67/283 (426). Architecture 18/1/5 → 17/1/5.
Root Roles 12 → 11. Instruction programs 144 → 143. Migrations 39 → 40. Tables 70 → 69 (incl. ledger).

**Not deleted / notes**
- `team/HumanAgentCoIntent` profile mentions "ProjectIntent" only in prose ("do not recreate … here"); its 4 tools are
  the external `cointent` MCP binding, not the intent module. Left untouched (team packages / D9 own it).
- Baseline CREATE in `object_db.py` kept (comment added); `hermes/` legacy archives and its RETIRED list untouched.
- Plan correction: `frontend/contract/intent.ts` + `query/views/intents.ts` were the old "submit intent" (resource /
  team draft) chain, not the graph; it had no caller, so it was deleted as planned.
- `frontend/contract/consult.ts` imported `SLUG_RE` from intent.ts; inlined it (consult.ts itself has no importer).
- `chapters.direction` handbook chapter (03-direction) rewritten without intent; no surface maps to it now.

**Checks** run_checks: 146 run, failures = baseline 9 (check_single_facade_host fixed after the run; re-run passes);
removed 5 intent checks. Storage selftests by hand: relational OK, preflight OK, transactions same 4 failures as
baseline (minus one baseline error). Frontend: tsc workspace/web/client clean; workspace `npm test` 97 pass (98 − 1
deleted intent test); lint + architecture OK; web scripts 19 pass; migration check 24 Surfaces / 54 actions / 102
fixtures; check-system-e2e OK. Playwright ui-contract specs edited but not run.

PLAYBOOK updated with the drop mechanism, exact counts/places and generator results.

## D2 — Project execution workspaces (commit 53b6407ed)

**Deleted**
- Code: `oc_app/modules/project/domain/workspace.py`, `domain/binding.py`, `application/workspace.py`,
  `adapters/objectdb_workspace_repository.py`, `adapters/objectdb_binding_repository.py`; `ProjectWorkspaceAPI`
  protocol; services wiring (`project_binding_repository`, `project_workspace_repository/_api`, `_audit_workspace`,
  `workspace=` callback of `ProjectContextStorage`).
- MCP: Tools `project/list-project-workspaces`, `select-project-workspace`, `revoke-project-workspace`
  (Project Role description no longer mentions workspace bindings).
- Routes: 7 human routes `/v1/project-workspaces`, `/v1/workspaces`, `GET|POST /v1/project-workspace`, `/select`,
  `/confirm`, `/revoke` (HUMAN_ROUTES 136 → 129) and the only Client route `POST /v1/workspaces/observe`.
  `CLIENT_ROUTES` and the `client_routes` mount/authenticator were removed entirely (http_api/routes.py,
  application.py, public_surface.py, bootstrap/graph_http.py).
- Client: `oc workspace observe` verb removed from `distribution/cli/oc` (help + dispatch);
  `distribution/client/workspace_observation.py`, `distribution/client/project_root.py` (only user was the observer),
  `distribution/tests/selftest_workspace_observation.py`.
- Tables: `retired.drop.v3` = `project_execution_workspace`, `workspace_instance`, `project_binding_ticket`.
  Datasets `sql.project-binding`, `sql.workspace` removed from oc-owned-resources.json.
- Checks: `check_project_workspace` deleted; `check_project_workspace_mcp` renamed `check_project_mcp` (kept its
  create/update-project half). `check_public_surface` sanity path is now `/v1/account/hands`.
- Docs: `docs/design/20-modules/project-workspace-lifecycle.md` deleted (+ README, P-0001, work.md links);
  glossary "Runtime Placement"; topology, authorities, delivery, local-first, runtime, security, hand-installation,
  http.md, distribution/README.md.

**Plan correction** The coordinator's "nothing registers workspace_observation as a command" was wrong:
`distribution/cli/oc` had `cmd_workspace` (`oc workspace observe`) calling it. Removed that verb too, as the plan
row says ("在调用就同时删客户端那一侧"). oc.ps1 had no such verb.

**Minimal D4 part done here** `ProjectContextStorage` lost its `workspace` callback; a `project-git` target now
returns `available: false` without workspace fields, so Git-routed promotions are refused
(`check_project_knowledge_promotion` asserts the refusal instead of the Git receipt flow).

**Counts** Runtime MCP 76/67/283 (426) → 76/67/280 (423). Migrations 40 → 41. Tables 69 → 66. Declared OC-owned
tables 54 → 51. `selftest_transactions` `len(repositories)` 14 → 12 (still stale by one, actual 13).

**Checks** run_checks 145 run, failures = baseline 9, no new. Storage: relational OK, preflight OK, transactions same
4 baseline failures. distribution tests `test_product_separation`, `selftest_agent_enrollment` OK. No frontend change.
Left: `docs/codex-onboarding-runbook.md` (outside docs/design|product|handbook) still talks about Project Binding.

## D3 — duplicate project-context routes and leftover tables (commit 38d2f2ac7)

**Deleted**
- Routes `GET /v1/project-context/list`, `/read` (HUMAN_ROUTES 129 → 127). The application methods
  `list_context`/`read_context` stay (used by `list_resources`, the internal resource walker in services.py and
  checks). Frontend: `listProjectDocuments`/`readProjectDocument` (work.ts), `spaceApi.documents/.document`,
  `spaceQueries.documents/.document`, `queryKeys.space.documents/.document`; the promotion decision now invalidates
  `queryKeys.space.resources(project, "")` (what the page actually lists) instead of the dead documents key.
- Dead code: `oc_app/capabilities/context.py` (`ContextRole` + 4 Tools, never instantiated; not in the plan row but
  it is the MCP twin of the same duplicate).
- Tables: `retired.drop.v4` = `project_adoption_receipt`, `project_adoption_checkpoint`, `project_adoption_run`
  (no reader/writer anywhere). Dataset `sql.adoption` removed.
- `project_member` read path: `SqlAccountProjects.list_projects` no longer adds `members` (no consumer of that key).

**NOT deleted: table `project_member`** — `frontend/client/host/scripts/windows-apply-update.ps1`,
`windows-field-upgrade.ps1` and `mac-apply-update.sh` list it in `DurableTables`; the INSTALLED (old) app runs its
own copy of the script and flags any durable table whose post-update count is missing (`-1 < count`) as a
regression → the update fails/rolls back. Dropping it would break the 系统 › update path for every installed
client. Comment added above `PROJECT_SCHEMA_SQL`; it stays in dataset `sql.project`.
**Same trap for D10:** `work_board` is in the same DurableTables list — D10 must not drop it (or must first ship an
update script without it and wait until every client runs that script).

**Counts** MCP unchanged (76/67/280). Migrations 41 → 42. Tables 66 → 63. Declared OC-owned tables 51 → 48.

**Checks** run_checks: failures = baseline 9, no new. Storage: relational OK, preflight OK, transactions same 4.
Frontend: tsc workspace/web/client clean; workspace npm test 97 pass; lint OK; web scripts 19 pass; migration
24 Surfaces / 54 actions / 102 fixtures.

## D4 — document policy and the 「项目 Git」 target (commit acc0e5d88)

**Fixed promotion rule (new)** An approved promotion is always written to
`project://<slug>/context/<genre>/<path>` = `projects/<slug>/documents/<genre>/<path>` — exactly the old default
`project-resource` location. `promotion_target(project, genre, path)` in
`oc_app/modules/project/policies/knowledge_promotion.py`; `promotion_decision` lost its `target` argument.
Documented in `docs/design/20-modules/knowledge.md` §2. Approve = write + `applied` (no `approved` resting state
for new rows).

**Deleted**
- `domain/document_policy.py`; `Project.document_policy` (a `before` validator drops the key from stored rows);
  `commands.replace_document_policy`; `ProjectApplication.get/replace_document_policy`, `resolve_document_target`,
  `record_knowledge_promotion_receipt`; `ProjectKnowledgeApplication.record_receipt`; `application_manifest`
  (policy fn + model field; stored key dropped on read); `ProjectContextStorage` `policy` param, `resolve()`,
  `external-listing`, project-git routing, `enabled/location` on collection entries; navigation source no longer
  copies `enabled/location`; services planning-closure `external` key.
- MCP (7 Tools): `project/resource/{document-policy,resolve-document,update-document-policy,record-knowledge-receipt}`,
  `work/root-task-execution/root-task-result/project-knowledge/{document-policy,resolve-document,record-knowledge-receipt}`.
  Instructions rewritten (re-pinned): `project`, `project/resource`, `.../project-knowledge` (now states the fixed
  target and `expected_target_etag`); runtime-authored-inventory programs updated (text + sha).
- Routes: `GET|POST /v1/project-documents/policy`, `GET /v1/project-documents/target`,
  `POST /v1/project-knowledge/receipt` (HUMAN_ROUTES 127 → 123).
- Frontend: `ResourcePolicy` (「长期文档保存规则」), the external-listing 「项目 Git」 reader, the 「等待 Agent 写入 Git」
  manifest block, 「项目 Git」/「未启用」 labels in listings (workspace, project-directory, mobile-next);
  `projectDocumentPolicy/updateProjectDocumentPolicy/projectDocumentTarget`, `spaceApi.documentPolicy/
  updateDocumentPolicy/documentTarget`, `spaceQueries.documentPolicy`, `queryKeys.space.documentPolicy`; contract
  types `ProjectDocumentLocation/GenreDocumentPolicy/ProjectDocumentPolicy(View)/ProjectDocumentTarget`; CSS.
  Action `project.documents.policy-update` (action-inventory + surfaces.yaml); ui-contract policy mock; System E2E
  case C012 (spec step + coverage-manifest row). No page/URL removed (panel lived inside projects.content).
- `storage/storage-ops/selftest_final_files_review.py`: two resolver tests deleted (they had already broken in D2
  on the `workspace=` kwarg — this selftest is not in run_checks). Dataset `files.project-native` removed.
- Docs: knowledge.md, context.md, portfolio.md, glossary (Project Document Policy), cockpit.md, handbook 11 + 15.

**Kept** `propose-knowledge`, `list/get-knowledge-promotion(s)`, `decide-knowledge-promotion`, HTTP
`/v1/project-knowledge/promotions|promotion|decision`. `KnowledgePromotion.target_location` still accepts
`"project-git"` so pre-2026-11 rows load; approving one raises "propose again"; reject works.

**Counts** Runtime MCP 76/67/280 (423) → 76/67/273 (416); programs 143 unchanged. No migration. Actions 54 → 53.

**Checks** run_checks: failures = baseline 9, no new. Storage relational/preflight/final_files_review OK,
transactions same 4. Frontend: tsc workspace/web/client clean; workspace npm test 97; lint OK; web scripts 19;
migration 24 Surfaces / 53 actions / 102 fixtures; check-system-e2e OK. Playwright specs edited, not run.

## D5 — knowledge-sync bindings, schedules and Coverage (commit 6248b6f22)

**Deleted**
- MCP Tools `reconciliation/list-sync-bindings`, `put-sync-binding`, `set-sync-binding-state`; `request-reconciliation`
  lost `binding_ref`; `list-sources` description now "List target Projects and your recent runs." Role instructions
  rewritten (steps 2–7: no Coverage, no Schedule output, no SyncBindings) and re-pinned; all five `_NAVIGATION` spans
  unchanged. Architecture `one-creator-business/reconciliation` boundary text no longer says Coverage (re-pinned).
- Routes `GET /v1/reconciliation/bindings`, `POST /binding`, `/binding/state`, `/binding/trigger` (HUMAN_ROUTES 123 → 119).
- Module: `SyncBinding`, `CoverageCheckpoint`, `ScheduleCandidatePolicy`, `TargetPolicy.schedule_candidate`,
  `ReconcileScope.coverage`, `ReconcileRun.binding_ref`, state `needs_rebase` (never written), operation owner
  `schedule` / action `create_schedule`; service `list_bindings/put_binding/set_binding_state/trigger_binding`,
  `_new_target`, `_committed_checkpoints`; repository `coverage/finalize/binding/list_bindings/put_binding` (terminal
  runs now go through `put_run` + change event); facade/ports trimmed; overview no longer returns `bindings`.
  Dedupe by Coverage is gone: re-uploading identical content makes a new plan with the same deterministic
  operation, and applying it dedupes on the existing Project artifact / Team draft idempotency key.
- Tables via `retired.drop.v5` = `reconcile_binding`, `reconcile_coverage`. **Mechanism extended**: a
  `RETIRED_DROPS` entry may carry a third item, the NAME of SQL to run before the drops (kept a string so the tuple
  stays `ast.literal_eval`-able for `selftest_oc_owned_preflight`, whose unpack is now `for _, names, *_prelude`).
  Needed because `reconcile_run.binding_ref REFERENCES reconcile_binding`: with `foreign_keys=ON` SQLite refuses even
  NULL-key inserts into a child whose parent table is gone ("no such table"), and dropping a referenced parent with
  rows fails. The prelude (`RETIRE_BINDING_AND_COVERAGE_SQL` in `modules/reconciliation/adapters/schema.py`) rebuilds
  `reconcile_run` without `binding_ref` and `reconcile_plan`/`reconcile_operation_receipt` (children dropped first so
  no cascade fires; renames rewrite the FKs), strips `binding_ref`/`schedule_candidate`/`scope.coverage` from run
  docs with `json_remove`, and does not carry over binding-triggered, schedule-target or `needs_rebase` runs.
- Frontend: binding list + pause/revoke (`setBindingState`, action `sync-binding.state`), schedule checkbox/Cron
  form, Coverage picker and coverage counts; contract types `SyncBinding`, `SyncBindingRequest`,
  `ReconciliationCoverage`, `binding_ref`, `schedule_candidate`, `needs_rebase`, `create_schedule`; CSS; route param
  `binding` (kept legacy-only in `ROUTE_PARAM_ORDER`; new fixture `retired-knowledge-sync-binding` → knowledge page);
  mobile review no longer labels `create_schedule`.
- Docs: portfolio §2, modules map, cockpit.md, handbook 10/11/15; design README regenerated (also picked up D4's
  knowledge.md summary).

**Kept** runs, exact plans, receipts, request/get/decide/resume, `list-sources` (projects + runs; `agents`/`sources`
still always empty, left for S3), `candidate_coverage` on run/plan (it is the plan's evidence list and part of the
stored plan digest, not the Coverage table). 自动化 untouched. Neither table is in the client DurableTables list.

**Counts** Runtime MCP 76/67/273 (416) → 76/67/270 (413); programs 143 unchanged; `_NAVIGATION` spans unchanged.
Migrations 42 → 43. Tables 63 → 61. Preflight declared count unchanged at 48 (reconciliation tables are not in
oc-owned-resources.json). Actions 53 → 52; route fixtures 102 → 103.

**Checks** run_checks: failures = baseline 9, no new (failing tails identical to D4 except timings). Reconciliation
checks rewritten (contract: re-upload dedupe + no-evidence upload; target-versions: terminal `put_run` under hold).
Storage: relational OK, preflight OK, transactions same 4. Frontend: tsc workspace/web/client clean; workspace npm
test 97; lint OK; web scripts 19; migration 24 Surfaces / 52 actions / 103 fixtures; check-system-e2e OK.
Playwright specs edited (fixtures, smoke, mobile-independent), not run.

## D6 — Agent › 外部 Agent page (commit 2866475b2)

Frontend only; no backend, query or contract code deleted (all still used).

**Deleted**
- `frontend/workspace/src/surfaces/agent/provider-surface.tsx`, `provider-observation-surface.tsx`; the 「外部 Agent」
  tab in `agent-surface.tsx`; navigation child `agent-providers`; `ProviderObservationSurface` export (had no renderer).
- Surface `agent.providers`: frontend-core surfaces table, resolver, `MOBILE_SURFACES` (now 5), `route.ts`
  surfaceParamKeys; `surfaces.yaml` entry (its legacy_match folded into `agent.connections` plus
  `v=agent&agent_view=providers`); handbook map (`handbook.ts`, `core.spec.ts`).
- Playwright: `web/ui-contract/provider-observations.spec.ts`, the layout "Provider observations" test, a11y entry,
  desktop-workspace scenario; System E2E case C015 (spec step + coverage-manifest row; J02 note updated).

**Moved / kept**
- `automationHref` (used by 自动化 › 定时) moved into `schedules-surface.tsx` as a local function.
- `team-acquisition.tsx` (Team › 能力建设) embedded `<ProviderSurface />` — embed removed (that page goes in D8).
- Kept: `residentApi.connections` + `["resident","connections"]` key (phone `MobileAgentSurface`,
  `information.queries.ts`), all resident routes/contract. `provider_target` stays legacy-only in `ROUTE_PARAM_ORDER`
  (and in `web/src/pwa/policy.js` ROOT_VIEWS, harmless).

**Redirects** `v=agent&agent_view=providers[&provider_target=…]`, `v=chat`, `v=act`, `v=assistant[&assistant=chat]`,
`assistant_target` → `/?v=agent` (Agent 与连接). Five route fixtures repointed (`agent-providers` →
`retired-agent-providers`). Side effect: in the Cockpit on the mobile platform the Agent branch disappears (no Agent
surface is mobile any more); the phone app's own Agent tab is unchanged. navigation test updated.

**Docs** handbook 00/08/10/15, cockpit-floorplan-system-v1 (mobile list 5 faces), frontend README (nav line).

**Checks** run_checks: failures = baseline 9, no new (tails identical except timings). Frontend: tsc
workspace/web/client clean (includes ui-contract specs via tsconfig.node); workspace npm test 97; lint OK; web
scripts 19 (product-provider-separation test rewritten); migration 23 Surfaces / 52 actions / 103 fixtures;
check-system-e2e OK. Playwright specs edited, not run.

## D7 — Team capability optimisation / SkillOpt (commit 5412ba825)

**Deleted**
- Code: `oc_app/modules/team/providers/skillopt_sleep/` (whole), `adapters/learning_filesystem.py`,
  `adapters/ops_filesystem.py` (`JsonTeamOpsRepository`), `application/ops_ports.py`, `domain/ops.py`;
  `SqlTeamOpsRepository`, `SqlLearningRepository`; `TeamOpsApplication` lost every SkillOpt method and field
  (it is now only `acquisition` + `executions`, removed entirely in D8); `TeamOpsAPI` trimmed; services wiring
  (SkillOpt provider, `provider_home("skillopt-sleep")`, `team.operations` exports).
- MCP (14 nodes): Role `team/ops/operate` + Skill `operate-team-routines` + Tools `list-providers`, `list-runs`,
  `get-run`, `list-routines`, `create-routine`, `disable-routine`, `restore-routine`, `run-routine-now`;
  `team/ops/develop/{submit-taskset,list-tasksets,run-skill-evolution}`, `team/ops/govern/promote-run`.
  `team` root instruction re-pinned (no `/operate`), its `_NAVIGATION` lost the operate span (144 → 143 spans).
- Routes (13): `/v1/team/ops/providers`, `/overview`, `GET|POST /tasksets`, `GET|POST /runs`, `/run`,
  `/run/promote`, `GET|POST /routines`, `/routine/{disable,restore,run}` (HUMAN_ROUTES 119 → 106).
- Records: `retired.drop.v6` drops no table; its prelude `team:RETIRE_SKILLOPT_RECORDS_SQL` (in
  `modules/team/adapters/sql_state.py`) deletes `oc_team_record` rows of kinds run/routine/promotion/taskset and
  the never-read learning_task/learning_batch/recommendation. `KINDS` stays (the team.v1/v2 migration SQL is
  generated from it); new `RECORD_KINDS = (draft, acquisition, suggestion)` guards `load()`. The legacy offline
  importer (`adapters/migration.py`) now needs only `drafts`; `ops`, `learning`, `taskset:*` sources are accepted
  and ignored. RETIRED_DROPS entries may have an empty table tuple (works with all selftests).
- Storage: `provider.skillopt-sleep.home` (layout.yaml), dataset `team.taskset-export`.
- Dependency: `skillopt` from pyproject.toml, Dockerfile, uv.lock (hand-pruned: skillopt + 15 packages only it
  pulled: azure-core/identity, msal(-extensions), openai, jiter, httpx, httpcore, h2/hpack/hyperframe, numpy,
  openpyxl, et-xmlfile, sniffio). `deployment/product-source-manifest.json` keeps `skillopt` in
  `forbidden_dependencies` (a guard, harmless).
- Checks: `check_team_ops`, `check_skillopt_sleep_provider` (removed from the two storage-ops team batch lists).
- Frontend: page 「能力优化」 (`RunLens`, surface `team.learning`, nav child `team-learning`), the 「已有能力优化 ·
  SkillOpt」 panel of 能力建设, ProviderStrip, the 「机器候选」 column of 治理; `operationsApi.submitTaskset/
  runEvolution/promoteRun/createRoutine/changeRoutine` + request types; `/v1/team/ops/overview` read (`team_ops`
  source) in assemble/space/team views; contract `TeamOps*` types; 7 actions in action-inventory; Playwright
  fixtures/smoke tests for SkillOpt; System E2E cases C061, C062 (J07 spec + coverage-manifest).
- Redirects: `v=team&team_area=learning`, `v=map&kind=team&lens=run` → `/?v=team` (fixtures `retired-team-run`,
  `retired-team-learning`).
- Docs: collaboration.md §3 (cron cleanup note: SkillOpt routines live in host crontab / Windows Task Scheduler,
  run `python -m skillopt_sleep`, must be removed by hand), cockpit.md, handbook 00 + 12.

**Not deleted / notes**
- Permission `team.optimize` (account/authorization domain, out of scope) still says 「运行 Team Ops、Skill 演化和例程」;
  it still gates acquisition (until D8) and `submit_draft` (reconciliation).
- `docs/runbooks/team-discovery-workbench.md` still mentions SkillOpt; it is the acquisition runbook, D8 handles it.
- `TeamOpsApplication.list_providers` went with the operate Role in D7 (its only real provider was SkillOpt).

**Counts** Runtime MCP 76/67/270 (413) → 75/66/258 (399). Programs 143 → 141. `_NAVIGATION` spans 144 → 143.
Migrations 43 → 44 (tables unchanged 61). HUMAN_ROUTES 119 → 106. Actions 52 → 45, Surfaces 23 → 22, fixtures 103.

**Checks** run_checks 143 run: failures = baseline 9 + `check_team_domain` (asserted the operate child; fixed and
re-run OK after the run). Baseline-failure tails unchanged. Storage: relational OK, preflight OK, layout OK,
team_usage only its baseline failure (`test_explicit_database_override…`), transactions same 4. Frontend: tsc
workspace/web/client clean; workspace npm test 97; lint OK; web scripts 19; migration 22 Surfaces / 45 actions /
103 fixtures; check-system-e2e OK. Playwright specs edited, not run.

## D8 — Team capability construction and the governance page (commit 45b5fd47d)

**Deleted**
- Code: `modules/team/application/acquisition.py`, `application/ops_service.py` (`TeamOpsApplication`),
  `api/ops.py` (`TeamOpsAPI`), `adapters/acquisition_filesystem.py`, the whole `modules/team/providers/`
  (`discovery/`, `capability_checks.py`, `capability_registry.py` — the executor registry was always empty);
  `SqlAcquisitionRepository`; `TeamApplication.construction_drafts` (+ facade). `services.team_ops_api` is gone
  (and `_team_target_receipt`, delivery/target receipt hooks); `graph_http._CATALOG_CHANNELS` lost `team_ops_api`;
  `http_api/changes.py` no longer matches `acquisition_id`/`routine_id`/`taskset_id` keys.
- MCP (19 nodes): Roles `team/ops/discover` (+ Skill + 8 Tools) and `team/ops/develop` (+ Skill + 6 Tools) — both
  empty after removal; `team/ops/govern/promote-capability`. `team` root re-pinned ("沿 ops 的 inspect/govern 渐进披露"),
  `_NAVIGATION` 143 → 141 spans. `team/ops` description now "inspecting and governing".
- Routes (15): `/v1/team/ops/acquisition-sources`, `GET|POST /acquisitions`, `/acquisition`, `/acquisition/{control,
  refine,search,import,stage,check,change,target-validation,submit,close,promote}` (HUMAN_ROUTES 106 → 91).
- Records: `retired.drop.v7` (no table) prelude `team:RETIRE_ACQUISITION_RECORDS_SQL` deletes kind `acquisition`;
  `RECORD_KINDS = (draft, suggestion)`. Legacy importer ignores `acquisition:*` sources too. Datasets `team.ops`,
  `team.tasksets`, `team.acquisitions`, `team.learning` (legacy import files nobody imports now) removed from
  oc-owned-resources.json (preflight still OK).
- Packaging: `docs/reference/team-sources/sources.yaml` no longer in the product package (manifest, staging check,
  source-absent check); the docs/reference directory itself is kept as research material.
- Checks: `check_team_acquisition`; `test_product_provider_separation` discovery test; product_runtime_probe
  discovery assert. `check_team_domain`, `check_personal_runtime_profile`, `test_resource_stream` (fixture path now
  `/v1/team/drafts`), `check_http_api` updated.
- Frontend: `team-acquisition.tsx/.css`, `team-operations.tsx` (BuildLens, ReviewLens incl. 结构体检), `team-versions.tsx`,
  `query/acquisition.api.ts`, `contract/team-acquisition.ts`; `OperationShell`/`useTeamAction` in team-shared; dead
  operations CSS; surfaces `team.build`, `team.governance`; nav children (团队 now has only 「角色与能力」); action
  `team.draft-decision` (surface gone); resource-change key `team-acquisitions`; Playwright smoke/a11y/layout/desktop
  specs; System E2E cases C060, C063 (J07 now only C064).
- Route: `team_area`, `team_task`, `lens` are legacy-only; `v=team` always drops them; fixtures `retired-team-build`,
  `-review`, `-health`, `-governance`, `-view-lens` → `/?v=team`.
- Docs: deleted `docs/runbooks/team-discovery-workbench.md` (only history docs linked it); collaboration.md §3
  (drafts + kept graph history/revert interface, removal note, corrected "approval = commit + publish"), modules.md,
  cockpit.md, cockpit-floorplan-system-v1.md, handbook 00 + 12 (new 「改变团队」 section).

**Kept / notes**
- Draft backend unchanged: create/list/get/review-draft-graph/decide/dispatch/status (MCP + HTTP), `submit_draft`
  (reconciliation), `/v1/graph/status|history|diff|revert` — no page uses graph history/revert now (S6).
  `operationsApi.reviewDraftGraph/decideDraft` and graph queries stay in the query layer; mobile review still decides.
- **System tab touched minimally:** 系统 › 文件 linked team history entries to 「在团队治理中查看版本」
  (`team_area=governance`); it now links 「打开团队 →」 `/cockpit?v=team` (files.spec updated).
- `TeamApplication.capability_material` kept (generic declaration-body reader; tests use it).
- `submit_draft` still accepts `team-construction:` sources (system-E2E seed and an external check use it).
- `e2e/system/seed.py` still seeds the J07 pending draft (now only visible on mobile review).
- Desktop has no page to approve a Team draft any more (only MCP `team/ops/govern` and mobile review).

**Counts** Runtime MCP 75/66/258 (399) → 73/64/243 (380). Programs 141 → 137. `_NAVIGATION` spans 143 → 141.
Migrations 44 → 45 (tables 61). HUMAN_ROUTES 106 → 91. Surfaces 22 → 20, actions 45 → 44, fixtures 103.

**Checks** run_checks 142 run: failures = baseline 9, no new; baseline tails unchanged. Storage: relational OK,
preflight OK, layout OK, team_usage only its baseline failure, transactions same 4.
`deployment/tests/check_product_staging.py --contexture-source vendor/contexture` passes. Frontend: tsc
workspace/web/client clean; workspace npm test 97; lint OK (4 baseline warnings); web scripts 19; migration 20 Surfaces /
44 actions / 103 fixtures; check-system-e2e OK. Playwright specs edited, not run.

## D9 — Team external tool forwarding (commit d9365586b)

**Deleted**
- Code: `oc_app/capabilities/team/external_mcp/` (binding, catalog, curated bindings, proxy Tool, 8 frozen
  contracts incl. the unreferenced `lark.json`, 8 generated proxy modules), `capabilities/team/tools/`
  (`docs.py`, `browser.py`, `github.py`, dead `ROUTES`/`allow_lists`), `capabilities.access.agent_gateway()`,
  `platform/connectors/agent_gateway/channel.py` + `errors.py`, `platform/connectors/gateway.py`
  (`configured_gateway`); `OcApplicationRuntime` no longer builds/opens a gateway (the `gateway=` kwarg is gone);
  `Profile.mcp_bindings`; `tools/team/sync_mcp_contract.py`; `substrate/tool_access/gateway/targets.yaml`;
  `ops/tests/selftest_agentgateway_optional_secrets.py` (guarded binding backend credentials; removed from
  run_separation_integration, agent_interface_gate, run_stage1_final_verification); `check_external_tool_channel`.
- MCP (120 nodes): all 116 forwarding Tools under architect, code-reviewer, code-reviewer-codex, dev, dev-codex,
  devops, frontend, pm, qa, security, HumanAgentCoIntent (4 cointent Tools), windows-vps-operation children;
  Roles `team/windows-vps-operation/{browser,windows-ui,computer-use}` and member `team/mcp-canary` (py + md).
  Pins for those 4 programs removed; `_NAVIGATION["team/windows-vps-operation"]` (3 spans to the removed children)
  removed — the member's prose still mentions them (prose kept as instructed). No other pin changed.
- Capability manifest: `connectors` section and `_connector_projection` removed (no reader anywhere).
- Gateway: `generate_gateway_config.py` renders only `static-routes.yaml` (`/cto`); `config.yaml` regenerated
  (all `/bindings/*` routes gone); gateway README rewritten.
- Tests: `check_team_domain` (no bindings, no mcp-canary), `test_graph_managed` bind_tool case now reuses
  `team/ops/inspect/get-role`, `cold_runtime` helpers lost `gateway=`; wire-baseline pruned of every team ref not
  in the role map (incl. 3 stale `team/ops/govern/*learning*` refs from before round one).
- System E2E C064 now discovers architect's Skill `write-design-doc` (architect has no Tools any more).
- Docs: capabilities.md, composition.md, handbook 14, docs/TODO.md (canary item marked done),
  docs/windows-vps-build-runbook.md (header + §6 marked retired).

**Kept / notes (out of scope or compatibility)**
- **系统 › 外部工具** keeps working: `ExternalToolsProjection` + `ExternalToolStatusRegistry` (+ `contracts.py`
  they type against) stay in `platform/connectors/agent_gateway/`; runtime and services build the registry with
  no bindings, so `/v1/system/external-tools` returns `count: 0` and the page shows its existing empty state
  「没有声明外部工具 / Team 当前没有 McpBinding」. No frontend change. Its evidence footer still says
  "Team McpBinding + runtime registry" (system tab text not touched).
- `ProfileDescriptor.mcp_bindings` / `McpBindingDescriptor` and the `mcp_bindings` key of stored
  `oc.profile-metadata/v1` (graph_team schema, ExpertCompose annotations, source_pack) kept — always empty —
  because stored managed-graph metadata requires the field.
- Members keep `connectors` labels (shown as their MCP resources), skills and prose.
- Deployment layer untouched: `ops/compose/stack.yml` and `oc_app/runtime/compose.yaml` still pass
  `OC_GATEWAY_URL/TOKEN` (now unused by OC), `ops/deploy/provision_external_tools.py` still provisions the gateway
  token and the Cointent token, the agentgateway compose file and `substrate/tool_access/providers/*` leaves
  (github, playwright, lark) and the `github-mcp`/`playwright` rows in `tools/architecture/contracts/system/
  owners.yaml`, team usage collection (`gateway_usage.py`) — all candidates for round 2.
- Playwright fixture for the System external-tools page still mocks two bindings (system page test, unchanged).

**Counts** Runtime MCP 73/64/243 (380) → **69/64/127 (260)**. Programs 137 → 133. `_NAVIGATION` spans 141 → 138.
Architecture 17/1/5 unchanged. No migration, no route change (HUMAN_ROUTES 91).

**Checks** run_checks 141 run: failures = baseline 9 + `test_graph_managed` (bind_tool fixture pointed at the
deleted `team/dev/read-file`; fixed, full module re-run OK). Baseline tails unchanged. Storage: relational,
preflight OK; team_usage, transactions = baseline. `check_product_staging` passes (69/64/127). Frontend: tsc
workspace/web/client clean; workspace npm test 97; lint 4 baseline warnings; web scripts 19; migration 20 Surfaces /
44 actions / 103 fixtures; check-system-e2e OK. Playwright not run.

## D10 — scattered leftovers and two actions (commit 1506e0e63)

**Deleted**
- Team usage ledger: `modules/team/adapters/{usage,usage_sweep,usage_migration,gateway_usage,otel_usage}.py`,
  `domain/usage.py`, `application/operations.py` (`TeamOperationsApplication`), hosts `cli/team_usage.py`,
  `workers/team_usage.py`, `workers/team_otel.py`; `bootstrap/operations.build_team_operations` (+`_team_role_counts`).
  `sql_usage.py` is now only the baseline `usage.v1` SQL. Tables `oc_usage_event/cursor/status/authority` via
  `retired.drop.v8`. Owner import / `owner_storage` / `personal_owner_bootstrap` / product probe / team SQL fixture
  no longer know dataset `usage`. Writers outside the app: cron line removed from `reconcile_host_cron` managed
  block and added to `LEGACY_PATTERNS` (next reconcile drops it); `substrate/observability/telemetry_ingest`
  (otel-ingest compose unit) deleted with its core.yaml unit/probe/required env, startup-catalog row, owners.yaml
  row, `.env.example`, deployed_units rows `usage-sweep`/`otel-ingest`; `ops/generate_runtime.py` and
  `tools/infra/gen_system_view.py` re-run (the view also lost stale Prefect/Omnigent rows from earlier removals).
  `learning_heartbeat.sh`/`health_paths.py` now watch only the Storage backup (message instruction text updated).
  Agent machines that set Claude Code `OTEL_*` exporters to :4318 must remove them by hand (noted in integrations.md).
- Suggestion sets: CLIs `team_suggestions.py`, `project_suggestions.py`, `suggestion_projection.py`,
  `team/api/project_suggestions.py`, `project/application/suggestions.py`, `SqlSuggestions`,
  `build_project_suggestions_writer`; `RECORD_KINDS = ('draft',)`; legacy importer ignores `suggestions:*`.
  Rows are NOT deleted (see durable-table note below). learning_task/learning_batch/recommendation were already
  gone in D7.
- Storage registry: datasets `sql.usage`, `team.suggestions`, `project.suggestions`, `usage.*`, evidence groups
  `usage`/`suggestions`, plan `usage`; layout stores `ledger.usage`, `project.suggestions` (preflight requires every
  store to be referenced; layout 27 → 25 stores). storage-ops selftests trimmed (`selftest_team_usage` keeps the 9
  Team tests, `selftest_suggestion_writers` deleted, final_files/final_sql review, verify batches, path boundary).
- Work: `TaskPublication` no longer carries `ReadTaskContext` (removes `work/task-execution/task-result/read-context`
  and `work/root-task-execution/root-task-result/task-result/read-context`; instruction says to read through the
  execution Role, re-pinned); `move_task` unreachable completion-evidence `elif` removed (done = `approve` at scope);
  routes `POST /v1/work/tasks/update`, `POST|GET /v1/work/comments`, `POST /v1/work/dispatch/sweep` (HUMAN_ROUTES
  91 → 87) and query paths `GET /v1/work/ready|graph|records` (+ graph_http `_QUERY_PATHS`), `task_records`.
  Frontend: `taskRecordPage`, `TaskRecordPage`, mutation action `comment`.
- Actions `work/next`, `agent/overview` (declaration + procedure, pins, fixture ids); `agent` root instruction no
  longer names `overview` (re-pinned). check_actions passes (12 actions); check_http_api counts 3 / 12.
- Frontend: 「机器上的定时」 block in 工作 › 项目自动化; Team `CapabilityObject`/`CapabilityProvenance` + roleMap
  query + CSS (Role page resource buttons all open `team-resource:`; old `v=team&obj=skill:|tool:` now canonicalise
  to `team_view=skills|tools&team_item=…`, fixture `retired-team-skill-object`); shell 「…已隐藏」 screen,
  `SurfaceWorkspace.enabledComponents` prop, `componentForSurface`, `AccountSettingsLink` (only user).
  actions.spec fixture now uses agent/inventory 「盘点」. handbook 09 (schedules line), design integrations/http/
  task-automation-api/authorities/runtime/glossary, TODO.md note.

**Not deleted / plan corrections**
- `work_board` writer KEPT: `work_task.project` and `work_task_lease.project` REFERENCE `work_board(project)` with
  `foreign_keys=ON`, so dropping the `INSERT OR IGNORE` breaks every Task creation with a Project. Removing it needs
  a rebuild of the Work tables (round 2). Table also in DurableTables.
- `POST /v1/work/tasks/upgrade-profiles` KEPT: no frontend/MCP caller, but it is the only way to clear an
  `upgrade_required` dispatch block; delete it only together with a replacement (S4 action).
- `GET /v1/work/tasks` kept (resource-change stream uses it). Root vs ordinary execution Roles still both carry
  list/read/append-notes and write/append-result (structural, 10 context Tool nodes for 5 implementations).
- Autopilot machine schedules (`/v1/work/dispatch` machines[].schedules) are now shown nowhere in OC; the data/type
  stay.
- **Hazard found (D7/D8):** client update scripts fail when a DurableTables count DECREASES
  (`after < before` in windows-apply-update.ps1:182 and siblings). `oc_team_record` is listed; D7/D8 preludes
  DELETE run/routine/…/acquisition rows, so a client that had such rows will roll back its update. D10 therefore
  does not delete suggestion rows. Needs a decision before release (e.g. ship scripts that tolerate the shrink).

**Counts** Runtime MCP 69/64/127 (260) → 69/62/125 (256). Programs 133 → 131; `_NAVIGATION` unchanged.
Migrations 45 → 46. Tables 61 → 57 (incl. ledger). Declared OC-owned tables 48 → 44. HUMAN_ROUTES 91 → 87.
Surfaces 20, actions 44, route fixtures 103 → 104.

**Checks** run_checks: failures = baseline 9 (after fixing check_http_api action counts). Storage: relational,
preflight, team_usage (9 tests), final_files/final_sql review, validate_layout OK; transactions same 4. Ops
selftests deploy_plan, startup_catalog, host_cron OK; personal_owner_bootstrap OK; check_product_staging passes
(69/62/125). Frontend: tsc workspace/web/client clean; workspace npm test 97; lint 4 baseline warnings; web scripts
19; migration 20 Surfaces / 44 actions / 104 fixtures; check-system-e2e OK. Playwright not run.

## Coordinator fix after D10 (row counts of durable tables)
The client update scripts reject any drop in a durable table's ROW COUNT, not only a missing table. D7/D8 migrations
(retired.drop.v6/v7) deleted rows from `oc_team_record`, which is on the list. Removed both migrations (branch unreleased),
rows of retired kinds stay unread; the usage-table drop was renumbered retired.drop.v8 → retired.drop.v6.
Migrations now 44 total (round-one drops: retired.drop.v2..v6). Full run: same 9 baseline failures.
RULE for later stages: never delete rows from, or drop, a table on the durable list: area, focus, goal, message,
notification_subscription, oc_account_identity, oc_account_user, oc_scope_membership, oc_team_authority, oc_team_record,
oc_tenant, project, project_member, record, work_board, work_task, work_task_comment, work_task_dependency.

## S2 — action registry for the ribbon (commit 12119e284)

**Registry** `oc_app/capabilities/actions.py` `Action` gained `kind` ("agent"|"direct", default agent), `group`
("new"|"use"|"organize"|"review", default "use"), `hint` (Chinese hover text), `command`, `order` (int),
`available` (default True; False keeps a declaration out of the catalog). `TARGETS = ("", project, task, agent,
member)`; `""` = the module's collection. `description`/`sentence` now default to "" (agent actions still must have
both). Validation: agent = old three rules + description required + no command; direct = `command ==
f"{module}.{name}"`, no `uses`, sentence must not send an Agent anywhere (no "OC 的", "/", "{target}"; all
registered ones are empty). `skills()` builds Skills only for agent actions, so direct ones add no MCP node.
`public()` = old six keys + `kind/group/hint/command/order` (`available` is not sent; unavailable rows are omitted).

**Catalog** `ActionCatalog.list_actions(module="", target=None, kind="agent")`. HTTP: `GET /v1/actions?module=&target=&kind=`.
`target` omitted = every place, `target=` (blank) = collection only, unknown target → 422. **`kind` defaults to
`agent`** (deliberate, plan principle 5): an installed client filters only by module/target and would otherwise
render direct actions as copy buttons with an empty sentence. The ribbon must call `?kind=all` (or `direct`).
Unknown kind → 422.

**Filter bug (新建项目 hidden)** The current `ModuleActions` shows target-"" actions only when no target is passed;
the project collection page (`ProjectIndex` in `space-surface.tsx`) never rendered `ModuleActions`, so
`project/create` never appeared. Fixed now: ProjectIndex renders `<ModuleActions inline module="project" />`.
check_actions asserts every resource module has at least one collection-level action and that
`list_actions("project", target="", kind="all")` == `[project/create]`. `actionsFor` now also drops
non-agent kinds (defensive).

**Agent actions: group / order** (titles, sentences, descriptions unchanged → no MCP text changed, no regeneration)
| ref | target | group | order |
|---|---|---|---|
| project/create | collection | new | 10 |
| project/save | project | new | 10 |
| project/organize, merge, distill | project | organize | 10, 20, 30 |
| work/plan | collection | new | 10 |
| work/tidy | collection | organize | 10 |
| work/explain | task | use | 10 |
| agent/inventory | collection | organize | 10 (design's 「全部盘点」 slot; becomes object 「盘点自己」 when S3/S4 rewrite it) |
| team/capture | collection | new | 10 |
| team/consult | collection | use | 10 |
| automation/review | collection | use (default) | 0, no hint (defaults, behaviour unchanged) |

**Direct commands → existing frontend operation** (for S5/S6 handlers; files under `frontend/workspace/src`)
| command | target / group / order | maps to today |
|---|---|---|
| `project.new-page` | project / new / 20 | No 「新建一页」 button yet (only 「新建目录」 = mkdir). Handler: name form, then `spaceApi.writeResource(slug, "project://<slug>/context/<dir>/<name>.md", body)` → `POST /v1/project-resources/write` (ProjectContent `mutate` action `write`, `surfaces/space/space-surface.tsx`) |
| `project.upload` | project / new / 30 | 「上传内容」 file input + `FileDropReview` → `mutate` action `upload` → `spaceApi.uploadResource` → `POST /v1/project-resources/upload` (only under `resources/`) |
| `project.edit` | project / organize / 40 | Reader 「编辑」/「保存」 → `mutate` action `write` with `expected_etag` → `POST /v1/project-resources/write` |
| `project.move` | project / organize / 50 | 「移动 / 归档到」 form → `mutate` action `move` → `POST /v1/project-resources/move` |
| `project.trash` | project / organize / 60 | 「回收」 / 「回收当前目录」 → `mutate` action `trash` → `POST /v1/project-resources/trash`; undo 「恢复」 → `POST /v1/project-resources/restore` |
| `project.archive` | project / organize / 70 | **No page operation**; S3 adds the page-callable archive (+pause/resume). Today only MCP `project` update |
| `project.history` | project / review / 10 | Navigate to 系统 › 文件 history: `/cockpit?v=system&system=files&path=projects/<slug>` (`surfaces/system/files-surface.tsx` HistoryPanel: `GET /v1/space/history`, restore `POST /v1/space/restore`) |
| `work.new-task` | collection / new / 20 | 「＋ 新建任务」 → `CreateTask` form → `workApi.mutate({action:"create"})` → `POST /v1/work/tasks` (`surfaces/work/work-surface.tsx`); the command palette already registers id `work.new-task` (owner `work-board`) — reuse it |
| `work.add-note` | task / new / 10 | Closest existing: lease panel 「改方向」 → `workApi.controlLease(id, "steer", note)` → `POST /v1/work/lease/control` (only while an Agent holds the Task). **No page op for an unheld Task**: D10 removed `POST /v1/work/comments` (MCP `work/add-comment` and `WorkApplication.add_comment` remain). S3/S6 must choose: steer-only, or bring back a note route |
| `work.change-status` | task / organize / 10 | Status buttons in AffairDetail/TaskDetail → `workApi.mutate({action:"move", status, expected_revision})` → `POST /v1/work/tasks/move` |
| `work.pause` | task / organize / 20 | Lease 「暂停」/「继续」 → `controlLease(id, "pause"|"resume")` → `POST /v1/work/lease/control` (`surfaces/work/lease-panel.tsx`; needs a held lease) |
| `work.stop` | task / organize / 30 | Lease 「停止」 + confirm dialog → `controlLease(id, "stop")` |
| `work.archive` | task / organize / 40 | TaskDetail 「归档」 → `workApi.mutate({action:"archive"})` → `POST /v1/work/tasks/archive` |
| `agent.connect` | collection / new / 10 | `surfaces/agent/agent-connections.tsx` 「＋ 接入 Agent」 → `setShowSetup(true)` (setup panel, no URL param yet; S6 turns it into the 「接入新 Agent」 tab) |
| `agent.rename` | agent / organize / 20 | `available=False` — no connection-scope rename exists; omitted from the catalog |
| `agent.disconnect` | agent / organize / 30 | `available=False` — one OAuth-connected Agent cannot be disconnected alone; omitted |
| `team.edit` | member / organize / 10 | **No page operation** since D8. Backend: `POST /v1/team/drafts` (create draft) → `POST /v1/team/draft-graph/review` → `POST /v1/team/draft-decision`. Query layer has `operationsApi.drafts/reviewDraftGraph/decideDraft` but no `createDraft` — S6 adds form + wrapper |
| `team.history` | member / organize / 20 | No page uses it since D8. Query layer `operationsApi.graphHistory/graphDiff/graphRevert` (`GET /v1/graph/history`, `/v1/graph/diff`, `POST /v1/graph/revert`); per member `GET /v1/graph/node-history?node_id=` has no frontend wrapper |
Not registered (right rail): 待决定, 改动记录. Not in the design, so not registered: 新建目录 (mkdir), 恢复 (restore).

**Frontend** `frontend/contract/actions.ts`: `ActionTargetKind`, `ActionKind`, `ActionGroup`, `ACTION_GROUPS`,
`ActionKindFilter`; new `OcAction` fields are optional (older servers omit them; read as agent/use/""/""/0).
`ActionTarget.kind` widened to agent/member. `actionsQueries.all()` unchanged (still agent-only default).

**Tests** check_actions: new fields, PUBLIC key set, hint ≤ 60 chars / order > 0 for the four resources, title ≤ 8
and sentence ≤ 60 kept for agent actions, direct ones have empty sentence/uses and correct command, unique
commands, `action_skills()` names == agent names per module, direct refs absent from the compiled tree, 8 new
broken-declaration cases, catalog filters (default agent-only, kind=all order, unavailable omitted, collection vs
object, bad target/kind). check_http_api: 11-key rows, `?module=project&target=&kind=all`,
`?module=work&target=task&kind=direct`, `?target=file` → 422. agent-actions.test.mjs: direct never a copy button.
Docs: design http.md §3 + table row, capabilities.md §2.

**Counts** Catalog 30 declarations = 12 agent + 18 direct (16 available). Default `GET /v1/actions` still 12.
MCP unchanged (69/62/125), no pins, no regeneration.

**Checks** run_checks: failures = baseline 9, no new. Frontend: tsc workspace/web/client clean; workspace npm test
98 (97 + 1 new); lint 4 baseline warnings; web scripts 19; migration 20 Surfaces / 44 actions / 104 fixtures.
Playwright not run.

**Notes for later stages** Titles not renamed to design wording (`project/save` is still 「存入」, design 「记下对话」;
`team/consult` 「问问团队」 vs 「问问谁合适」) — S4/S6 may change titles (client-only, no MCP impact).

## S5 — shared frontend building blocks (commit 32b37b207 on `feat/data-action-round1-fe`, not pushed)

Worktree `.../scratchpad/wt-fe` (branch `feat/data-action-round1-fe` from 12119e284; node_modules of workspace/web/client
are untracked symlinks to the main checkout — do not `git add -A` there). No existing page migrated.

**Added (frontend/workspace/src)**
- `query/views/resource-actions.ts` (pure): `ribbonActions(catalog, module, target, knows)` (collection vs object,
  direct only when `knows(command)`, Agent only with a sentence), `ribbonGroups(actions, {review})` (New/Use/Organize/
  Review, sort by order then title, empty blocks dropped; Review kept when `review: true` for the two rail buttons),
  `ribbonSentence`, `emptyStateAction`, `actionCommandId` (`action.<ref|command>`), `actionCommandDetail`,
  `actionGlyph` (plain glyph table, `•` fallback), `actionKindOf/GroupOf/OrderOf` (older rows = agent/use/0).
- `query/views/resource-review.ts` (pure): `ReviewItem` = promotion | plan | draft | question | confirm;
  `reviewFromAttention` (from `/v1/attention` items: `project.knowledge-promotion.pending` → 沉淀,
  `work.lease.waiting` → 提问, `decision.confirm === "pending"` → 确认结果; blocked/alerts are ignored),
  `reviewFromRuns` (reconciliation `awaiting_review` → 归档方案), **adapter `reviewFromSessions`** (= reviewFromRuns
  until S6 swaps in S3's session list), `reviewFromDrafts` (`pending`/`candidate`), `filterReview(items, module, target?)`.
- `query/views/resource-activity.ts` (pure): `activityFromHistory` (`/v1/space/history` rows: `projects/<slug>/…` →
  project, `work/<id>/…` → task, team commits → team, no member granularity), **adapter `activityFromAgentChanges`**
  (already maps S3's `agent.change` / `agent://<id>`), `changeNotices` (open unread `project|work|team|agent.change`),
  `markReceipts` (row at/after an unseen notice on its object = receipt), `filterActivity` (receipts first, then
  newest), `freshPaths` (「新」), `activityPath`, `actorLabel`, `whenLabel` (刚刚/今天 hh:mm/昨天/N 天前/date).
- `query/actions.api.ts`: `actionsApi.catalog` + `actionsQueries.catalog()` → `GET /v1/actions?kind=all`
  (key `["actions","catalog"]`); `all()` unchanged (agent-only, still used by ModuleActions).
- `surfaces/resource/` (exported from its own `index.ts`, not from `surfaces/index.ts`):
  - `ResourcePage({ module, target?, scope, tabs?, collection, object?, onNavigate, label })` — ribbon, strip,
    body `collection | rail` (no selection) or `narrow collection | object | rail`; rail = Review (cards) +
    Activity (receipt card on top, labelled with the action last copied on this page for that object); page
    confirm dialog and form dialog for direct handlers; registers `BUILTIN_DIRECT_ACTIONS`.
  - `Ribbon`, `CopyStrip` (已复制 ✓, sentence, 「粘贴到你的任意 Agent 里发送…」, 再复制一次, ✕; failure shows the
    text for manual copy), `NoticeStrip`, hover card (`ui/primitives` `HoverCard`, Radix Tooltip with rich content).
    Ribbon registers the selection's actions as palette commands (owner `resource-actions`, group `surface`).
  - `direct-actions.ts`: `registerDirectActions(owner, {command: handler})` (dispose restores the previous owner),
    `knowsCommand`, `runDirectAction`, context `{module, target, navigate, confirm, open, notify}`; generic
    `navigateHandler(href)`, `confirmAndCall({confirm, call, done})`; built-in `project.history` →
    `/cockpit?v=system&system=files&path=projects/<slug>`.
  - `review-rail.tsx`: `ReviewCard` + route adapters `decidePromotion` (revision from the opened detail, else
    fetched), `decidePlan` (approve_exact/dismiss with digest), **`decideTeamDraft`** (today review-graph →
    draft-decision with `review_digest`; S6 replaces the body with S3's single path), question card reads the
    lease for the question/options and answers via `workApi.answerLease`, confirm card via `hubApi.confirmWork`.
  - `resource-data.ts` hooks `useRibbon`, `useReview` (attention always; reconciliation overview only on agent;
    `/v1/team/drafts` only on team), `useActivity` (space history + `hubQueries.messages("open","change")`).
  - `empty-state.tsx`: `ResourceEmpty({title})` (sentence of the earliest Agent action + 复制这句话),
    `FreshMark({path})` (「新」 from the page's receipts). `resource-context.ts`: `useResourcePage()`.
- `app/commands.ts`: `WorkspaceCommand.detail` (palette-only, NOT in `CommandMetadata` — the host menu validator
  rejects extra keys) + `commandDetail(id)`; `WorkspaceCommandPalette` shows it.
- `surfaces/actions/module-actions.tsx` marked retired (kept for its callers until S6).
- Doc: `docs/design/30-interfaces/cockpit.md` (ribbon/rails paragraph + code anchor).

**What S6 must do per resource**
- All: render `<ResourcePage module=… target=… scope=… collection=… object=… onNavigate=…>`; build `target` as
  `{kind, id, title}` (sentence substitution uses `actionTargetLabel`); register direct handlers with
  `registerDirectActions("<resource>", {...})` in a page effect; use `ResourceEmpty` for empty collection/object and
  `FreshMark` in trees/lists; remove the old `ModuleActions` caller (then delete `surfaces/actions/`).
- Project: handlers `project.new-page` (name form → `spaceApi.writeResource`), `project.upload` (file input +
  `FileDropReview` → upload), `project.edit` (reader edit/save with etag), `project.move` (move form),
  `project.trash` (confirm → trash, undo restore), `project.archive` (`confirmAndCall` on S3's archive route).
  `project.history` is already built in.
- Work: `work.new-task` (open the existing `CreateTask` form via `context.open`), `work.add-note` (S3 task note
  route), `work.change-status` (status picker → `workApi.mutate move`), `work.pause`/`work.stop` (`controlLease`;
  stop via `confirmAndCall`), `work.archive` (`confirmAndCall` → archive). Tabs 看板 · 依赖图 in `tabs`.
- Agent: `agent.connect` (switch to the 「接入新 Agent」 tab). `target.id` for an Agent must equal the id used by
  `reviewFromSessions` (today the reconciliation `agent_ref`) and by `agent://<id>` change notices — align when
  wiring S3's session list. Activity has no history path for Agent: feed `activityFromAgentChanges` with a message
  list that includes `agent.change` (the router's 「资料变更」 type may not list it as a source).
- Team: `team.edit` (create-draft form; add an `operationsApi.createDraft` wrapper), `team.history`
  (`graphHistory`/node-history). Member-level Activity needs `GET /v1/graph/node-history` (no wrapper yet; team
  history rows carry no member). Replace `decideTeamDraft`'s body with S3's single decide path; mobile review too.
- Palette: nothing to add; the ribbon publishes the selection's actions. Old `work.new-task` (owner `work-board`)
  disappears with the old board.

**Notes / decisions**
- 「确认结果」 is read as the router's pending work confirmation (`decision.confirm === "pending"`,
  `/v1/automation/work/confirm`), the only "confirm" decision attention carries. If the design meant task
  acceptance, S6 adds a kind; the card switch is the only place to extend.
- Activity rows from `/v1/space/history` carry the principal as actor for both the person and their Agents; only
  rows covered by an Agent change notice are shown as Agent receipts, the rest read 「你」.
- Accept/Reject stay English on cards (as in the v3 mockups); group names English per design 3.2.
- Visual check not run (no page uses the template yet); S6 compares against `mock/png3`.

**Checks** tsc workspace/web/client clean; workspace `npm test` 115 pass (98 + 17 new: resource-actions 7,
resource-rails 6, direct-actions 4); lint 4 baseline warnings + architecture OK; web scripts 19 pass; migration
20 Surfaces / 44 actions / 104 fixtures. No backend change, run_checks not needed.

## Coordinator decisions after S5
- 「确认结果」 in Review = the automation hub's pending work confirmation (`/v1/automation/work/confirm`), as S5 built it.
  There is no "task result awaiting your confirmation" state in Work: an automatic task completes only through
  submit-task with evidence. The mockup's 「结果等你确认」 card was invented; the design doc is corrected in S7.
- S6 starts in the worktree before S3 lands: 项目 and 工作 first on existing routes. The coordinator merges
  `feat/data-action-round1` into `feat/data-action-round1-fe` once S3 is committed and tells S6 to wire
  archive/note/sessions/self-description/team decide.

## S3 — backend: sessions, self-description, Agent changes, project lifecycle, task notes, Team drafts (commit 969c46aea)

**New HTTP routes** (HUMAN_ROUTES 87 → 94)
| method + path | channel.operation | notes |
|---|---|---|
| `GET /v1/reconciliation/sessions?client_id=&limit=` | `reconciliation_api.list_sessions` | session records newest first; `client_id` = roster row `client_id`; omit = all |
| `GET /v1/agent/self?client_id=` | `agent_self_api.read` | one Agent's self-description; 422 without client_id for a person |
| `POST /v1/projects/pause` / `resume` / `archive` | `project_api.pause_project` / `resume_project` / `archive_project` | body `{slug, expected_revision}`; stale revision 409, illegal transition 422 |
| `POST /v1/work/comments` (201) | `work_api.add_comment` | 补充说明 `{task_id, body}`; Task need not be held; table `work_task_comment` (append only) |
| `GET /v1/work/comments?task_id=` | `work_api.list_comments` | `{project, task_id, count, comments[{comment_id, author, body, created_at}]}` for the 进展 timeline |
Changed behaviour on existing routes: `POST /v1/team/draft-decision` approve now reviews itself when no `reviewed_digest`
(single path); `POST /v1/reconciliation/request` caps `upload.content` at 64 KiB and accepts `upload.summary` (≤ 280 chars)
and `upload.session_at`; every run view carries `session` (the session record). `/v1/team/roster` gains `candidates` + `groups`.

**New MCP Tools** (Runtime 69/62/125 (256) → 69/62/128 (259); programs 131 unchanged)
- `reconciliation/list-sessions` (read; Agent without client_id lists its own).
- `agent/read-self-description` (read), `agent/write-self-description` (`skills`, `connections`, `expected_etag`; only the
  calling Agent credential writes its own page).
- Re-pinned: `agent` (role text names the two Tools), `agent/inventory` (rewritten; `uses` = the two agent Tools),
  `team/capture` (rewritten with the oc.team-graph-draft/1 example), `team/ops/govern/govern-team-change` (format + single
  approval). Descriptions changed: request-reconciliation (64 KiB, summary), create-draft, decide-draft, review-draft-graph
  (proposal_id optional now), agent/inventory description. `_NAVIGATION` unchanged.
- Generators run (seed, role map, manifest); capabilities.yaml 128 + policy rows; counts in check_routing_surface,
  check_application_root, test_graph_managed, test_runtime_instruction_reviews(_native), NEW_TOOL_FIXTURE_IDS (+3),
  inventory fixture (govern-team-change). wire-baseline NOT touched (live-only; it already lacks reconciliation/agent refs).

**Decisions implemented**
1. Session = one reconciliation run. `ReconcileRun` gained optional `requested_by {client_id,label,kind}`, `session_at`,
   `summary` (old rows load). `domain/sessions.py`: `session_view`, status pending「待你批准」(collecting/awaiting_review/
   applying/failed_retriable) / archived「已归档」(finalized with an ok write receipt) / not_archived「不归档」(dismissed, aborted,
   finalized with nothing written); raw `state` also returned. Outputs = plan's page/team-draft ops, planned|written.
   Upload ≤ 64 KiB (`MAX_UPLOAD_BYTES`), raw upload still never stored.
2. Self-description = `content/agents/<agent_key>/self.md` (space folder), `agent_key = "connection-" + sha256(client_id)[:24]`
   (same as the Work roster key for undeclared connections; every session row also carries `agent.agent_key`). Sections
   「## 会什么」「## 连着什么」, ≤ 16 KiB each, secrets redacted, CAS by etag (409 on conflict). Owned by the reconciliation
   module (`application/self_description.py`, channel `services.agent_self_api`); Tools live under the `agent` Role so
   agent actions can `uses` them. NOT added to 系统 › 文件 tree/history/export (those only know projects/team/work and the
   system tab is out of scope) — written without file history for that reason. Round 2.
3. agent/inventory: 会什么/连着什么 → self-description; schedules → resident reports as before.
4. Agent changes: resource kind `agent` (platform `_RESOURCES`, frontend `RESOURCE_KINDS`, client host resource-stream +
   diagnostics), id `agent://<agent_key>`, scope `{read_path, query:{client_id}, aggregate:true, event}` with event
   `session-archived` (run applied with a write) or `self-description`. `/v1/changes` allows agent read paths
   `/v1/agent/`, `/v1/reconciliation/`. Message type `agent.change` (producer `agent.changes`, module `agent`, low, acknowledge)
   via AgentChangeNotices for Agent-credential writes only; message scheme `agent://` allowed; message MODULES and
   automation `_MODULES` gained `agent` (attention `modules.agent`); frontend `AttentionModule` += agent. Archive decided by
   the person in the page = resource change only (no Message: a person's own act is not news, existing rule).
5. Project pause/resume/archive routes (above).
6. Team drafts: `parse_graph_draft` moved to `oc_app/modules/team/domain/graph_draft.py` (bootstrap re-exports).
   `ManagedTeamDrafts.requires_typed_drafts = True`; `TeamApplication.check_draft_body` refuses non-graph bodies at
   `create_draft`/`submit_draft` with a clear error (free-form could never be approved there). Static/no-port and the
   operator native port (explicit proposals) still accept free-form. `_decide_managed` approve: no digest or no stored
   review → propose+review, then approve that digest. MCP decide-draft keeps optional approval refs (operator native host
   without minting; test_team_graph_authoring uses them). Mobile already posts `/v1/team/draft-decision` without a digest →
   now works; fixed its crash on drafts without `targets` and its wording. Reconciliation team target: the draft body is
   now the requested change itself (`team_candidate.body`, must be a graph draft in a managed Team, checked up front via
   `team_api.check_draft_body` before any run is created); evidence count goes into `effect`.
7. `list_roster` → `candidates` (pending add_profile drafts, group 「培养中」, only for team.govern) + `groups`; never fails
   on an unavailable draft store.
8. `work.add-note` → `POST /v1/work/comments` (+ GET). Hint updated. S2 table row for work.add-note: handler =
   `workApi.addNote(taskId, body)`; timeline read `workApi.notes(taskId)`.
9. Titles: project/save 「记下对话」, team/consult 「问问谁合适」 (procedure headings unchanged).
10. `/v1/actions` default unchanged (agent only).

**Frontend (contract/query only, plus required one-liners)** `frontend/contract/agent-records.ts` (AgentSession,
AgentSessionPage, AgentSelfDescription); `agent-knowledge.ts` upload summary/session_at + run `session`; `task.ts`
TaskNote/TaskNotePage; `project-documents.ts` ProjectLifecycleAction/Result; `team-tree.ts` TeamCandidateMember/TeamRoster;
`automation.ts` AttentionModule += agent. Query: `agentKnowledgeApi.sessions(clientId)`, `.selfDescription(clientId)`;
`spaceApi.projectLifecycle(slug, action, expectedRevision)`; `workApi.addNote`, `.notes`; `operationsApi.roster()`;
keys `agent.sessions/selfDescription`, `work.notes`, `operations.roster`; resource-change `agent` → ["agent","hub"].
Outside query/contract (needed for agent changes to reach the page): `workspace/src/platform/resource-changes.ts`
RESOURCE_KINDS, `client/host/lib/resource-stream.cjs` + `diagnostics.cjs`; mobile `MobileReviewsSurface.tsx` +
`web/ui-contract/mobile-independent.spec.ts` text.

**Found / for the coordinator**
- Pre-existing bug: `ApplicationServices._credential_facts` checks `isinstance(principal.claims, dict)`, but Contexture
  always freezes claims into a MappingProxyType, so `kind` and `label` are always "" — the automation actor never
  sees `kind="agent"` and Work presence labels fall back to the client id. Not fixed (touches 自动化 behaviour); S3 uses
  a new `_calling_credential` that reads the Mapping. One-line fix when the coordinator approves.
- Pending sessions are not yet Messages/attention items, so Review (which reads `/v1/attention`) cannot list them;
  S5/S6 must read `/v1/reconciliation/sessions` (status pending) or a later stage adds a message.
- Docs: design portfolio §2.1/2.2, collaboration §3/§4, http.md table; handbook 12.

**Checks** new `check_agent_records` (Agent MCP write → person HTTP read for sessions and self-description, upload cap,
redaction, etag conflict, agent changes, agent.change message, attention module, /v1/changes visibility); extended
check_reconciliation_contract, check_http_api (notes), check_project_domain (lifecycle routes), test_graph_managed (free-form
refused, candidate on roster, approval without prior review), test_graph_http (roster keys). run_checks: failures = the 9
baseline after fixing 3 found in the run (roster candidate read on an inactive Team authority; exact roster equality).
check_product_staging passes. Frontend: tsc workspace/web/client clean; workspace npm test 98; lint OK; web scripts 19;
migration 20 Surfaces / 44 actions / 104 fixtures; check-system-e2e OK; client host resource-stream/diagnostics tests 16 pass.
No migration, no table change. Playwright not run.

## S4 — new Agent actions (commit 9d5133950)

**Added** 14 Agent actions (declaration in `oc_app/capabilities/<module>/actions.py` + procedure `actions/<name>.md`,
each a Skill under the module Role). All procedures follow the existing style; ENTRY prefix unchanged.

| ref | title | target | group/order | sentence ({target} = selected object) |
|---|---|---|---|---|
| project/create-sub | 新建子项目 | project | new 15 | 请用 OC 的 project/create-sub 在项目「{target}」下新建一个子项目。 |
| project/use | 带上开工 | project | use 10 | 请用 OC 的 project/use 读入项目「{target}」，带上它开始干活。 |
| project/plan | 拆成任务 | project | use 20 | 请用 OC 的 project/plan 把项目「{target}」要做的事拆成任务。 |
| project/organize-all | 整理全部 | collection | organize 10 | 请用 OC 的 project/organize-all 整理我的全部项目。 |
| work/take | 去领任务 | collection | use 10 | 请用 OC 的 work/take 去 OC 领一个任务来做。 |
| work/take-task | 领这个任务 | task | use 10 | 请用 OC 的 work/take-task 领任务「{target}」来做。 |
| work/split | 拆成子任务 | task | new 10 | 请用 OC 的 work/split 把任务「{target}」拆成几个子任务。 |
| agent/archive-session | 归档这次会话 | agent | new 10 | 请用 OC 的 agent/archive-session，把你（{target}）这次的会话归档到 OC。 |
| agent/inventory (moved) | 盘点自己 | agent (was collection) | new 20 | 请用 OC 的 agent/inventory 盘点你（{target}）自己：会什么、连着什么、有哪些定时任务。 |
| agent/resume | 接着上次干 | agent | use 10 | 请用 OC 的 agent/resume，接着你（{target}）上次的会话继续干。 |
| agent/organize-sessions | 整理会话 | agent | organize 10 | 请用 OC 的 agent/organize-sessions 整理你（{target}）的会话。项目：＿，时间：＿。 |
| team/hire | 招新成员 | collection | new 10 | 请用 OC 的 team/hire 帮我给团队招一个新成员。 |
| team/assign | 让它来做 | member | use 10 | 请用 OC 的 team/assign，让团队成员「{target}」来做这件事。 |
| team/organize | 整理团队 | collection | organize 10 | 请用 OC 的 team/organize 整理我的团队。 |
| team/gaps | 盘点缺什么 | collection | organize 20 | 请用 OC 的 team/gaps 看看我的团队还缺什么。 |
Existing actions, unchanged text (all sentences as in S2/S3): project/save 记下对话, organize 整理, merge 合并, distill 提炼,
create 新建项目; work/plan 规划, explain 讲讲结果, tidy 整理; team/consult 问问谁合适, capture 沉淀能力; automation/review 审阅.
Order changes only: work/explain use 10 → 20, work.add-note new 10 → 20, team/capture new 10 → 20.

**Decisions**
- One declaration has one target and refs/Skill names are unique, so the object variants are separate actions:
  `project/create-sub` (parent fixed to the selected Project), `work/take-task` (vs collection `work/take`),
  `project/plan` (拆成任务 on a Project; its procedure hands over to `work/planning/plan-work` with `project` by text).
- **全部盘点 skipped**: the registry cannot put `agent/inventory` on both collection and object. It now sits on the
  selected Agent as 「盘点自己」 (hint: send this sentence to that Agent). The Agent collection keeps only the direct
  `agent.connect`. Saying the sentence in each Agent is the way to inventory all of them (S6/S7 may add that line to
  the collection page text).
- Session actions are declared under `agent` (the Agent page's ribbon filters by module) with empty `uses`; their
  procedures open `reconciliation` (`list-sources`, `list-sessions`, `request-reconciliation`) and `project`/`work`
  by name. Archive = Agent lists the plan, on consent calls `request-reconciliation` (`selector {kind: upload}`,
  `target_policy {project_ref}`, `upload {name, summary ≤280, session_at, content ≤64 KiB}`, stable idempotency key);
  the procedures forbid calling `decide-reconciliation` — the person approves in the Agent page's 待决定.
  organize-sessions refuses to start without a project + time range, skips sessions already submitted, caps at 20,
  one plan per session.
- team/hire writes an `oc.team-graph-draft/1` `add_profile` draft (target_scope/kind `role`, hand from list-hands);
  team/organize uses `update_profile` / `update_skill` drafts; team/gaps and team/assign write nothing.
  team/assign opens `team/<member>` and follows its instructions.
- work/take uses `next-task` (automatic Tasks), falls back to `ready-tasks` + `claim-task`; both take actions tell
  the person the Task and plan before starting and show results before `submit-task`.
- Not added: design 5.4 member 「给它加能力」 (not in plan 八).

**Counts** Runtime MCP 69/62/128 (259) → 69/76/128 (273). Programs 131 → 145. `_NAVIGATION` unchanged. Catalog
44 declarations = 26 agent + 18 direct; default `GET /v1/actions` 12 → 26. No route/table change.
Regenerated: pins (14 new, existing unchanged incl. agent/inventory), seed, role map, manifest; NEW_FIXTURE_IDS +14;
counts in check_routing_surface, test_graph_managed, test_runtime_instruction_reviews(_native); check_actions
(catalog per place) and check_http_api (work 6, default 26, project collection create + organize-all).

**Checks** run_checks 142 run: failures = baseline 9, no new. check_product_staging passes (69/76/128).
No frontend change (Playwright `web/ui-contract/actions.spec.ts` mocks the old inventory row; harmless). Docs left for S7.

## S7a — documentation: ADR, design corrections, current docs, round-two backlog, skeletons (commit 6c3d08bda)

**ADR** `docs/adr/0167-data-and-actions-are-the-one-abstraction.md` from the draft, corrected against this log: one action
table (no separate data-type table; `target` "" = collection), `available=False`, one declaration = one place (object
variants are separate actions), `/v1/actions` default kind=agent / ribbon `kind=all`, session = reconciliation run (64 KiB,
not stored), self-description path, `agent://` resource change + `agent.change` message only for Agent-credential writes,
free-form team drafts refused + single approval path, durable tables (`project_member`, `work_board`, `oc_team_record`)
neither dropped nor row-deleted, resident backend kept, real counts (MCP 440→273, routes 138→94, tables 70→57), frontend
lands with S6. Index regenerated (`gen-adr-index.py`).
**Validator fixes (all introduced earlier in round one):** ADR 0143/0144 `design_refs` named the deleted
`project-workspace-lifecycle` chapter (removed from both lists — frontmatter only); `design-branches.yaml` still listed
module `project-intent` (removed); `hand-installation.md` said 「都已删除」 (history-narrative gate); `collaboration.md`
used Skill without a glossary link.

**Design brief** `data-action-outside-in-design.md`: new section 「实施后的更正（2026-11-22）」 at the top, 18 items
(Review 确认结果 = automation work confirmation; 全部盘点 / 给它加能力 not registered; `project/create-sub`,
`work/take-task`, `project/plan`; resident backend kept; durable tables; `/v1/actions` default; rename/disconnect
unavailable; sessions; self-description; agent changes; team drafts; fixed promotion target; project lifecycle routes;
task notes; real deletion sizes; titles; scale; Autopilot schedules shown nowhere). Body untouched.

**Current docs** design: capabilities §2 (target meaning, per-module action table, 44 = 26 agent + 18 direct, kind
default), http (reconciliation request/decision, draft-decision, roster rows), collaboration §3/§4 (team and agent
actions, end-state wording), portfolio (lifecycle routes, project actions, no workspace binding), work (new 「动作与补充说明」
section), cockpit (current-page table rows without intent/Provider, which pages show agent buttons today, new section
「资源页模板（设计目标）」 — lands with S6), floorplan (intent rows), end-state rewording of 「已于 2026-11 删除」 in
knowledge, integrations, runtime, authorities, work. product P-0001: Project/Workspace terms, capability rows (project,
knowledge, team) + new row 「从页面把一件事交给 Agent」; README wording 意图 → 目标、决策. handbook: 04 (project buttons),
07 (work buttons), 08 (table of buttons per page; Agent-only sentences said in the Agent), 10 (inventory → self-description,
not visible in 系统 › 文件), 11 (archive-session / organize-sessions → plan in 知识同步; no Git), 12 (team buttons, drafts,
candidates not shown on the page), 15 (Team row). Handbook describes the CURRENT (pre-S6) pages only.

**Backlog** `data-action-round2-backlog.md`: header note; new 「〇、第一轮实际结果」 (0.1 counts table, 0.2 per package,
0.3 22 new items R1-1…R1-22 with evidence); 28 table rows prefixed 「**第一轮实际：…**」 where reality differs
(e.g. 02-3 work_board kept, 02-16 only 2 nodes removed, 01-2 project_member kept, 03-5.2-1 fixed, 08-A4 resolved).
Section 十二 statistics left as the pre-implementation estimate (stated in the header).

**Skeletons** new `docs/briefs/oc-data-action-inventory/10-skeletons-after-round1.md` (09 untouched; README row added),
generator `scratchpad/gen_after_round1.py`: routes from `HUMAN_ROUTES` (94), tables from a freshly migrated database
(57, plus B2: 36 CREATE statements whose table does not exist after migration — retired drops and `*_next` temp names),
Runtime MCP 69/76/128 (273) from the role map, actions from `ACTIONS` (44).

**Checks** `validate-adr.py` (strict) rc=0 (was 5 errors on this branch before S7a); `selftest_doc_lifecycle` PASS;
`selftest_current_system_docs` OK; `check_current_system_docs` PASS (67 documents); `check_newcomer_acceptance` OK;
gen-adr/design/work indexes in sync (`docs/README.md` regenerates without the local-only firewall runbook — reverted, not
ours); `frontend/web` script tests 19 pass (incl. build-handbook). No code touched.

## S6 — the four resource tabs on the resource template (branch `feat/data-action-round1-fe`, not pushed)

Commits (worktree `.../scratchpad/wt-fe`): f9ae0bbca 项目 · 60fd9775e merge of feat/data-action-round1 (S3 + S4) ·
96106a9c1 项目 归档 (S3 route) · 10598394a 工作 · 402086629 Agent · e4ce44f47 团队 (+ docs).

**项目** (`surfaces/space/project-page.tsx`, `.css`) Collection = project tree as one indented list (目的, status,
「有新改动」 from receipts), search (`q`) and tag chip. Object = 概况 (目的, 状态, 上级, 任务 counts → 工作, 标签, 类型) +
内容 (lazy directory tree of the whole content: 笔记/资料/six genres, page body with MarkdownView, in-place editor,
semantic search 「在这个项目里搜索」, 新建目录, 回收 receipt with 恢复). Narrow collection reuses `ProjectDirectory`
(AccessibleTree). Handlers: new-page (name form → write), upload (file picker → the existing FileDropReview confirm via
`cockpit-files-dropped`, also desktop drops), edit (opens the editor; save with etag), move (form), trash (confirm →
trash, undo), archive (`spaceApi.projectRevision` + `projectLifecycle(…,"archive",rev)`), history (built-in). Review 沉淀 /
Activity from the template. Deleted `space-surface.tsx` (overview, 项目资料/长期文档/沉淀审核 views, sub-tabs),
`ProjectWorkspace` (directory drawer) and the desktop header 「项目目录」 trigger + `DESKTOP_PROJECT_DIRECTORY_NODE`.
Surface `projects.content` removed; `ptab`, `content_view`, `promotion` legacy-only (old content links keep path/doc).
Message 「去确认」 and command-search hits open the project page (no ptab). The project page falls back to the project's
own page for the list so an offline restore stays readable (cache-recovery spec).

**工作** (`surfaces/work/work-page.tsx`, `create-task.tsx`, `work-automation.tsx`, `work-page.css`; `space-surface.css` pruned
and moved to `work/work-board.css`) Collection: header (工作, project filter, 查找任务) + tabs 看板 · 依赖图 (+ 项目自动化
under a project filter, page unchanged). Object = board `task`, or graph `sel`: 概况 (项目, 谁在做 from the lease, 推进方式,
要先完成 with add/remove, 做完后才能开始, 看依赖图 link), 说明, 内容 (six materials), 进展 (`GET /v1/work/comments` notes +
LeasePanel timeline/attempts). Narrow column = board tasks (or graph nodes) grouped by status. Handlers: new-task
(existing CreateTask form in the page dialog), add-note (`workApi.addNote`; when an Agent holds the lease a checkbox also
sends it as steer with the control revision — keeps 改方向), change-status (status form, same rules), pause (pause/resume
toggle), stop (confirmAndCall, existing text), archive (confirm). LeasePanel lost its controls and answer box (answer in
Review). `taskDetailHref` now adds `sel=<task>` so message/自动化 links open the task itself. Removed: AffairDetail /
TaskDetail split panes, inline create form + header button, right-click menu, `work-board` palette command.

**Agent** (`surfaces/agent/agent-page.tsx`, `agent-page.css`; `agent-surface.css` pruned, still used by 自动化 › 执行)
Collection: 已连接 cards (kind, machine, last call, 领任务, sessions count) · 接入新 Agent tab (connect drawer content,
wording unchanged; `agent.connect` handler navigates there). Object (`agent=<agent_key>`): 概况 + 会话
(`GET /v1/reconciliation/sessions`, matched by `agent.agent_key` or `client_id`) + 自述 (`GET /v1/agent/self?client_id=`).
`DispatchAgent.client_id` added to the contract (the server already sent it). Review 归档方案 = `reviewFromSessions(sessions)`
(pending + exact plan; `reviewFromRuns` removed), decided with the existing plan card. Deleted `agent-knowledge.tsx`,
`agent-surface.tsx`, `agent-connections.tsx`, `agentKnowledgeApi.request`, contract `ReconciliationRequest`. Surface
`agent.knowledge` → new `agent.connect` (`agent_view=connect`); `agent_view=knowledge` (+ `run`, agent filter) → `/?v=agent`.
Rename/disconnect absent (catalog omits them).

**团队** (`surfaces/operations/team-page.tsx`, `team-page.css`; `team-graph.tsx` → `team-graph.ts`, model only;
`operations-surface.css` pruned) Members = role nodes of the accepted graph (profile name = key `obj=role:<name>`, label =
title), roster adds 职责; groups 培养中 (roster `candidates`), 我沉淀的 (named by an approved/applied draft — approximation,
the server has no origin flag), 内置; filter `q`. Object: 概况 (职责, 什么时候用, 来源, 由谁来做, 版本) + 正文与能力 (procedure,
capabilities as details) + 历史版本 (`operationsApi.nodeHistory` new wrapper + graph history reasons; 退回到这一版 →
`graphRevert(rev, reason, [node_id])`, inline confirm). Handlers: team.edit (form → new `operationsApi.createDraft`,
`oc.team-graph-draft/1` `update_profile` body), team.history (focus the section). `decideTeamDraft` = single path
(`decideDraft(id, decision)`, no client review); `reviewDraftGraph` + types removed. Deleted team-panorama, team-object,
team-surface, team-shared, the graph canvas/projection. `team_node/team_view/team_item/division` legacy-only; skill/tool/
resource objects and Role-tree links → `/?v=team`. Navigation 团队 has no children. Mobile: S3 already made the phone use
the single decide path; no mobile link pointed at a removed page.

**Registry** Surfaces 20 → 19 (projects.content and agent.knowledge out, agent.connect in); actions 44 → 46
(reconciliation.request out; team.draft-decision, team.draft-create, graph.revert in); route fixtures 104 → 110.
`web/ui-contract/action-catalog.fixture.json` = `ActionCatalog().list_actions(kind="all")` (26 agent + 18 direct), served by
`mockProbeApi` for `/v1/actions`; `/v1/space/history`, sessions, self, notes, graph history mocks added.

**Not done / notes**
- `surfaces/actions/` (ModuleActions) stays: 自动化 › 消息 still renders it (out of scope).
- Design 5.4 「给它加能力」 (member, New) is not in the S4 catalog — nothing to render.
- Member-level Activity is empty (team history rows carry no member; node-history is shown in 历史版本 instead).
- Text 「Agent 与连接」 remains in `client/src/connection/ConnectionApplication.tsx` and
  `web/src/app/setup/DeviceSetupApplication.tsx` (connection/identity, out of scope) and in first-run.spec.
- System E2E journeys (`web/e2e-system/journeys/{workspace/project-resources,work/task-lifecycle,information/triage-lifecycle}`)
  still drive the removed pages; they need a live stack and were not edited.
- `reconciliation.resume` stays in action-inventory (the phone still resumes).
- Docs: handbook 00/02/03/04/06/07/08/10/11/12/15, design cockpit.md, collaboration.md, floorplan anchors updated — these
  may conflict with S7a's doc commit on merge.

**Checks** tsc workspace/web/client clean; workspace `npm test` 115 pass; lint (4 baseline warnings) + architecture OK;
web script tests 19 pass; check:migration 19 Surfaces / 46 actions / 110 fixtures; css tokens OK; check-system-e2e OK.
Browser (headless Chromium, recipe in memory): web ui-contract all specs except the two release specs: 163 pass, 10 fail
→ after fixes the remaining failures are environment/pre-existing only: managed-team-native (needs the parent native
wire dir), resource-stream ×2 (no `contexture` in that Python), mobile-pwa offline cold start (timeout, production shell),
handbook-admission (「帮助与文档」 is a menuitem, not a link — pre-existing). Client ui-contract: 93 pass, 2 fail:
resource-stream (same env), macos-window (product name overflow at line 86 — header unchanged except the removed
directory trigger; pre-existing font issue). Screenshots: `.../scratchpad/impl/shots/01…10-*.png` (each tab, collection
and object, plus 依赖图 and 接入新 Agent). Note: `pwenv.sh` used to set `S=`; renamed to `PWS=` (it clobbered callers' `$S`).

## 附录：操作手册（实施期间版本）

### Round-one deletion playbook (S1)

Repo: /home/kexing/one-creator, branch `feat/data-action-round1` (already checked out in the main checkout).
Plan: docs/briefs/data-action-outside-in-implementation-plan.md (section 五 lists packages D1–D10).
Design: docs/briefs/data-action-outside-in-design.md (section 八). Inventory: docs/briefs/oc-data-action-inventory/.

### Ground rules
- Work only on this branch, in this checkout. Never push. Never touch master. Never use `git stash`.
- One package = one commit. Commit message: `refactor(<area>): <what is removed> [skip ci]`, a short body saying what
  and why, ending with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Existing data is test data: no data migration, no preservation. Tables are dropped by APPENDING a migration
  (never edit an old migration). Migrations are listed in `oc_app/bootstrap/storage.py` (append at the end only)
  and their count/order is mirrored in `storage/storage-ops/selftest_relational.py`. Look at how
  `retired.drop.v1` (Work) and `account.v4` (Account) dropped tables and copy that pattern.
  **D1 set up the round-one mechanism — use it, do not invent another:** `oc_app/bootstrap/retired_schemas.py`
  has `RETIRED_DROPS = (("retired.drop.v2", ("project_intent_node",)), ...)`. A later package appends ONE new
  entry `("retired.drop.v3", ("table_a", "table_b"))` (next free number); `retired_drop_contributions()` builds
  `DROP TABLE IF EXISTS ...` and chains the dependency to the previous entry automatically, and storage.py already
  appends `*retired_drop_contributions()` at the tail. Leave the CREATE in the baseline file (object_db.py etc.);
  a one-line comment above it saying which drop retires it is fine (comments are not checksummed).
  Then update, for every new migration (numbers below are the values AFTER D1):
  - `storage/storage-ops/selftest_relational.py`: `initialize()["registered"]` 40 (+1 per migration),
    table count `tables, 69` (minus dropped tables), ledger `[("applied", 25), ("baseline", 15)]` (+1 applied),
    `[0, 0, 40]`, `newer.check()["migrations"], 41`, two `..., 40)` ledger counts (`test_failed_ddl...`,
    `test_restored_backup...`), `test_bad_structure...`: every `schemas[-N]` index shifts by one per new
    migration (regex-bump them), extend the tail list and add a `schemas[-1].dependencies` assert;
    `test_project_tree_upgrade...`: `schemas[:-15]`, `registered 15`, `LIMIT 15` (+1 each) and the tail list.
    Remove the deleted repository from the cold-construct module list.
  - `oc_app/tests/test_work_objectdb_store.py`: tail list after `work.planning.v2` and `new.upgrade()["registered"], 5` (+1).
  - `storage/storage-ops/selftest_oc_owned_preflight.py` already subtracts every `RETIRED_DROPS` table; only the
    declared-table count `len(tables), 54` / `len(declared), 54` changes (minus dropped tables), plus remove the
    dataset row from `storage/core/oc-owned-resources.json`.
  - `storage/storage-ops/selftest_transactions.py`: drop the repository from `REPOSITORIES`; the
    `len(repositories), 14` assertion counts `ApplicationServices` attributes that have `.factory` (it was already
    stale by one at baseline: actual 16 vs 15 before D1, 15 vs 14 after — just decrement it). This selftest and the
    storage selftests are NOT in run_checks.py; run them by hand:
    `PYTHONPATH=. .venv/bin/python storage/storage-ops/selftest_relational.py` (and `_oc_owned_preflight`,
    `_transactions`). Baseline: relational OK, preflight OK, transactions already failing 4 tests
    (cold_assembly, v1_frozen_upgrade, all_owner_repositories, auth_bootstrap) — compare names, not pass/fail.
  - `storage/storage-ops/verify_oc_sql_batch.py`: remove deleted check names from `BUSINESS_CHECKS`.
- Do NOT edit history: docs/adr/*, docs/briefs/* (except the round-one docs if asked), docs/handoff/*,
  docs/research/*, docs/evidence/*. DO update current docs: docs/design/**, docs/product/**, docs/handbook/**,
  frontend README, surfaces registry.
- Out of scope, must keep working unchanged: the 自动化 tab (router, messages, running/hosting, schedules),
  connection/identity (account, oauth, device, credentials, members), the 系统 tab. If a deletion would break one of
  these, stop and report instead of deleting.
- When a page is removed, its old URL must redirect to the nearest remaining page (route-resolution legacy table in
  frontend/frontend-core/src/route.ts and surface.ts; registry frontend/web/surfaces.yaml and
  frontend/web/migration/route-fixtures.json; the surfaces list order must match surface.ts).

### Environment
- Python: `/home/kexing/one-creator/.venv/bin/python` (contexture is installed editable from vendor/). Run checks as
  modules from repo root: `.venv/bin/python -m oc_app.tests.check_work`. Scripts under tools/ need `PYTHONPATH=.`.
- Node 22: `export PATH=/tmp/claude-1001/-home-kexing-one-creator/fca809cb-760c-4f2c-8d7a-42b2e47b30a4/scratchpad/node/node-v22.12.0-linux-arm64/bin:$PATH`
- Frontend checks (all passed at baseline):
  - `cd frontend/workspace && node node_modules/typescript/bin/tsc -b` ; same in frontend/web and frontend/client
  - `cd frontend/workspace && npm test` (98 pass) ; `npm run lint`
  - `cd frontend/web && node --test scripts/*.test.mjs` (19 pass) ; `npm run check:migration`
- Full backend run: `.venv/bin/python /tmp/claude-1001/-home-kexing-one-creator/475d90bc-f4ab-470e-ae31-4ad7bc8c6883/scratchpad/impl/run_checks.py <out.json>`
  (about 160 checks, several minutes). Baseline results: `.../scratchpad/impl/baseline.json`. A package is done when
  the set of failing checks is a subset of the baseline failures (checks that were deleted together with the feature
  are fine). Compare with `.../scratchpad/impl/compare.py <new.json>`.

### After adding/removing/renaming any MCP Role, Skill or Tool, or changing any instruction text
1. `oc_app/bootstrap/runtime_instruction_reviews.py`: `_PINS` (SHA-256 of instruction bodies) and `_NAVIGATION`;
   Architecture-side text in `oc_app/architecture/instruction_reviews.py`.
2. `PYTHONPATH=. .venv/bin/python tools/architecture/generate_graph_seed.py --write`
3. `PYTHONPATH=. .venv/bin/python tools/architecture/generate_mcp_role_map.py` (writes oc_app/architecture/mcp-role-map.v2.json,
   docs/design/30-interfaces/mcp-role-map.md, frontend/contract/role-map.ts)
4. `PYTHONPATH=. .venv/bin/python tools/distribution/compile_capability_manifest.py`
5. `tools/architecture/contracts/oc_app/capabilities.yaml` (+ expected_tool_count), dependencies.yaml, facts.yaml as needed.
6. `tools/verification/deployment_contract/wire-baseline.json`
7. Count assertions in: `oc_app/tests/test_runtime_instruction_reviews*.py` (+ `NEW_FIXTURE_IDS`), `test_graph_managed.py`,
   `check_routing_surface.py`, `check_application_root.py`, `check_single_facade_host.py` (route count),
   `oc_app/tests/fixtures/runtime-authored-inventory.json`.
8. Existing instances: seed nodes that disappear must be reported as `core_nodes_retired` by
   `graph_admin compatibility` (see how earlier retirements were handled in oc_app/bootstrap/graph_admin.py), so a
   normal core upgrade drops them.
Run each generator; if a generator or check tells you what else is stale, follow it.

### What D1 actually did and learned (verified 2026-11-22)
- Generators (all three worked as written, run from repo root):
  `PYTHONPATH=. .venv/bin/python tools/architecture/generate_graph_seed.py --write` → rewrites
  `oc_app/runtime/graph-seed.runtime.json` and prints `nodes` (total Role+Skill+Tool) and `removed`;
  `generate_mcp_role_map.py` → `oc_app/architecture/mcp-role-map.v2.json` + `docs/design/30-interfaces/mcp-role-map.md`
  (`frontend/contract/role-map.ts` holds only types, did not change); `compile_capability_manifest.py` →
  `.gen/oc-app-capability-manifest.v2.json`. Counts to read back: the table at the top of mcp-role-map.md.
- Current counts AFTER D1: Runtime Role/Skill/Tool = 76 / 67 / 283 (total 426); Architecture = 17 / 1 / 5;
  Runtime root Roles = 11; instruction programs (Role+Skill with instructions, = len(_PINS)) = 143.
- Step 1: delete removed refs from `_PINS` in `oc_app/bootstrap/runtime_instruction_reviews.py` (and `_NAVIGATION`
  if listed). Removing a node does NOT change any other pin (parents' bodies don't list children). Architecture
  business domains: remove the `BusinessDomainSpec` in `oc_app/architecture/business_roles.py` and its pin in
  `oc_app/architecture/instruction_reviews.py` (the parent `one-creator-business` pin did not change).
- Step 5: `tools/architecture/contracts/oc_app/capabilities.yaml` — `expected_tool_count` (now 283), the
  `aliases:` row for a removed root, and every `- {ref: ...}` line; also `dependencies.yaml` / `facts.yaml` rows
  that name the module.
- Step 6: `wire-baseline.json` needs a live endpoint to regenerate; hand-delete the refs (it's a sorted list).
- Step 7, exact places and current values:
  - `oc_app/tests/check_routing_surface.py`: `ROOT_REFS`, `ROUTING_DESCRIPTIONS`, `ROOT_TITLES_ZH`,
    `EXPECTED_COUNTS = {"role": 76, "skill": 67, "tool": 283}`.
  - `oc_app/tests/check_mcp_presentation.py`: `ROOT_REFS`, `ROOT_TITLES_ZH`, `ROOT_TITLES_EN` (mirror of
    `oc_app/bootstrap/presentation.py`, where the zh and en `NodePresentation` entries must also go).
  - `oc_app/tests/check_application_root.py`: expected root set and `expected_tools` set (exact refs).
  - `oc_app/tests/test_graph_managed.py` (3×) and `test_runtime_instruction_reviews_native.py` (1×): total
    node count 426; `test_runtime_instruction_reviews.py`: `len(nodes)`/`source_digests`/`reviews`/
    `literal_inventory` = 143 (programs), `plan.definition.nodes` 426, `len(bridge.execution)` 283 (2×).
    CAREFUL: `self.assertEqual(converted, 144)` in that file is the count of `_NAVIGATION` spans, not programs —
    it only changes if you remove a `_NAVIGATION` entry. Don't blanket-replace numbers.
  - `oc_app/tests/fixtures/runtime-authored-inventory.json`: drop the removed refs from both `index` and
    `programs` (write with `json.dumps(d, indent=1, ensure_ascii=False) + "\n"` to keep format). If the removed
    refs are in `NEW_FIXTURE_IDS` / `NEW_ROLE_FIXTURE_IDS` / `NEW_TOOL_FIXTURE_IDS` instead, remove them there.
  - `oc_app/tests/check_single_facade_host.py`: `len(HUMAN_ROUTES) == 136` and `len(human_routes) == 136`
    (two asserts; = number of `ApiRoute` rows in `oc_app/http_api/routes.py` HUMAN_ROUTES; D1 removed 2, was 138).
- Step 8 needs no code: `graph_managed.retired_core_ids()` compares seed vs current manifest generically, so any
  removed seed node is reported as `core_nodes_retired` automatically.
- `test_graph_managed` takes ~3 min; `test_runtime_instruction_reviews_native` fails at baseline (needs a native
  parent runner) — ignore it.
- Python module lists: `tools/verification/check_domain_layout.py` (`MODULES`) and
  `tools/verification/check_oc_app_module_contracts.py` (check names) list modules/checks by name.
- Frontend: a removed page needs `frontend/frontend-core/src/surface.ts` (surfaces table + resolver + detailKey
  list), `route.ts` canonicalisation (keep the old params in `ROUTE_PARAM_ORDER` as legacy-only so old links parse,
  then delete them in the `v === ...` block and drop them from `surfaceParamKeys`), `frontend/web/surfaces.yaml`
  (remove the surface; extend the target's `legacy_match`), `frontend/web/migration/route-fixtures.json` (turn old
  fixtures into `retired-...` ones pointing at the landing surface), `frontend/web/migration/action-inventory.yaml`
  (actions of the page), `frontend/workspace/src/app/handbook.ts` + `frontend/web/ui-contract/core.spec.ts`
  (surface→handbook map), `frontend/client/ui-contract/desktop-workspace.spec.ts` (surface list),
  `frontend/workspace/tests/app/navigation.test.mjs`. System E2E cases live in `e2e/coverage-manifest.json` and must
  match the `cases: [...]` list in the spec under `frontend/web/e2e-system/`; check with
  `node frontend/web/scripts/check-system-e2e.mjs`.
- After D1: workspace `npm test` = 97 pass (one intent test deleted); migration check = 24 Surfaces, 54 actions,
  102 route fixtures.
- Playwright ui-contract specs were edited but not run (not part of the baseline checks).

### Report back (to the coordinator)
- Commit hash and one-paragraph summary.
- Exact list of what was deleted (modules, MCP nodes, routes, tables, pages) and node counts before/after
  (Runtime MCP Role/Skill/Tool totals from the role map).
- Anything in the package's plan row you did NOT delete and why; anything you found that the plan got wrong.
- Check results: failing checks vs baseline (should be none new), frontend checks.
- Append a short section for your package to `.../scratchpad/impl/LOG.md` with the same content (create if missing).

### Durable-table list (learned in D2–D4) — check before dropping ANY table
Installed desktop clients verify a list of durable tables after every update (update scripts shipped with the client:
`windows-apply-update.ps1`, `windows-field-upgrade.ps1`, `mac-apply-update.sh` — grep distribution/, deployment/, desktop/
for the table name). A listed table that is missing is treated as data loss and the update fails/rolls back.
So: if a table is in that list, DO NOT drop it — remove its readers/writers only and leave a one-line comment above its
CREATE saying it is retained for the client update check. Known listed tables: `project_member`, `work_board`.
The update check also compares ROW COUNTS of these tables before/after: never DELETE rows from a listed table in a
migration either. Full list (frontend/client/host/scripts/windows-apply-update.ps1 `$script:DurableTables`): area, focus,
goal, message, notification_subscription, oc_account_identity, oc_account_user, oc_scope_membership, oc_team_authority,
oc_team_record, oc_tenant, project, project_member, record, work_board, work_task, work_task_comment, work_task_dependency.

# 数据 + 动作：第二轮实施日志

> 逐包实施记录，由各批次执行者与协调者写成，原文保留（英文为主）。文中的 `/tmp/...` 路径是实施期间的临时目录，已不存在。
> 汇总见[第二轮交接](data-action-round2-handoff.md)。附录是实施期间使用的操作手册。

## P1 — security (commit 8274082e6)
- 06-F27: `/admission` and `/v1/account/admission` removed (account.py branch, application.py `path_owner`,
  `credentials.public_admission` + service/ports/facade). Anonymous `/v1/account/admission` now answers 401 (account
  app needs a principal), `/admission` 404; with a token both 404. Tests that used `public_admission` rewritten to
  `verify`-based asserts. capabilities.yaml route row trimmed.
- 06-F19: `AccountApplication.caller_session_epoch` (other user needs account.manage); Tool calls it. HTTP route already checked.
- 06-F37: v2 session tokens already had `jti`. New `session_tokens.revoke_session` (BoundAdapter WRITE) inserts
  jti/user/exp into `oc_account_session_revocation` and purges expired rows; `verify` refuses a recorded jti.
  `services.py` now passes `account_store.adapter(session_tokens)` as `session_tokens`. `/v1/auth/logout` revokes the
  `oc1.` token (cookie or bearer) then clears the cookie. Epoch untouched.
- 06-F22: `retired.drop.v7` drops oc_assistant_session_binding, hand_host_link, oc_schedule_authority/ownership;
  three dataset rows removed from oc-owned-resources.json.
- Migration mechanism change: `RETIRED_DROPS` is now the general tail chain. `("account.v6", (), "account:SESSION_REVOCATION_SQL")`
  = schema-only entry, owner/version parsed from the id. Reason: a separate migration placed after the chain would be
  overtaken by later drops (topological order picks the first-ready in supplied order → non-prefix ledger).
- Counts: migrations 44→46, tables 57→54, ledger applied 29→31, preflight declared tables 44→41.
- Checks: backend 9 failures = baseline, no new. Storage selftests: relational OK, preflight OK, transactions same 4.

## P2 — confirmed defects (commit 95cd4ca00)
- hands: `DELETE /v1/account/hands/hand/<label>` strips `hand/` (account.py). Test in check_account_http_session.
- R1-1: services.py `WorkLeaseApplication(credential=self._calling_credential)`; `_credential_facts` still used by
  `_automation_actor` only (automation round deletes it).
- 403: `QueryController` maps PermissionRequired → 403 permission_required, PermissionError → 403 forbidden, KeyError → 404.
  Frontend note: `reader.get` resolves null only on 404, so a 403 now surfaces as an error state (single-owner: rare).
- 02-7: `_require_dependencies_done(selected, target)` checks dependencies directly; allowed current states todo/running/blocked;
  messages "task dependencies are not complete: <ids>" vs "a done Task cannot move to <target> directly".
- 01-8: platform `ContextTree.write(..., create_only=False)`; Project `context_storage.write` passes
  `create_only=expected_etag is None`. New `ContextConflict(RuntimeError)` (name ends with Conflict → routing gives 409;
  before, an etag mismatch on /v1/project-resources/write was a 503). Task context writes keep overwrite semantics.
  project-page 「新建一页」 maps 409 to 「同名页已存在，换个名字。」. Tool `project/resource/write` description changed →
  role map regenerated (graph seed unchanged: seed holds no Tool descriptions; no pin change).
- 02-5: `ApiRoute.accepts` allow-list on POST /v1/work/tasks + generic refusal of `_`-prefixed body keys
  (`_require_public_fields` in routing.py). DEVIATION: `idempotency_key` is still accepted — the Task form sends it
  (project-tasks.ts request_id). hand_ref/host_selector also refused (no HTTP caller).
- 02-9: `WorkApplication.task_closed` hook (set in services.py to `work_lease_api.end_task_leases`), called after a
  person's move to done and after archive. `complete_leased_task` uses the internal `_move_task` so the holder's own
  submit is not revoked under it.
- 02-14: /v1/work/context default 262144. 02-26: `append_event` validates `EVENT_KINDS`.
- New check `oc_app.tests.check_confirmed_defects` (one per item). Backend: 9 = baseline; workspace tsc/test(115)/lint OK.

## P3 — OC has no model (commit f42270086)
- Deleted material_extractor.py (+ adapters/asr/transcribe.sh.example, its only user), enrichment.py, enrichment_ports.py,
  check_information_enrichment (also removed from tools/verification/check_oc_app_module_contracts.py). The
  `ingress` field of InformationApplication is gone (services.py, background_workers.py, check_information.py).
  `enrich` gone from service/facade/route/Tool; topology `content-enrichment` removed; e2e/system/information_turn.py
  no longer calls enrich. `enriched` stays in STAGES/transitions.
- Role `information` instructions + en/zh descriptions dropped "enrich" → `_PINS["information"]` =
  3898697a2fb4e772f6b61a93166137b57e30d177c7c324a4ea6ef1054c2b8d76; fixture instructions/source_sha256 updated.
- Counts: Runtime 69/76/127 = 272 nodes; HUMAN_ROUTES 93; capabilities.yaml expected_tool_count 127.
- NOT deleted: the `cli-proxy-api` router deployment unit (substrate/inference/router, ops/compose/stack.yml,
  operations declaration_data core deployed_units/expectations, owners.yaml, ops/environments/core.yaml probe). OC code no
  longer calls it; it is an ops unit of the old core host (candidate for P15 infrastructure/operations cleanup).
- Backend: 9 failures = baseline (check_information_enrichment removed, check_confirmed_defects added).

## Coordinator notes after B1
- P15 also removes the `cli-proxy-api` router deployment unit (port 8317): ops compose files, operations declarations, owners.yaml, ops/environments/core.yaml (B1 found OC code no longer calls it).
- B4 runs in a worktree in parallel with B2. B4 must not add migrations or MCP nodes. If P12 (OAuth client display name) needs a column, B4 implements everything else and reports it; the coordinator schedules that part after the merge.

## P4 — Project deletions (commit d810d4035)
- 01-3: deleted adapters/documents.py, adapters/resources.py; ProjectApplication.navigation_producer/review_navigation/
  commit_navigation + facade + ManagedProjectNavigation protocol (test_project_navigation_native now drives the
  ProjectNavigationProducer directly); policies._replace.
- 01-11: ProjectFilesFactory `audit` param and ProjectFiles._emit removed (ProjectResourceAuditError stays: history failure).
- 01-4/01-17: POST /v1/projects, POST /v1/project-knowledge/promotions, POST /v1/project-resources/ingest-adr removed;
  Tool project/resource/ingest-adr + ingest_resource_adr + ADR frontmatter/Y-statement parsing; frontend ingest-adr branch.
  test_graph_http creates its Project through a test-only `/v1/fixture/project` route (same pattern as its other fixture routes).
- 01-13: deleted declarations/ package (16 YAML + labels.yaml + catalog.py), declaration_validator.py,
  tools/project/{validate,generate_declaration_view}.py, oc_app/bootstrap/declarations.py, check_project_type_declarations.
  DEVIATION: catalog.configure_team_view had no reader left (only the validator read the team view), so the whole
  catalog went and services.py lost its two lines (import + configure call). Account tests used the YAML as a fixture
  project list (never asserted) → now default empty projects. facts.yaml shadow rows and the registry readers removed.
- 01-14: assemble.ts focus read + jsonBody/missingIsEmpty, project.ts buildFocus, experience.ts overviewOf (unused),
  contract FocusFrame/CockpitOverview/AuthorityReadSet.focus.
- 01-2: project_tree_cutover command (bootstrap + cli), its check, docs/runbooks/project-tree-cutover.md; table dropped
  by `retired.drop.v8`. grep: no caller in deployment/, distribution/, client update scripts (only an exclusion list
  in deployment/product-source-manifest.json, now trimmed). oc-owned-resources: sql.legacy-direction readers [],
  files.work-task-context writers trimmed, sql.project schema list trimmed.
- 01-16: owner default `principal://owner` (service still sets the current user via actor_ref); description default ""
  (entity `description: str = ""`); policy approval "owner-required"; Tool/Role text without Founder → pin of
  work/root-task-execution/root-task-result/project-knowledge changed.
- Counts: Runtime 69/76/126 = 271 nodes; HUMAN_ROUTES 90; expected_tool_count 126; migrations 47, tables 53, ledger
  applied 32; preflight declared 40.
- Helpers (scratchpad/b2): `bump.py <new_id> <prev_id> <table_delta>` bumps every storage selftest count for one new
  tail migration; `pins.py [--write]` syncs _PINS + runtime-authored-inventory.json with the live tree.
- Also fixed (B1 leftover): selftest_transactions passed the removed `ingress=` to InformationApplication (5 extra
  errors); now back to the baseline 4 failures.
- Checks: backend 9 failures = baseline; storage relational/preflight OK, transactions = baseline 4; workspace tsc/
  test (115)/lint OK, web tests 19 OK, check:migration 19 Surfaces/46 actions/110 fixtures.

## B4 environment (worktree wt-b4)
- Worktree baseline (`r2impl/b4-base.json`, run with `run_checks_b4.py` = run_checks.py with ROOT=worktree, compare with
  `compare_b4.py`): same 9 failures as the round-two baseline except `check_node_catalog_introspection` fails (needs
  vendor/contexture/spec, absent in the worktree) and `check_vertical_ownership` passes. Storage selftest_transactions in
  the worktree fails 9 tests at B1 tip (6 errors from P3's removed `ingress` kwarg + the 3 known failures) — not B4's.

## P11 — identity residue and multi-member defects
- 06-F20: `oc_app/http_api/account_session_config.py` deleted. Its only reader was the removed identity-session route;
  `AccountHttpApplication` no longer holds session secret/TTL at all (one reader left: session_tokens via services).
- 06-F26: `POST /v1/account/identity-session`, `http_api/identity_assertion.py`, `OC_IDENTITY_ASSERTION_SECRET`
  (native SECRET_NAMES → RETIRED_SECRET_NAMES, so existing secrets files stay valid; services.py, both old compose
  files, official-home compose, ops/environments/core.yaml + .gen/ops regenerated with `ops/generate_runtime.py`,
  .env.example, workos runbook). `OC_IDENTITY_ISSUER` stays (session/config.py reads it).
- 06-F28: removed `POST /v1/bootstrap/sessions`, `POST /v1/account/architecture-credentials`, `GET /v1/account/projects`,
  `GET /v1/account/session-epoch` (account.py), `POST /v1/distribution/receipts` with `append_receipt`,
  `normalize_receipt`, `TARGETS`/`OUTCOMES`, `may_write_receipt`, `MetadataAuditSink` (adapters/audit.py), the
  `AuditSink` port and `DistributionApplication.audit` (constructor is now 2 args). None was in HUMAN_ROUTES.
  facts.yaml `distribution-bundle-and-receipt` → `distribution-bundle`.
- 06-F29 (partial): session token v1 and client_id `oc-cockpit-panel` removed. NOT removed: the
  `OC_AUTHORIZATION_ENFORCED=0` test mode and `EnvironmentTokenVerifier` — verification said "only check_runtime uses
  it", actually used by 8 subprocess-host tests (check_single_facade_host, check_runtime_http, check_distribution_facade,
  check_mcp_oauth_http, check_team_expertcompose_http/_cutover, check_resident_surface, check_application_root,
  check_actions, hermes test_report_delivery), the System E2E stack (`e2e/system/stack.mjs`) and the old core compose
  files. Production is already always enforced (runtime.py defaults to 1; native deployment never sets it).
  Removing it = rewriting those fixtures to live Authorization → proposed for P18 (tests) / P15 (compose).
  check_account_http_session was converted to enforced as part of this package (works: provision via
  `access_admin_api.reconcile_account`, tokens via `session_tokens.issue`).
- 06-F30: deleted `USERS_FILE`, `PLATFORM_DIR`, `permission_migration_report` + `permissions-migration` CLI,
  `configure_project_api` (both), credentials `file_lock`/`selected`/`path`/`register_digest`/`register_provisioned`/
  `reconcile_legacy`, `tools/migration/reconcile_account_admission.py` (tools/migration now empty; hygiene check lists
  both deleted paths as retired), `adapters/migration.py`. owner_import's Account dataset now refuses JSON sources
  ("only explicit empty initialization remains"); storage selftest_account_schedule pruned of the import tests.
  `projects`/`migrated` columns: no longer written (encode default `[]`/NULL).
- 06-F31: `kernel/identity.py` (Identifier, Revision) deleted.
- 06-F39: `setup_guide` facade signature aligned (one arg).
- 06-F16/F17/F18: Authorization's catalog is the only one: `AccountApplication.capability_catalog` (injected from
  services) serves MCP `permission-catalog` and HTTP; account domain permissions.py now holds only `ACCOUNT_MANAGE`,
  `PERMISSION_IDS` (what the non-enforced test mode grants; a check asserts it equals Authorization's ids) and a
  role-only `effective_permissions`. Account `_public` hides the permission columns; `users.set_permissions` deleted;
  service get/set permissions go to Authorization only (`authorization_unavailable` otherwise);
  `access_administration._project_account` no longer reads the old columns. Four dead capabilities removed from the
  catalog and added to `RETIRED_CAPABILITY_IDS` (stored overrides are skipped on read/write); CATALOG_VERSION 3→4.
- 06-F36/CN-N4: `credentials.verify` reads one row by hash and the owner once; `issue` drops expired rows; OAuth
  `exchange_code`/`exchange_refresh` drop expired refresh rows. (Revoked hands without expiry stay as tombstones.)
- 06-F33: `AccountCredentialTokenVerifier` writes `last_seen` after a successful verify, at most every 5 minutes,
  best-effort (never fails a request).
- 06-F25: `oc_app/http_api/oidc/` removed locally (untracked).
- Tests touched: check_account_{credentials,domain,http_session,identity,permissions,app_sessions},
  check_authorization_domain, check_human_single_facade, check_distribution_facade, test_graph_http,
  test_agent_setup_entry, test_distribution_entrypoints, deployment test_native_runtime, ops selftest_deploy_plan,
  storage selftest_account_schedule, tools check_external_agent_core_exit, e2e-system admission-lifecycle spec
  (toggles 信息交互 instead of the removed 自动执行).

## P5 — Project merge and fixes (commit 7f2f98a08)
- 01-5: ProjectApplication *_context methods merged into *_resource (services.py `_planning_context_closure` now calls
  list_resources/read_resource — 2-line change). `_resource_path` accepts `notes/a.md`, `projects/<slug>/notes/a.md`
  (and `projects/<slug>/documents/<genre>/x`) and `project://<slug>/context/...`; other projects → PermissionError.
  Files page writes with the space path (`spaceProject()` replaces `projectResourceTarget`). DEVIATION: returned refs
  stay `project://<slug>/context/...` (MCP Tools/Agents and promotions read them); only inputs are unified.
- 01-9/01-19: `ProjectFiles.trash` = keep every file's bytes in history + `delete(recursive)` + one `trash` history
  entry per file; returns `{ref, etag, kind, history:[ids]}`. Removed: receipts, `_receipt`, `restore`, trash quota,
  ContextTree.restore / ContextFiles.restore, ProjectContextStorage.restore, ProjectApplication.restore_resource,
  POST /v1/project-resources/restore (HUMAN_ROUTES 90→89), frontend restoreResource. Page 恢复 = spaceFilesApi.restore(id)
  per history id. Without a wired history (tests only) recycling is a plain delete.
- 01-10/07-1: `PROJECT_EDITABLE_COLLECTIONS` in oc_app/kernel/references.py (space paths.py imports it; modules never
  import each other). mkdir/move/trash outside notes|resources → ValueError (400). write/append/upload unchanged (Agents
  and history restore still write curated genre documents). Root listing entries carry `editable`; page reads it.
- 01-6/PW-N5: direct actions project.pause / project.resume (order 64/66), handlers in project-page.tsx, glyphs,
  action-inventory (+pause +resume −restore), surfaces.yaml, action-catalog.fixture.json regenerated
  (`ActionCatalog().list_actions(kind="all")`, count 44). organize.md step 6 → pin of `project/organize` changed.
- 01-12: `limits` list in import preview (server text), rendered on the Files import dialog.
- 01-15: `project.v3` = `("project.v3", (), "project:LEGACY_PROJECT_FIELDS_SQL")` (SQL in objectdb_repository.py,
  JSON1 UPDATEs). `_decode` compat and Project `drop_retired_document_policy` removed. check_project_repository covers it
  (old DB → upgrade → decoded shape, 5 rows kept, re-running the SQL changes nothing).
- PW-N1 archive text; 07-11 index one read (`spaceQueries.index` is a plain query; work-page, mobile reviews, command
  search adjusted; contract `SpaceIndexPage.next_cursor` gone); 07-12/PW-N3 `level=all` + `todo` count; PW-N6 readers.
- Counts: migrations 48, tables 53, ledger applied 33; HUMAN_ROUTES 89; Runtime nodes unchanged (271).
- NOT done: e2e-system project-resources.spec.ts still expects /v1/project-resources/restore (P18 rewrites journeys).
- Checks: backend 9 = baseline (check_project_domain needed the rename); storage OK/OK/baseline 4; workspace tsc/test
  115/lint OK; web 19 OK; check:migration 19 Surfaces / 47 actions / 110 fixtures.
- P11 commit 656d6825e. Backend 9 failures = worktree baseline; storage relational/preflight/final_sql_review/
  account_schedule OK, transactions same 9 as worktree baseline; deployment test_native_runtime OK; ops
  selftest_deploy_plan OK after regenerating .gen/ops.

## P12 — Agent identity, disconnect, rename (commit cf74e3ecb)
- oauth.py `revoke_client(client_id, owner)`: revokes the owner's refresh rows of that client, all its oauth_mcp
  credentials (`credentials.revoke_oauth_client`), sets client `revoked` when no other owner holds a live refresh
  (idempotent: a second call answers ok with revoked_access 0). `rename_client`: `display_name` key in the client row
  → stored in the existing `extra` JSON column (NO new column, nothing for the migration chain).
- AccountApplication `disconnect_agent` / `rename_agent` (+ facade), fields `oauth_clients`, `agent_disconnected`
  (services sets it to `work_lease_api.forget_client`, next to `task_closed`).
- HTTP (account.py, not HUMAN_ROUTES): `POST /v1/account/agents/disconnect` and `/rename`, body `{client_id[, name]}`,
  account session only (Agent credentials 403), 404 unknown/not-owned client.
- leases.py (merge point with B2): new `_connections()`, `_renamed()`, `forget_client(owner, client_id)`, `_roster()`;
  `dispatch_status` uses `_roster`. `_authorized_agents` returns `display_name` when renamed.
- actions.py: rename/disconnect available → check_actions expectation updated (agent target list +2).
  Action inventory +2 rows (agent.rename, agent.disconnect): check:migration 19 Surfaces, 48 actions, 110 fixtures.
- Frontend: agentApi.disconnect/rename (only added), Agent page handlers (rename form via context.open, disconnect via
  context.confirm), unregistered detail = copyable register sentence + two-step 断开 (no window.confirm: architecture
  check forbids it), 领任务 = 有活时你提醒它 / 它自己来领. Client connection flow counts /v1/work/dispatch agents
  (first-run ui-contract mock updated).
- New check `oc_app.tests.check_agent_disconnect`. Backend 9 = baseline; workspace tsc/lint/test 115; web tsc,
  19 script tests, check:migration; client tsc.

## P6 — Work deletions and merges (commit 62d4dc506)
- 02-27: Tools plan-receipt/task-change-evidence; WorkApplication.plan_receipt/task_change_evidence/_record_change,
  `plan_receipts` field, application/receipts.py, ObjectDbPlanReceiptRepository (objectdb_receipts.py keeps only the
  applied WORK_PLANNING_V2_SQL). `retired.drop.v9` drops work_plan_commit_receipt + work_plan_change_evidence;
  sql.work-receipts dataset row removed. services.py: 2 lines (import + constructor arg). selftest_transactions
  repositories 12→11. commit-plan result `receipt` = `{"ref": "work-plan://plan:<digest>"}`; tasks keep plan_receipt_ref.
- 02-16: new Role `work/task-context` (execution.py TaskContextRole) with list-context/read-context/append-notes/
  write-result/append-result; execution Roles and Publications have no Tools, their text names work/task-context.
  Pins changed: work, work/task-execution, work/root-task-execution, both task-result, work/planning/plan-work,
  work/explain, work/tidy; new pin work/task-context; `_NAVIGATION["work"]` context "enters task-execution or".
  test_runtime_instruction_reviews: NEW_ROLE_FIXTURE_IDS + work/task-context, NEW_TOOL_FIXTURE_IDS + 5 tools,
  programs 145→146. Hosted helper (autopilot) never calls these Tools by name (only work/claim/*, get-task,
  list-comments, add-comment, create-task, dispatch-status, machines/remove).
- 02-23 tidy.md / explain uses; 02-25 renames (leases.py HOSTED_ONLINE_SECONDS; services.py audit target
  work://dispatch — 1 line); 02-4 retired routing fields; 02-17 requires_default_execution.
- 02-10: _expire_due/_escalate_unclaimed removed from dispatch_status and task_lease; added to report_progress and
  submit_task (claim/next already had them; sweeper unchanged). check_work_leases asserts an iterdump before/after
  both reads is identical and the next report catches the expiry.
- 02-11: list_tasks(ready=True) + `_startable`; facade ready_tasks gone; Tool ready-tasks keeps its name.
- Counts: Runtime 70/76/119 = 265 nodes; expected_tool_count 119; migrations 49, tables 51, ledger applied 34;
  preflight declared 38. wire-baseline: 12 refs out, 5 in.
- Checks: backend 9 = baseline; storage OK/OK/baseline 4; check:migration unchanged.

## P7 — Work fixes (commit 534cfcf4e)
- 02-19: graph.py `shared_root_problem(before, after)` (only Tasks whose Root goes from one to several);
  add_dependency raises ValueError "this dependency would make Task X feed more than one final Task (...)". check_work.
- 02-22: no migration. Source stored in the existing `author` column as `"<principal>\x1f<agent label>"`
  (`_VIA` in work service); service list_comments splits into `author` + `via` (None for a person). Agent = credential
  kind hand|oauth_mcp; label = claims hand or client_id (B4's roster display names could later map the label).
  WorkApplication field `credential` ← services.py `credential=self._calling_credential` (1 line, merge point with B4).
  Frontend shows 「Agent「<via>」」 in the task's 补充说明 list (TaskComments). DEVIATION: "Activity" here = the task's
  comment timeline on the work page; space-history Activity has no comments.
- 02-24 brief section "Depends on Tasks"; plan.md retry sentence → pin of `work/plan` changed.
- R1-4: `WorkApplication.task_view` (= get_task + `upgrade_required`), GET /v1/work/task uses it; direct action
  work.upgrade-profiles (title 换到当前版本 — the catalog caps titles at 8 chars), order 35, registered by work-page only
  while the selected Task has upgrade_required; inventory `task.upgrade-profiles` on work.board; fixture regenerated
  (`list_actions(kind="all")` count 45; check_actions reports 26 Agent + 21 direct).
- 07-9 create-task text; PW-N4 renames (keys.work.notes → keys.work.comments, workApi.notes → comments).
- Counts: Runtime unchanged (265); check:migration 19 Surfaces / 48 actions / 110 fixtures.
- Checks: backend 9 = baseline; workspace tsc/test 115/lint OK; web 19 OK.

## P13 — connect instructions and page merge (commit 1ee2ac55a)
- `/api/setup` → schema `oc.agent-setup/3`: `direct_mcp.clients[].lines/then` and `direct_mcp.instruction` (the
  Chinese words every page shows); removed `software`, `platforms`, `authorization`, `agents[].enroll_command`
  (setup_contract no longer takes a release catalog; `/setup` HTML lost the optional-Client section).
  NEW: `GET /v1/distribution/setup` (authenticated, same contract) because the desktop renderer's transport reaches
  only `/v1/` — `/api/setup` through `host.api.request` is rejected. NOTE for 自动化: `agentApi.autopilotSetup` still
  reads `/api/setup` and therefore returns null inside the desktop client (pre-existing; not changed).
- Frontend contract validator accepts v1–v3, drops the retired fields, falls back to built lines/sentence for old
  servers. Workspace `agentSetupInstruction(reader)` reads `/v1/distribution/setup`; `agentConnectCommands` /
  `agentConnectSentence` deleted. Web device-setup page renders lines/then/instruction; optional-Client section gone.
- 程序访问 tab + ProgramAccessSurface + issueHand/revokeHand/handInstallCommand/HandRecord/systemApi.hands deleted;
  Agent › 接入新 Agent gets 已允许 (`allowedAccess()` in views/routes.ts: oauth_mcp grouped per client → disconnect;
  app_session and live `hand` (not `*-autopilot`) → `DELETE /v1/account/credentials/{kind}/{label}`; bootstrap/client/
  architecture not listed), text 「撤销立即生效」. `connection_view=programs` → `v=agent&agent_view=connect`
  (route.ts, surfaces.yaml legacy_match, route fixture `retired-program-access`); system default view → members
  (external-tools without account.manage); nav links use `connection_view=members`.
  check:migration: 19 Surfaces, 47 actions (hand.issue + hand.revoke → credential.revoke), 111 route fixtures.
- NOT deleted: `POST /v1/account/hands` — still called by `autopilot/oc_autopilot/pairing.py` (自动化) and
  `distribution/client/mcp_registration.py` (optional CLI). Plan said delete only if no caller.
- 06-F8: `/oc-codex.ps1`, `/oc-mcp.ps1`, `/v1/bootstrap/{oc,oc.ps1,oc-codex.ps1,oc-mcp.ps1}` → 308 to
  `<public base>/oc.ps1?agent=…` (query kept for /v1/bootstrap/oc.ps1); launchers record `oc.ps1?agent=<agent>`.
  `test_distribution_entrypoints` (baseline failure) now passes. `distribution/tests/check_windows_claude_wsl_bootstrap.py`
  fails at baseline on an unrelated assert (`cmd_agent()`); its OcSourceUrl lines were updated.
- Consent page (session/application.py) points to Agent › 接入新 Agent 「已允许」.
- Docs: handbook 14 (已允许), cockpit.md, cockpit-floorplan-system-v1.md.
- Not run: web Playwright ui-contract specs (core/a11y/layout edited for the redirect). System E2E journey J09
  `frontend/web/e2e-system/journeys/account/program-access.spec.ts` still drives the removed form → P18 must rewrite it.

## P14 — desktop connection flow
- 08-C1: first screen = one main circle (「在这台电脑上开始」 / 「继续使用这台电脑上的 OC」 when `state.local.installed`),
  connecting a server OC is the link button `#choose-join`.
- 08-C8: the 「连接你的第一个 Agent」 stage and the client's own Agent panel are gone; when this visit went through
  getting started, the client enters the Workspace directly (`?v=agent&agent_view=connect` with no Agent, else `?v=agent`);
  an already set-up computer stays on its settings (macOS update panel tests depend on `/connect?updates=1` staying).
  STEPS now 2. 08-D5: the never-enabled 「进入工作区」 in the finish stage removed (not wired: the workspace can't be
  entered before it is ready).
- 06-F10/08-D11: device verification default = configured `OC_DEVICE_VERIFICATION_URL` else this OC's origin + `/link`
  (account.py `_request_origin`, distribution.py setup-redirect); client `OFFICIAL_SITE` removed; instance-address reads
  `official_origin` from `/v1/server-info`. No hard-coded official domain left in frontend src / oc_app (except
  dmz_proxy's comment and the old compose defaults for P15).
- 08-A8: 「账户与套餐」 → 「账户与设置」 (connection page, command palette).
- R1-S6-7: 「Agent 与连接」 gone (web device setup, /setup HTML; client panel removed).
- DEFERRED 08-A6 (one update UI + oc:desktop only): the connection page's UpdateControl uses `oc:update` →
  `desktopUpdater` (lib/mac-updater.cjs), while DesktopSettings uses `oc:desktop` → `updaterService` (lib/updater.cjs,
  null on Mac: "当前客户端尚未提供更新能力"). Removing `oc:update` would remove the only Mac update path; needs the two
  updaters unified and a Mac real-machine check.
- Client ui-contract (headless Chromium, recipe from memory; browsers/libs of session 8e23d557's scratchpad):
  first-run.spec 14/14 pass after rewrite; desktop-workspace (program access test rewritten to 已允许, fixture hand gets
  `kind: "hand"` + `DELETE /v1/account/credentials/*/*` route) and macos-window pass except
  `macos-window.spec.ts:67` and `resource-stream.spec.ts:5`, which fail identically at the B1 tip (checked in a
  temporary worktree).
- P14 commit e4ab77b57. Backend after P13 and after P14: 8 failures, all in the worktree baseline (test_distribution_entrypoints
  now passes; check_agent_disconnect added). workspace tsc/lint/test 115, web tsc/lint/19 script tests/check:migration,
  client tsc/lint.
- Merge notes for the coordinator (B2 runs in parallel): text merge points are services.py (account_api gets
  `capability_catalog`, `oauth_clients`; `agent_disconnected` set after `task_closed`; `_authorized_agents` label/
  display_name; test-permission default uses Authorization CAPABILITY_IDS), leases.py (`_connections`, `_renamed`,
  `forget_client`, `_roster`, dispatch_status agents line), action-inventory.yaml / check:migration counts (B4: +2 agent
  actions, hand.issue+hand.revoke → credential.revoke = 47 actions at the B1 base), check_actions agent list.
  No migrations, no MCP nodes, no HUMAN_ROUTES change, no MCP-visible instruction text change in B4.

## Coordinator: B4 merged (no textual conflicts). Full run: 8 failures (baseline 9; test_distribution_entrypoints fixed by B4). Compare new runs against baseline.json; failures must be a subset.
Open items routed by B4: 06-F29 test-mode removal → P18 (tests) + P15 (compose); 08-A6 updater merge deferred (needs a real Mac); J09 program-access.spec.ts → P18.

## P8 — Team deletions and merges (commit f7d9ee280)
- 03-5.5-2/R1-15/TA-N1: `TeamApplication.create_draft(..., project="", source="cockpit", idempotency_key="")` is the
  only entry; source must be `cockpit` or `reconciliation:<run>`; idempotency dedupe per source kept. Deleted
  `submit_draft`, `capability_material`, `team-construction:`. RS `create_team_draft` calls `create_draft` and refuses an
  empty body. POST /v1/team/drafts got `accepts=(kind,title,reason,name,target_scope,body,effect,project)` (HTTP cannot
  set source/idempotency_key). e2e seed draft source → `reconciliation:system-e2e`.
- 03-5.2-1/03-5.2-5: `TeamCandidatePolicy.body` required, `project` default "" (RM); create-draft Tool project default "".
  Check coverage of "knowledge-sync landing creates an approvable draft": test_graph_managed's managed-Team test now
  creates the reviewer-bot draft with `source="reconciliation:graph-check"` + idempotency key (dedupe asserted) and approves it.
- R1-6: `team.optimize` removed from CAPABILITIES, added to RETIRED_CAPABILITY_IDS, CATALOG_VERSION 4→5; account
  PERMISSION_IDS without it; tests switched overrides to `information.manage`. Left: ops/tests/selftest_deploy_plan token
  fixture claims (old core host, P15) and docs/briefs history.
- 03-5.1-3: HUMAN_ROUTES 89→86 (draft-graph review/dispatch/status); routing.py / graph_http.py error mapping trimmed.
  test_team_graph_authoring uses the service for dispatch/status.
- 03-5.1-4: `/v1/graph/status`, `/v1/graph/diff` removed from ManagedGraphHttp (+ `diff_view`; `status_view` stays, revert
  returns it); test_graph_managed reads `graph.status_view()` directly. Frontend graphStatus/graphDiff api/queries/keys/
  types removed.
- 03-5.3-6: deleted ExpertComposeTeamWriter, expertcompose_catalog_loader, published_blueprint_loader (and the
  `OC_EXPERTCOMPOSE_*` branches in services.py, `TeamApplication.expertcompose`, the ExpertComposeWriter port, the
  graph_managed guard). Kept ExpertNetProfileCatalog (graph_expertcompose import). Deleted checks:
  check_team_expertcompose_{http,cutover,external,governance_external} (+ CI workflow lines).
- 03-5.4-9/10/11/12: source_pack.py + check_team_source_pack; FindingUnknowns + body; adapters/filesystem.py
  (`SqlDraftRepository` imported directly; adapters `__init__` exports it); manifest `oc_app/modules/schedule/**`.
- 03-5.1-10: roster rows lose `mcp_grants`/`mcp_bindings` (stored metadata unchanged). The page label 「建议配套的外部工具」
  is done in P9 together with the roster-only page (the current page never showed connectors).
- TA-N3/03-5.2-4/R1-9/TA-N12: ops.py texts, windows-vps-operation.md, HumanAgentCoIntent.md. Pins changed: team/ops,
  team/ops/govern, team/ops/inspect/inspect-team, team/windows-vps-operation, team/HumanAgentCoIntent (pins.py --write).
- Counts: Runtime nodes unchanged 265 (finding-unknowns was never a node); seed unchanged; HUMAN_ROUTES 86.
- Checks: backend 6 failures, all baseline (2 expertcompose external baseline failures deleted with the feature);
  storage relational/preflight OK, transactions = baseline 4; selftest_team_usage OK; workspace tsc/test 115/lint OK,
  web tsc/19/check:migration (19 Surfaces, 49 actions, 111 fixtures).

## P9 — Team member origin and page (commit bbb65f3f3)
- R1-S6-1/03-5.5-9/TA-N7: `ProfileDescriptor.origin` ("builtin"|"captured") + `title` (node name; to_dict always
  has both). graph_team.TeamGraphProjection.build: origin = captured iff node id starts with `DRAFT_PROFILE_PREFIX`
  ("oc.rt.profile.", what graph_team_drafts mints for add_profile; seed/core-upgrade nodes are "oc.rt.node.*"), so an
  update_profile on a built-in member keeps it built in (asserted in test_graph_managed after the dev rename).
  Static catalog → builtin. `list_roster.groups` = {内置, 我沉淀的, 培养中}; candidates get origin "candidate".
- Team page: collection reads only `/v1/team/roster` (rosterMember parses origin/title/hand/division/mcp/graph_version);
  `teamTree` query is `enabled` only with a member selected (body + capabilities); space page portal and drafts reads
  gone. Facts row 「建议配套的外部工具」 (roster `mcp`) + 「由你的 Agent 自己接入」 (03-5.1-10 label, moved here from P8).
  DEVIATION: "团队页网络请求只剩名册一份" holds for the collection; an opened member also reads the tree (its body
  and capabilities are not in the roster).
- R1-S6-3: `_save_drafts(..., decided=True)` puts `profile` (typed body's profile, else draft name) into the change
  scope; change_notices adds a second subject `oc-app://team/member/<profile>` and names the member in the summary
  (scheme had to be oc-app: Message refs allow only known schemes — message module not touched). Team history rows:
  graph_team_drafts commit reason is now `draft_reason()` = "Team draft <id> · <profile>: <title>";
  bootstrap/space.py ManagedTeamSpace.history parses it (`parse_draft_reason`, strips the port's appended
  "Team-subject:" lines) → row `reason`=title, `profile`, `draft_id`. Frontend activityFromHistory maps a row with
  profile to object {kind: member}; summary 「改动了成员「x」：title」. The team.change notice still covers the whole
  Team area (object null) so one dot keeps working across members. Older commits (reason without profile) stay team-wide.
- add_profile metadata `project` default "one-creator" → "*".
- R1-S6-2: Action team/capture-member (target member, group new, order 30) + actions/capture-member.md. New Skill
  node: Runtime 70/77/119 = 266; programs 147 (`_PINS` + NEW_FIXTURE_IDS `review-fixture-action-team-capture-member`);
  test_graph_managed/native 266; check_routing_surface skill 77; check_actions member list; check_http_api
  /v1/actions count 27; action-catalog.fixture.json regenerated (48; it also lacked B4's agent/rename+disconnect).
  Agent actions are not in action-inventory.yaml (that lists HTTP writes) → check:migration unchanged (49 actions).
- Pre-existing, fixed: test_graph_team `len(profiles) 39` → 38 (module has no unittest.main, so run_checks runs 0 tests
  there and never saw it; ROSTER has 38 since round one).
- Not run: web Playwright ui-contract (team fixtures still serve portal-derived roster rows without origin → all
  builtin; managed-team-native needs parent native evidence).
- Checks: backend 6 failures = baseline subset (after fixing check_http_api count and test_graph_http groups);
  storage relational/preflight OK, transactions baseline 4; workspace tsc/test 115/lint; web tsc/19/migration/lint;
  client tsc.

## P10 — Agent backend (commit 622a34658)
- R1-2/R1-S6-8/TA-N6: space AREAS += "agents" (paths.py, watcher, archive root detection). tree("agents...") and
  file("agents/...") are admin-gated read-only like work/ (entries carry area "agents"); root lists 4 areas.
  Export walks agents/; import skips agents/ (`agents: {skipped}` in the preview + a limits sentence; frontend shows
  「Agent 自述（跳过）」 when non-zero). Path unchanged (content/agents/connection-<24>/self.md).
  AgentSelfDescriptionApplication gets `history` (services passes self.file_history): keep_file before, record
  op "write", actor = Agent label. check_agent_records covers tree/file/history/version (needs a founder principal);
  check_space covers root areas, export and import skip.
- 05-F6/R1-14: SourceSelector kind Literal["upload"] (session_ref/agent_ref kept as None-only fields so stored runs
  still load); request() refuses other kinds with the old message before validation. `request_changes` removed
  (allowed_decisions, decide branch, frontend contract type, ui-contract fixtures). overview() takes no args, no
  agents/sources (facade, Tool list-sources, frontend api/queries/key `agent.knowledge()`; mobile calls it with no
  args). decide-reconciliation description changed → role map regenerated (pins/seed unchanged).
  `_changed(run)`: agent://<key> (event "session", aggregate) when an Agent requested the run, else the target
  project's `project` change; never `work`. change_notices: an `agent` change makes a notice only for the events
  session-archived / self-description (otherwise only a page refresh), so run progress does not spam 消息.
  TeamCandidatePolicy defaults were done in P8.
- 05-F9: services `_authorized_agents` adds `client_name`; leases `agent_kind_from_client_name` (claude→claude-code,
  codex, copilot, pi as a token) else "unknown"; Agent page kindLabel 「尚未登记 · <kind>」 / 「尚未登记 · 种类未知」.
- TA-N11: repository list_runs(owner, limit, client_id="") filters with json_extract on requested_by.client_id;
  list_sessions passes it (no 200-run window).
- Docs: portfolio.md (reconciliation + self-description), handbook 10.
- No MCP node change (Runtime 266), no migration, no route change.
- Checks: backend 6 failures = baseline subset; storage relational/preflight OK, transactions baseline 4; workspace
  tsc/test 115/lint; web tsc/19/migration (19/49/111)/lint; client tsc.

## P15 — System backend and page deletions (commit 426a74dfe)
- 08-A4: resident/connections (Role, Skill diagnose-connection, list/get/report-observation) + /v1/resident/connections,
  /connection, report kind `connection` (repository refuses it; CHECK constraint unchanged), ConnectionBackend port,
  CONNECTION_STATES/connection_ref/resident-connection ref scheme, manifest `counts.connections`. Role `resident`
  instructions/descriptions rewritten (pin changed, _NAVIGATION "Use connections for" span removed → converted 137).
  Architecture ResidentCapabilities text changed (pin updated). Audit receipt schemes keep `resident-connection` (history).
  Hermes (in-repo provider): mcp_client no longer requires the connection Tool, KINDS without connection, queued
  connection evidence is acknowledged and dropped, conversation_reporting no longer records it; hermes tests updated
  (test_report_delivery, test_bridge_completion, integration/test_resident_public_mcp pass;
  integration/check_resident_domain fails on a pre-existing `validate_automation` missing).
- 04-13/SF-N7 + 08-D4: 信息集成 page, information.queries.ts, keys.information, residentApi.connections, views
  residentConnections/residentConnectionsPage, contract ResidentConnection*; phone Agent tab (MobileAgentSurface),
  mobile-compat.ts, mobile-context.tsx, compat-return banner, manifest shortcut; /m/chat → replaceState /m.
- 05-F14 + 06-F38: substrate/machines, capabilities/infrastructure (root −5 nodes), modules/operations adapters/api/domain/
  service (instance address/update + messages.py/learning_messages.py stay — messages.py OperationsMessages now has
  no caller except its check; 自动化 scope, left), 5 routes, ops/observe (doctor, infra_view), tools/infra,
  docs/generated/infra-system-view.md, ops/migrations/infra-to-ops-host-paths.sh, doctor cron line, infra-validate.yml,
  check_infra_{domain,edges,expectations,health_projection,procedures}, check_operations_domain; oc-owned-resources
  ops.health-projection row. Architecture BusinessDomainSpec infrastructure removed (Architecture 17→16 roles);
  architecture `deployment` source now points to tools/architecture/contracts/system/owners.yaml. Frontend:
  infra-surface, assemble.ts no longer reads /v1/operations/catalog (`infra` stays as an always-empty shape in
  AuthorityReadSet — candidate for P17 dead-code sweep).
- R1-12: external-tools tab, /v1/system/external-tools, agent_gateway connector, contract external-tools.ts; without
  account.manage the 接入与权限 page shows a one-line note instead of the external-tools fallback.
- R1-7 etc.: agentgateway required project (+ its L3 bridges, feature l3-bridges, legacy_compose_projects entry),
  substrate/tool_access (gateway, github, lark, playwright), core.yaml units/probes/env rules, startup-catalog rows,
  owners.yaml (agentgateway, lark-mcp, playwright-mcp, github-mcp, machine-catalog), OC_GATEWAY_URL/TOKEN (+ .env.example
  GITHUB/COINTENT/L3 lines), provision_external_tools (+ selftest, gate/integration lists), generate_gateway_config
  (+ CI lines); .gen/ops/core regenerated (generate_runtime --check PASS). selftest_deploy_plan: agentgateway fixtures →
  windows-bridges, team.optimize claims → team.govern; test_external_agent_separation updated; check_product_topology
  asserts no OC_GATEWAY and no substrate/tool_access.
- NOT deleted: cli-proxy-api router (substrate/inference/router, port 8317, core.yaml unit + required file + probe,
  owners.yaml row): hermes/instances/cron and conversation compose use http://cli-proxy-api:8317 as their model URL
  (Hermes cron feeds 自动化 › 定时). oc_app/hosts/dmz_proxy (L3 box) is now without its consumer (the gateway) — left.
- SF-N9: oc_app/runtime/compose.yaml and ops/compose/stack.yml are still used by the ops/ Docker core-host chain
  (ops/deploy/oc.py, startup-catalog, docker-compose.yml); not by the native runtime. Not deleted.
- Routes: system=integrations|infra → system=health; connection_view=external-tools → members (route.ts,
  surfaces.yaml legacy_match on system.health, 8 retired-* fixtures + retired-external-tools).
- Counts: Runtime 67/76/113 = 256; programs 143; HUMAN_ROUTES 78; expected_tool_count 113; check:migration
  17 Surfaces / 49 actions / 112 route fixtures; workspace npm test 115; web script tests 18 (one mobile test merged).
- Left for P18: System E2E journey mobile-control.spec.ts (C130–C132 drive /m/chat), Playwright specs edited not run.
- Docs: design (composition, capabilities, collaboration, governance, cockpit, floorplan, operations, observability,
  README index), handbook 00/06/08/10/13/14/15, runbooks/resident-provider-onboarding, ops/README.
- Checks: backend 6 failures = baseline subset; storage relational/preflight OK, transactions baseline 4; workspace
  tsc/test/lint, web tsc/tests/migration/lint, client tsc OK; ops selftests deploy_plan/startup_catalog/host_cron +
  test_external_agent_separation pass.

## P16 — System tabs and shell (commit 249a4ef11)
- 08-C7: 系统 = 文件 · 设置 · 诊断 at `v=system`. `system` ∈ files | settings | health | architecture (default files,
  always explicit); 设置 tabs via new param `settings_view` (address | update; members = default, dropped);
  诊断 = surfaces system.health + system.architecture with page tabs 健康 / 架构 (`surfaces/system/diagnostics-tabs.tsx`,
  health's 数据源/存储 and architecture's 声明/运行 became ViewNavigation under it). Surface `system.connections` renamed
  `system.settings`; surface order now files, settings, health, architecture (surface.ts = surfaces.yaml).
  route.ts: `onboardingToSystem()` runs after all aliases: integrations/infra → health; files/health/architecture keep
  their params; everything else (connections, members/address/update, external-tools, unknown) → settings
  (address/update carried into settings_view); `connection_view` stays legacy-only in ROUTE_PARAM_ORDER. Bare
  `v=onboarding`, connection_view machines/add → Agent and programs → Agent › 接入新 Agent unchanged.
  `settings_view` added to ROUTE_PARAM_ORDER/history (push), route-fixtures route_params/history, pwa/policy.js.
  Nav node ids now system-files / system-settings / system-diagnostics (诊断 is current on system.architecture).
- 08-D8: SurfaceWorkspace calls `useSeen("system", "oc-app://system")` while the 系统 domain is open. NOTE: today no
  Message type of module `system` is an `update` (only operations.* action_required, cleared by their source), so this
  clears nothing until a system change notice exists; the 自动化 half untouched.
- 08-D3: `enabledComponents`, `ALL_HOME_COMPONENTS`, the component filter and every nav `component` field deleted;
  `navigationBranchesFor(platform?)`. `HomeComponentId` stays in contract/home.ts (home payload type).
- 08-A7: Agent and 工作 have no sidebar children (their page tabs remain); 自动化's 4 unchanged. Branch current-ness
  for agent.* / work.* added in navigationNodeIsCurrent. Command palette loses the 接入新 Agent / 依赖图 destinations.
- 08-D6/SF-N10: deleted frontend/client/src/index.ts, client/src/app/chrome/WorkspaceCommandPalette.tsx, the
  `@frontend/client` tsconfig path and package.json `exports`; client README updated.
- 08-D7: `resource.refresh` (「重新读取」) registration removed from SurfaceWorkspace; `app.refresh` stays.
- 08-D10/SF-N2: OAuth consent page title 「授权访问 OC」, protected-resource `resource_name` "OC MCP"; Runtime MCP
  presentation (zh/en title, description, gateway verbs) and Architecture MCP presentation "One Creator" → "OC"
  (+ check_mcp_presentation, check_routing_surface, check_architecture_service, check_mcp_oauth_http). Handbook browser
  title "OC Handbook · ContextOctopus". No pin change; the role map carries the Architecture presentation, so mcp-role-map.v2.json was regenerated (description + digests; md unchanged) and the capability manifest recompiled.
  NOT changed (listed): push titles `oc_app/modules/notifications/application/service.py:149,161`,
  `agent_delivery.py:35`, `frontend/web/src/pwa/sw.js:40` (自动化); `frontend/client/host/package.json` "author":
  "One Creator" (installer/signing metadata, CN=One Creator in tests); MCP instruction bodies of team profiles
  automation-operator / copilot-operator (pinned; automation-operator is 自动化); `distribution/render/renderer.py`
  author; Architecture role description in oc_app/architecture/roles.py:209; test fixtures using a project titled
  "One Creator".
- 08-B6: 「停用」(not 恢复) and project 「移除」 open an alertdialog (same Dialog pattern as 撤销会话) and act only on
  「确认停用」/「确认移除」; 「暂停全部派发」 untouched.
- Other: message-navigation operations link, files-surface hrefs, storage/health.py target refs (provider_snapshot
  → settings), storybook story, host resource-stream ui-test → `v=system`. Docs: handbook 00/01/12/13/14/15,
  cockpit.md, cockpit-floorplan-system-v1.md, deployment/README.md.
- Counts: check:migration 17 Surfaces / 49 actions / 139 route fixtures (+27: v=system current forms, retired-onboarding-*
  for every old combination). workspace npm test 115; web script tests 18; HUMAN_ROUTES / MCP nodes unchanged.
- Playwright specs edited, not run: web ui-contract core/layout/smoke/files/a11y/handbook-admission/release-quality,
  client desktop-workspace, e2e-system health-and-architecture + admission-lifecycle. core.spec's route-policy block was
  run under node (passes). Still stale from earlier packages (P18): smoke program-access blocks, e2e
  program-access.spec.ts / triage-lifecycle.spec.ts.
- Backend: run_checks → 7 failures, 6 = baseline subset + check_node_catalog_introspection (role map stale after the
  presentation rename) → fixed by regenerating the role map, check re-run passes. Not re-run in full afterwards.
  Frontend: workspace tsc/lint/test 115, web tsc/lint/18 script tests/check:migration, client tsc/lint, check-system-e2e OK.

## P17 — frontend common (commit 83cfb0d6c)
- 07-5: 工作 › 项目自动化 removed (work-automation.tsx, surface `work.automation`, WorkView "automation", its CSS).
  route.ts `workAutomationToProject` (runs last in migrateAliases): `v=work&work_view=automation&project=<slug>` (and the
  retired `ptab=work&work_view=automation` form) → `v=projects&obj=project:<slug>&path=resources`; without a real project
  → the board. surfaces.yaml projects.overview legacy_match extended; fixture `work-automation` → `retired-work-automation`.
  Per-project dispatch pause stays in 自动化 › 执行 (the project page's 暂停 is the project lifecycle, not dispatch).
- 07-4/SF-N3/08-D2: ProjectDirectory lost `showContext`/`resources` (breadcrumb + resource rows) and their CSS;
  deleted operationsQueries.graphHistory, probeQueries.health, probeApi.health, HealthProbe, keys operations.graphHistory /
  probe.health. Automation's three dead queries untouched.
- 07-7/08-D9: surfaces.yaml canonical_route = `/cockpit?v=…`; new FloorplanId `R-resource-page` (slots ribbon/collection/
  object/rail) for agent.*, projects.*, team.*, work.* (surface.ts, floorplans.tsx); header `sources`/`updated_at`.
  `check:migration` now runs with `--experimental-strip-types`, loads frontend-core through workspace/scripts/test-loader.mjs
  and fails on drift of ids/order, floorplan, route_params, platforms, canonical_route (must resolve to its surface) and on
  any route fixture whose canonical/surface differs (verified it bites by breaking yaml on purpose).
- 07-8/02-18: `TASK_STATUS_LABEL` in contract/task.ts (待办 可以开始 进行中 卡住 完成 已归档) used by work-page statusLabel,
  task-dag, phone MobileTaskDetail; texts 阻塞→卡住 / 就绪→可以开始 in work page, lease panel, create form, work direct-action
  hints in oc_app/capabilities/work/actions.py (no MCP node; action-catalog fixture equals `list_actions(kind="all")`).
  工作 says 托管 (create form, lease panel, task facts, notices). resource-page.tsx doc comment = the template rules
  (irreversible write → confirmAndCall; waiting/empty/failed read display; status words; 托管).
- 07-10: create-task link to 自动化 › 执行 uses onNavigate (CreateTask/CreateTaskDialog take `onNavigate`, dialog closes first).
- R1-S6-6: glyphs for the 15 catalog actions that had the dot (incl. agent.rename/disconnect, team/capture-member,
  automation/review); workspace test asserts every served catalog action has a glyph (npm test 116). ≤1100px: ribbon wraps,
  scope+legend take their own row; layout.spec test at 1000/760px (fails without the CSS); screenshots
  `.../scratchpad/b6/shots/layout-ribbon-legend-{760,1000}.png`.
- Counts: check:migration 16 Surfaces / 49 actions / 139 fixtures.

## P18 — tests and baseline (commit f87a219e0)
- System E2E rewritten to the current pages (static check + tsc on e2e-system only; real run on the test machine):
  J08 project-resources (ribbon 上传/移动/回收, ＋ 新建目录, restore via strip 「恢复」 = POST /v1/space/restore),
  J03 task-lifecycle (ribbon 新建任务/改状态/归档, dependency added in the Task facts with Enter, DAG checked without `sel`),
  J07 team (roster groups, member capability; NEW C065 培养中 candidate + Review draft card, read-only), J06 only C051/C055
  (retired 信息集成 link lands on 诊断; API checks unchanged) and C053 (promotion decided on the project page Review card;
  e2e/system/seed.py now also seeds the `project.knowledge-promotion.pending` Message the real projection publishes),
  J09 (程序访问 → 已允许: key issued via API, listed without secret, two-step revoke = DELETE /v1/account/credentials/hand/…;
  C083 device link unchanged), J14 mobile (three tabs; /m/chat → /m). ALSO stale and rewritten (not in the plan list):
  J02 project-materials (pre-round-one project tabs) and J16 agent-lease-control (answer on Review card; steer/pause/stop from
  the ribbon). support/task-dag.ts waits for the 依赖图 tab instead of a removed region. coverage-manifest titles/paths/cases
  updated (kept the original JSON layout). `check-system-e2e.mjs` OK.
- R1-21/SF-N5: wire-baseline.json = the 113 current Runtime Tool refs from mcp-role-map.v2.json (36 stale out, 44 in).
- 06-F29 test side: flipped to enforced and passing: check_mcp_oauth_http, check_resident_surface, check_actions, hermes
  test_report_delivery. Left at `OC_AUTHORIZATION_ENFORCED=0` (fail enforced: their EnvironmentTokenVerifier/in-process
  principals have no Authorization grants; converting means provisioning accounts + grants per host): check_single_facade_host
  (403 on team drafts), check_runtime_http, check_application_root ("authenticated principal is required"),
  check_distribution_facade (already a baseline failure before the mode matters, can't verify). check_runtime tests the
  EnvironmentTokenVerifier class itself. e2e/system/stack.mjs: already enforced; EnvironmentTokenVerifier only as the hand's
  authentication adapter — needs the live stack to replace, left. Old compose files: P15/ops scope.
- R1-11 Playwright (headless Chromium; base = temp worktree of a6476098a in scratchpad b6/wt-base):
  web ui-contract first run 31 failed / 135 passed; at base the same specs had 5 failures. Classified:
  * caused by round two, fixed: actions (P5 暂停/继续, P12 改名/断开), agent-adapters + setup ×9 + layout:210 + smoke M6 (P13:
    `/v1/distribution/setup` had no mock → `setupContractV3` in fixtures.ts + mockProbeApi route; setup.spec moved to the v3
    contract, optional-Client tests replaced), layout:68/:284/:92 + client palette (P16 sidebar 文件·设置·诊断, no 工作/Agent
    children), managed-team ×4 + smoke M8 ×3 + a11y + client team-object (P9 roster-only collection: `teamRosterFromTree`
    server-shaped roster with origin/title; mockM8OperationsApi serves it), mobile-independent (P15 phone Agent tab),
    smoke loopback link (P14 official origin from server-info), smoke M9 (P12 rename/disconnect, 它自己来领),
    resource-stream web ×2 + client ×1 (P11 dropped `effective_permissions` from the account row →
    oc_app/tests/resource_stream_fixture.py computes it; passes with OC_DESKTOP_PYTHON=.venv python).
  * pre-existing, fixed: handbook-admission (帮助与文档 is a menuitem).
  * environment: managed-team-native (needs OC_TEAM_TREE_WIRE_EVIDENCE_DIR), mobile-pwa under the ui-contract config (passes
    with its own playwright.pwa.config.ts after `npm run build`), resource-stream without OC_DESKTOP_PYTHON (system python3
    has no contexture).
  Final: web 166 specs (minus release ×2, pwa, native) all pass (one resource-stream ECONNRESET under 3 workers, passes on
  rerun); client 93 passed / 3 skipped / 0 failed (macos-window now passes). Client output PNGs restored, not committed.
- Final backend run (b6.json, after P17+P18): 6 failures, all in the baseline (check_distribution_facade,
  test_runtime_instruction_reviews_native, check_oc_app_architecture, check_vertical_ownership, check_domain_layout,
  check_product_entrypoints); no new failures. Frontend: workspace tsc/test 116/lint (4 baseline warnings), web tsc/18 script
  tests/check:migration/lint, client tsc, check-system-e2e OK. Storage selftests not re-run (no migration touched).
- The temporary base worktree (a6476098a) was removed after the comparison.

## P19 — current docs (commit 6000f0c37)
- Handbook 00 (no component filter; client enters the Workspace, Agent › 接入新 Agent when no Agent; 开启托管), 01 (sign-out
  revokes the session token, Agents unaffected; component sentence removed), 02 (one setup source, Agent page shows kind
  guess / 种类未知, 改名/断开, 托管 option), 04 (new section 整理内容: create never overwrites, mkdir/move/trash only in
  笔记/资料, recycling into the space history + strip 「恢复」, pause/continue, archive irreversible; no list paging),
  05/07/15 (托管 instead of 自动驾驶 for the create option; one set of status words; 改状态, 卡住 → 完成 when deps done,
  换到当前版本, comment source, dependency refusal, 「加上游 #」), 08 (Agent and member rows in the action table; Agent page
  buttons exist now), 10 (与托管分开), 14 (component sentence removed; Agent 改名).
  Automation-side 自动驾驶 wording in 06/09 and handbook README left (自动化 scope).
- Design: application.md + mcp.md ten Runtime roots (infrastructure gone; application.md also listed `message` → `automation`);
  capabilities.md action table (project pause/resume, work upgrade-profiles, agent rename/disconnect on the object) and
  48 = 27 + 21; portfolio.md (navigation snapshot sentence removed; owner/description defaults, project.v3; Resource paths,
  etag create-only/409, PROJECT_EDITABLE_COLLECTIONS, recycling into history + /v1/space/restore); knowledge.md, http.md
  (/v1/projects GET only, project-resources ops); work.md (task-context role, dependency refusal, plan_receipt_ref only,
  read-only status reads, leases end on close, calling credential, comment `via`, status words, 换到当前版本);
  work-planning-two-stage-disclosure.md end-state wording; governance.md (no distribution receipts; setup contract v3 +
  /v1/distribution/setup + launcher redirects); security.md (OAuth-only Agents, disconnect/rename, no anonymous credential
  list, session revocation table, last_seen throttle); operations.md end-state wording (validator history-narrative gate);
  e2e.md J09 wording. Product P-0001 capability rows (access, project, work, information).
- R1-10: docs/codex-onboarding-runbook.md deleted; docs/README.md row removed by hand (gen-design-index --ops also drops
  the local-only firewall runbook row — not ours, reverted). R1-18: new docs/releases/unreleased.md (draft release notes:
  visible changes of both rounds, upgrade/compat notes, the two manual clean-ups). frontend/client/README.md first-screen text.
- Checks: validate-adr (OC_DOC_LIFECYCLE_STRICT=1) pass (fixed: operations.md history narrative, Resource/Role glossary
  links); selftest_doc_lifecycle PASS; selftest_current_system_docs OK; check_current_system_docs PASS (67);
  check_newcomer_acceptance rc 0; design/work indexes unchanged; web script tests 18 pass (incl. build-handbook).

## P20 — ADR, results, handoff, log, skeletons
- docs/adr/0168-agents-connect-by-oauth-and-oc-calls-no-model.md (+ README index via gen-adr-index; 146 ADRs).
- Design doc: status line + 「实施结果」 section at the top (real numbers, every row that differs, out-of-scope fixes,
  what is left). Backlog: 「第二轮实施结果」 status table (every one of the 132 design rows listed once: done / done
  differently / partial / deferred; checked by script) + header note.
- docs/briefs/data-action-round2-handoff.md (both rounds' test-machine list), this log as docs/briefs/data-action-round2-log.md
  (playbook appended), docs/briefs/oc-data-action-inventory/11-skeletons-after-round2.md generated by
  scratchpad/gen_after_round2.py (copy of gen_after_round1.py with a new header): routes 78, tables 51 (+43 CREATE names
  not live), Runtime 67/76/113 = 256, actions 48; README row added. 09 and 10 untouched.
- Final backend run after P19 (b7.json): 6 failures, all in the baseline; no new failures (fixed since baseline:
  test_distribution_entrypoints; 14 checks removed with their features, 2 added). Frontend: web script tests 18 pass.

## 附录：操作手册（实施期间版本）

> Round two. Scope rules (product owner, 2026-11-22): the 自动化 tab and its backend (router, messages, 执行/hosting
> helper, 定时, information-event pipeline) and the multi-member system are OUT — do not change them except where the
> round-two design explicitly says so (server-side compat for the hosted-machine revocation path; the Work lease caller of
> `_credential_facts`; removing the vision-LLM enrich call). Durable-list tables: never drop, never delete rows.
> Baseline for round two: `.../scratchpad/r2impl/baseline.json` (142 checks, the same 9 failing as round one).
> Round one's full log is in the repo: docs/briefs/data-action-round1-log.md — read it for gotchas.

### Round-two playbook

Repo: /home/kexing/one-creator, branch `feat/data-action-round2` (already checked out in the main checkout).
Plan: docs/briefs/data-action-round2-implementation-plan.md (packages and batches).
Design: docs/briefs/data-action-round2-design.md (decisions per row). Inventory: docs/briefs/oc-data-action-inventory/.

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
- Full backend run: `.venv/bin/python /tmp/claude-1001/-home-kexing-one-creator/475d90bc-f4ab-470e-ae31-4ad7bc8c6883/scratchpad/r2impl/run_checks.py <out.json>`
  (about 160 checks, several minutes). Baseline results: `.../scratchpad/r2impl/baseline.json`. A package is done when
  the set of failing checks is a subset of the baseline failures (checks that were deleted together with the feature
  are fine). Compare with `.../scratchpad/r2impl/compare.py <new.json>`.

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

#### What D1 actually did and learned (verified 2026-11-22)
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
- Append a short section for your package to `.../scratchpad/r2impl/LOG.md` with the same content (create if missing).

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

### Learned in B1 (P1–P3, 2026-11-22) — CURRENT NUMBERS, supersede the round-one values above
- After B1: migrations 46 (registered), tables 54 (+ledger counted), ledger applied 31 / baseline 15; preflight declared
  tables 41; Runtime MCP 69 / 76 / 127 = 272 nodes; `HUMAN_ROUTES` 93 (`check_single_facade_host.py` two asserts);
  `capabilities.yaml` expected_tool_count 127; `check_routing_surface.py` EXPECTED_COUNTS tool 127;
  instruction programs unchanged. Workspace `npm test` = 115 pass.
- Migration tail: `RETIRED_DROPS` in retired_schemas.py is now THE append-only tail chain, not only drops. An entry
  `("<owner>.v<N>", (), "<prelude name>")` is a schema-only migration (owner = text before `.v`), e.g. `account.v6`.
  Any new migration (P4 project_tree_cutover, P5 project field rewrite, P6 Work evidence tables) must be appended to
  this tuple — do NOT add a separate Migration after `*retired_drop_contributions()` in storage.py: topological
  ordering would let later chain entries overtake it and break the ledger-prefix rule. Add the SQL by name in
  `_prelude()`; keep the CREATE text in the owner module (preflight scans account/sql_store.py, object_db.py etc.).
  Next free numbers: `retired.drop.v8`, `account.v7`.
- Per new migration in selftest_relational.py: initialize 46→, `tables, 54`, ledger applied 31→, `[0,0,46]`,
  `newer ... 47`, `fetchone()[0], 46` (two places), `check()["migrations"], 46`; in test_bad_structure regex-bump every
  `schemas[-N]` by the number of new migrations, extend the `schemas[-23:]` list and add dependency asserts; in
  test_project_tree_upgrade `schemas[:-21]`, registered/LIMIT 21 and its list. test_work_objectdb_store: list + `registered"], 11`.
- selftest_oc_owned_preflight: besides the 41 count and the resources json rows, `test_account_registry_...` lists the
  sql.account tables, and `test_default_and_measured_results...` needs some dataset with unknown writer
  (now `sql.legacy-direction`; `sql.hand-host` is gone).
- Tool description changes: `generate_graph_seed.py` output does not change (seed holds no Tool descriptions);
  only mcp-role-map.v2.json changes. Role description/instruction changes: role.py, presentation.py (en+zh),
  check_routing_surface ROUTING_DESCRIPTIONS (zh), `_PINS`, and the fixture's `instructions` + `source_sha256`.
- A removed Tool: check_application_root expected tool list, capabilities.yaml ref line, wire-baseline.json line,
  fixture `index` row, test_graph_managed (3×) / test_runtime_instruction_reviews(_native) node and execution counts.
- HTTP: `ContextConflict` (platform/context_storage.py) → 409 through routing.py's "*Conflict" rule. Project text
  writes are create-only without an etag. `ApiRoute.accepts` restricts body fields of a route; `_`-prefixed body keys
  are refused on every kwargs route. QueryController (GET /v1/projects, /v1/work/*, team GETs) answers 403 on
  PermissionError now.
- Work: `WorkApplication.task_closed` is wired to `work_lease_api.end_task_leases` in services.py (merge point with B4);
  lease app credential = `_calling_credential`; `_credential_facts` remains only for `_automation_actor`.
- check_account_http_session spins up a real OC App (subprocess) — good place for HTTP-level account assertions.

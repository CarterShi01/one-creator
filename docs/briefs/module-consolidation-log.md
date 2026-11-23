# 模块收拢：实施日志

> 逐包实施记录，由各批次执行者与协调者写成，原文保留（英文为主）。文中的 `<scratchpad>/...` 是实施期间的临时目录（夹具、
> 同输出比较的输出、B0 托管图存储），已不存在；`<repo>` 是开发机上的仓库检出。
> 汇总见[交接](module-consolidation-handoff.md)；与设计不同的地方见[设计稿](module-consolidation-design.md)的「实施结果」。
> 附录是实施期间使用的操作手册（第二轮手册加上本批的差异）。

## P0 guards — commit 38d0a86c3 (branch feat/module-consolidation, on master 86011cacb)

The 10 commits from the test machine after round two (releases 0.4.22–0.4.24, native server/release-host fixes,
system E2E seed, live sweep with opaque refs) touch none of the P0 files.

What changed
- `storage/storage-ops/migration-identities.json` (new): 49 rows, ledger order, `[id, owner, version, checksum,
  deps_json, baseline]`. `selftest_relational.test_registered_migration_identities_match_the_frozen_list` passes on the
  tree and asserts that a changed owner string (and a dropped tail migration) is detected (`identity_drift`).
- `tools/architecture/generate_graph_seed.py`: `RENAMED_REFS` (empty now), helper `renamed()`, `build()` returns
  `(value, added, removed, moves)`, `--write/--check` print `renamed`. `--check` still `ok`, 256 seeded nodes.
  Unit test `ManagedSettingsTests.test_seed_generator_keeps_the_old_id_for_a_renamed_ref` (old id kept, renamed ref
  not in `removed`, inert after write, refuses an entry whose old ref still exists).
- `oc_app/bootstrap/graph_managed.py`: `bound_to_retired(seed, head, current_ids)` + `ManagedOCGraph.bound_to_retired()`.
  `oc_app/bootstrap/graph_admin.py::compatibility`: bound check first → `error "bound_to_retired"`, `migratable False`,
  list of `{node_id, ref, binding_id, retired_node_id, retired_ref}`; all other initialized results carry
  `bound_to_retired: []`; `core_nodes_retired` result now also lists the ids. Store test
  `test_user_tool_bound_to_a_retired_tool_refuses_the_core_upgrade` (bind `team/qa/read-team-role` from
  `team/ops/inspect/get-role`, drop that ref from the manifest → reported, upgrade refused).
- `tools/verification/check_domain_layout.py`: `COMPONENT_MODULES` table + `layout_errors()` function; `space` added.
  Result on this tree: only `operations missing api/ domain/ adapters/` (still a failing check until P2, as planned).
  Component path exercised by hand on a throwaway tree (match, missing component, missing layer, plain+component overlap).
- Batch baseline: `baseline.json` (130 checks, 6 failing) was already recorded by the coordinator; the P0 run is identical.
- Extra for later packages (not committed, scratchpad): B0 managed graph stores with the four §4.3 edits and an
  `audit/append` binding — `b0-graph/`, builder `make_b0_graph_stores.py`; see PLAYBOOK.

Deviations: none from the plan row. Additions: `core_nodes_retired` list in the compatibility result (plan §四.8 asks
to read it back); B0 graph stores.

Checks
- run_checks: 130 run, 6 failed = baseline set exactly (no new failures, none fixed; check_domain_layout still fails but
  only on `operations`).
- selftest_relational 28 OK (was 27 + new test); selftest_oc_owned_preflight 32 OK; selftest_transactions same 4
  baseline failures (auth_bootstrap, all_owner_repositories, cold_assembly, v1_frozen_upgrade).
- Frontend untouched.

## P2 system module — commit 98b71a952 (branch feat/mc-p2, worktree wt-p2, on P0 38d0a86c3)

What changed
- New component module `oc_app/modules/system/` (`__init__` re-exports every component's public names):
  - `instance/` = ex `operations/application` (api + application). New `instance/api/facade.py`: `InstanceAddressAPI`,
    `InstanceUpdateAPI` Protocols (status/change, status/request). `....kernel` relative imports → `oc_app.kernel.permissions`.
  - `health/application/` = ex `operations/messages.py`, `operations/learning_messages.py`, `platform/storage_health.py`
    (application layer only). Still imports `oc_app.modules.message.api.MessageSink` (P7 changes it).
  - `distribution/`, `plan/`: moved with their four layers unchanged.
  - `oc_app/modules/operations|distribution|plan` and `oc_app/platform/storage_health.py` are gone.
- Callers: services.py (5 import lines only, lines ~54/64/67/85/98 — no construction changes), runtime.py,
  condition_reconciliation.py, http_api/distribution.py, 7 tests, tools/distribution/compile_capability_manifest.py.
- Paths: `deployment/product-source-manifest.json` (require_native `oc_app/modules/system/plan/**`, stamp path),
  deployment/README.md, `storage/core/path-boundary-allowlist.json` (path, owner `system`, and line 65→37: the entry was
  already stale at baseline; check_path_boundary now 0 denied), `oc-owned-resources.json` derived.indexes reader,
  check_product_entrypoints + check_external_agent_core_exit file lists, e2e/coverage-manifest.json paths
  (`oc_app/modules/system/**`), dependencies.yaml (3 rows: source `system`), facts.yaml (distribution-bundle owner
  `system`), docs/design/20-modules/governance.md code evidence, fixture strings in frontend/web/ui-contract/fixtures.ts
  and hermes legacy fixture txt.
- `check_domain_layout`: operations/distribution/plan out of MODULES; `COMPONENT_MODULES = {"system": {"instance":
  ("api","application"), "health": ("application",), "distribution": LAYERS, "plan": LAYERS}}` → passes.
- `tools/architecture/check_oc_app_architecture.py`: now loads COMPONENT_MODULES from check_domain_layout (single source)
  and checks each component as module `system/<component>` (layers per table; imports into another component must target
  its api). Without this the move added two errors (system missing layers; http_api import of `system.distribution.api`
  flagged as bypass). Its remaining errors are the two baseline ones (http_api/changes.py space.domain, graph_admin argparse).
  Later component modules (automation) only need their COMPONENT_MODULES entry.

Deviations
- Dead `OperationsMessages` evidence ref pointed at the long-deleted
  `oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml`; changed to
  `repo://one-creator/oc_app/modules/system/health/application/messages.py` so the old-path grep is 0. Message types
  (`operations.*`) and subject refs (`operations://...`) unchanged.
- health has only the application layer (design named none); instance got a Protocol api.

Checks
- run_checks (worktree): 130 run, 5 failed. vs baseline: fixed `check_domain_layout` and `check_vertical_ownership`;
  one "new" failure `check_node_catalog_introspection` is environmental (needs `vendor/contexture/spec/...`, which the
  worktree lacks) — fails identically on the b0 worktree. check_product_entrypoints, check_oc_app_architecture,
  check_external_agent_core_exit: output compared with b0, only baseline failures remain.
- Same-output check (scratchpad `mcimpl/p2_compare_outputs.py`, run in b0 with old imports and wt-p2 with new):
  PlanAccess.status, InstanceAddress/InstanceUpdate.status, StorageHealth, DistributionApplication setup_contract /
  launcher / windows_launcher / setup_guide / setup_redirect and the capability manifest build — byte-identical.
- Protected release: `protect.collect` on a copy of oc_app with the real rules: 9 plan modules all native, stamp applied
  at `oc_app/modules/system/plan/application/access.py`. deployment tests test_protect / test_product_sources /
  test_build_bundle OK (unittest; no pytest in venv).
- selftest_relational 28 OK (identities unchanged); preflight 32 OK; transactions same 4 baseline failures.
- Frontend: web tsc -b OK, check:migration OK, check-system-e2e OK; e2e/inventory.test.mjs 1 failure same as b0.
- Old-path grep (`modules[./](operations|distribution|plan)`, `platform[./]storage_health`, excluding docs/): 0.

## P1 audit (item D) — commit 7c07b5859 (main checkout, feat/module-consolidation)

What changed
- Deleted: Role `audit` + Tool `audit/append` (`oc_app/capabilities/audit/`), route `POST /v1/receipts`, `AuditAPI.append` /
  `AuditApplication.append`, Architecture `one-creator-business/audit` (BusinessDomainSpec + pin), presentation zh/en entries,
  `_PINS["audit"]`. Seed `--write`: removed exactly `["audit", "audit/append"]`, renamed none.
- New port `ReceiptWriter.record(owner_ref, payload)` in `oc_app/modules/audit/api/facade.py`; `AuditApplication.record`
  (= `append_owned`) implements it; composition passes `self.audit_api` as the writer.
- Receipt callbacks moved out of services.py: `work/adapters/lease_receipts.py::WorkLeaseReceipts(writer, owner_ref)`,
  `message/adapters/receipts.py::MessageReceipts(writer)` (P7 moves it into automation/inbox/adapters),
  `account/adapters/lifecycle_receipts.py::AccountLifecycleReceipts(writer, caller_ref, clock)`. services.py edits: 3 imports,
  3 `audit=` lines, the three `_audit_*` methods removed, unused `hashlib`/`json`/`task_ref` imports removed.
- dependencies.yaml: work/message/account → audit `ReceiptWriter` rows. facts.yaml audit-record writer text.
- graph_admin.compatibility: the migratable compile-error branch (e.g. `binding_not_found`) now also carries
  `core_nodes_retired` (a retired seeded Tool fails compile before the retirement check, so without this the list never showed).
- Frontend: `views/records.ts` deleted; `retryRecord`/`audit` in routes.ts, its test, `RecordAppendRequest`/`AuditStatus`
  removed; action-inventory `record.retry` removed; client-data.test.cjs probes `/v1/automation/seen`.
  check_human_single_facade's same-origin probe uses `POST /v1/automation/seen` instead of `/v1/receipts`.
- check_audit_domain rewritten around ReceiptWriter (no MCP root; asserts only `GET /v1/receipts` on audit_api).

Numbers: Runtime 67/76/113 → 66/76/112 (254 nodes); Architecture 15/1/5; programs 143 → 142; HUMAN_ROUTES 77;
expected_tool_count 112; fixture index 180, programs 106. Workspace npm test 115; migration check 16 Surfaces, 48 actions.

Verification
- GET /v1/receipts same as B0: `<scratchpad>/p1/receipts_fixture.py` drives the wired `work_lease_api.audit`,
  `message_api.audit`, `account_api.audit` (incl. caller-owner fallback) with a fixed clock on B0 (worktree at 38d0a86c3) and P1:
  list_receipts, list_security_receipts and raw record rows (id, owner_ref, …) identical.
- B0 graph stores (`<scratchpad>/p1/graph_upgrade.py`, output `graph_upgrade.out`): edits store → compatibility
  `binding_not_found`, migratable, core_nodes_retired = the two audit ids, bound_to_retired []; upgrade_core upgraded, all four
  edit nodes present, compatible after. audit-bound store → `bound_to_retired` naming `team/qa/append-receipt` → refused.
- run_checks: 130 run, 6 failing = baseline set exactly. test_graph_managed rerun after the last edit: 24 OK.
- selftest_relational 28 OK, preflight 32 OK, transactions same 4 baseline failures.
- Frontend: tsc workspace/web/client OK; workspace test 115 pass; lint OK; web scripts 18 pass; check:migration OK;
  client-data.test.cjs 15 pass.

Not done / notes
- Token selector alias `audit` → dropped is P12 (design §7.6); until then a token whose `contexture_select` names `audit`
  fails as unknown selector (none known).
- `ApiRoute.adapter == "payload"` branch in http_api/routing.py has no route using it now; left in place.
- Current docs (http.md etc.) left for P13; only the generated mcp-role-map.md changed.

## Coordinator: B1 merged (P2 → P1 order effectively; one conflict in dependencies.yaml resolved by keeping both: ReceiptWriter rows + system as source). Full run: 5 failures, all baseline; check_domain_layout fixed. Reference: a6af9328f.

## P3 agent module (item A, code) — commit e7de54c6c (main checkout, feat/module-consolidation)

What changed
- `git mv oc_app/modules/reconciliation oc_app/modules/agent`; `application/service.py` → `application/sessions.py`, class
  `ReconciliationApplication` → `AgentSessions` (old name kept as an alias in sessions.py, exported by application).
  Port `ReconciliationRepository` → `SessionRepository`. Kept unchanged: domain, adapters (`ObjectDbReconciliationRepository`),
  `versions.py` names (`ReconciliationTargetVersion`, used by graph_managed).
- New: `application/roster.py` (`AgentRoster.authorized_agents` / `router_candidates` / `kind_aliases`, module functions
  `calling_credential`, `kind_aliases`), `application/lifecycle.py` (`AgentLifecycle.disconnected` → `WorkPresence.forget_client`),
  `application/module.py` (`AgentModule`: `.sessions`, `.self_description`, `.roster`, `.lifecycle`, `.presence` setter,
  `.disconnected`). Ports added: AccountCredentials, OAuthClients, WorkPresence, ProjectWriter, TeamDrafts. api/facade:
  `AgentSessionsAPI` (was ReconciliationAPI), `AgentSelfDescriptionAPI`, `AgentRosterAPI`. Module imports no other module
  (renewal horizon `REFRESH_TTL_SECONDS` is injected from bootstrap).
- services.py: `self.agent = AgentModule(...)` built just before `work_lease_repository` (it has to exist before
  work_lease_api, which takes `connections=self.agent.roster.authorized_agents`); `self.agent.presence = self.work_lease_api`
  afterwards; `account_api.agent_disconnected = self.agent.disconnected`; automation `connections=...router_candidates`;
  work/work_lease `credential=calling_credential`, `agent_aliases=kind_aliases`. `reconciliation_api` / `agent_self_api`
  are now the module's `.sessions` / `.self_description`. Removed `_calling_credential`, `_authorized_agents`,
  `_agent_connections`, `_agent_kind_aliases` and the now unused `Mapping` import; `_credential_facts` + `_automation_actor` kept.
- HTTP: `ApiRoute.alias_of` field; six new `/v1/agent/{overview,session,sessions(GET),sessions(POST 201),session/decision,
  session/resume}`; the six `/v1/reconciliation/*` routes carry `alias_of`. HUMAN_ROUTES 77 → 83 (check_single_facade_host
  asserts both counts plus "every /v1/reconciliation/* is an alias of an existing /v1/agent/* path"). Change-event
  `read_path`s still say `/v1/reconciliation/sessions` (frontend unchanged, behaviour frozen).
- Callers: storage.py, retired_schemas `_prelude` (import only), graph_managed (import only), capabilities/reconciliation/role.py
  (dropped the typed import of the module api — the architecture check refuses capability `reconciliation` importing module
  `agent`; P4 merges it into capabilities/agent), tests check_agent_records, check_reconciliation_contract,
  test_reconciliation_target_versions. check_domain_layout MODULES: reconciliation → agent.
- Ledgers: facts.yaml `source-reconciliation-plan` owner_module/readers `agent`; dependencies.yaml 4 rows agent→account/work/
  project/team (no account→agent or work→agent rows: they are callbacks and would make a cycle). Registry
  `sql.agent-sessions` (owner agent, migration_batch reconciliation.v1); preflight scans `agent/adapters/schema.py`, 38 → 41.
- Doc: docs/design/20-modules/portfolio.md code-evidence paths (other current docs left for P13).
- Removed stale untracked `__pycache__`-only dirs oc_app/modules/{operations,plan,distribution} from the main checkout (left
  over from P2's merge); they made check_oc_app_architecture report two extra errors.

Verification
- Pairwise: `check_agent_records.check_agent_paths_match_reconciliation_aliases` runs one person's session lifecycle
  (request, replay, invalid request 422, get, missing 404, overview, sessions, decision, repeated decision 422, resume,
  sessions) on fresh stores with a fixed clock and fixed uuid4, once on /v1/agent/* and once on /v1/reconciliation/*:
  all 11 (status, body) pairs identical; also asserts route table pairing (channel/operation/status, alias_of).
- check_account_http_session (disconnect clears presence) passes.
- run_checks: 130 run, 5 failing — all baseline; check_domain_layout fixed (as after B1). selftest_relational 28 OK
  (identities unchanged), preflight 32 OK, transactions same 4 baseline failures. generate_graph_seed --check ok (254 nodes).
- grep `modules\.reconciliation|modules/reconciliation/` outside docs: 0. Frontend untouched.

Deviations / notes
- No `api/types.py` and no `AgentActor` (nothing needed them). `AgentModule` lives in `application/module.py`, exported from
  the package `__init__`.
- `check_reconciliation_*` / `test_reconciliation_*` test files keep their names (TEST_MODULES unchanged).

## P4 agent MCP (item A, MCP) — commit c526dede6 (main checkout, feat/module-consolidation)

What changed
- `git mv capabilities/reconciliation/role.py → capabilities/agent/sessions.py`; package `capabilities/reconciliation` gone.
  Tools renamed: list-sources→`agent/list-session-targets`, list-sessions→`agent/list-sessions`, get-reconciliation→`agent/get-session`,
  request-reconciliation→`agent/submit-session`, decide-reconciliation→`agent/decide-session`, resume-reconciliation→`agent/resume-session`.
  Schemas/read_only unchanged; descriptions of get-session / decide-session drop the word reconciliation. Still call
  `services(tool).reconciliation_api` (channel name kept).
- `agent` root: description now "...and archive their sessions; not Tasks." (role.py + presentation zh/en); instructions = old text
  minus "Session records are under reconciliation." + `sessions.PROTOCOL` (the 8 steps, tool names replaced, first sentence
  "Session records follow this protocol exactly.").
- Actions: archive-session / organize-sessions `uses` = list-session-targets, list-sessions, submit-session; resume `uses` = list-sessions.
  Bodies name `agent/...` Tools; no "reconciliation" in the three bodies or the agent root instructions.
- `RENAMED_REFS` 6 entries; seed `--write`: removed `["reconciliation"]`, renamed 6. Node ids verified identical to P3 seed.
- `_PINS`: reconciliation removed; agent + 3 actions re-pinned. `_NAVIGATION["reconciliation"]` → `_NAVIGATION["agent"]` (5 spans,
  so `converted` 137 unchanged). Architecture: `one-creator-business/reconciliation` → `one-creator-business/agent` (owner "Agent",
  runtime_ref `agent/get-session`), pin replaced. Helper to recompute pins: `<scratchpad>/mcimpl/pins.py [--fix]`.
- ORDER NOTE: run `compile_capability_manifest.py` BEFORE `generate_mcp_role_map.py` (architecture validation reads the manifest
  for runtime_ref drift).
- Tests: check_routing_surface (roots, titles, role 65), check_mcp_presentation, check_application_root, routing_cases fixture
  (expected_refs agent), runtime-authored-inventory (index rows renamed in place, reconciliation row/program removed),
  NEW_TOOL_FIXTURE_IDS key `agent/list-sessions`, counts 142→141 programs, 254→253 nodes, check_agent_records uses agent refs.
  capabilities.yaml policy_exceptions + tool lines; wire-baseline; docs/design/20-modules/portfolio.md MCP refs.

Numbers: Runtime 66/76/112 → 65/76/112 (253); Architecture 15/1/5; programs 141; expected_tool_count 112 unchanged.

Verification
- B0 stores (`<scratchpad>/mcimpl/p456/graph_upgrade.py <b0-graph> ref=id...`, output p456/p4_upgrade.out): edits store →
  binding_not_found/migratable, core_nodes_retired = reconciliation root + the two audit ids, bound_to_retired []; upgrade_core
  upgraded; all 6 session Tool ids sit at their new agent/* paths; edits (a)–(d) present. audit-bound store refused (bound_to_retired).
- run_checks: 130 run, 5 failed = same set and same tails as P3. test_graph_managed 24 OK.
- selftest_relational 28 OK, preflight 32 OK, transactions same 4 baseline failures.
- Note: `test_architecture_instruction_reviews` asserts 19 reviews but gets 16 — already wrong before P4 (it was 17 at B0, and
  run_checks never runs it: no `unittest.main`). Not touched.

## P7 inbox + P8 router (item E) — commits 5886c524c (P7), 332547b51 (P8) (worktree wt-e, branch feat/mc-e1, on P3 e7de54c6c)

P7 — what changed
- `git mv oc_app/modules/message oc_app/modules/automation/inbox`; `bootstrap/change_notices.py` → `inbox/adapters/change_notices.py`;
  the P1 receipt adapter moved with the directory (`inbox/adapters/receipts.py`). `configured_message_recipient_ref` (bootstrap/
  message_integrations.py) → `inbox/adapters/recipient.py::configured_recipient_ref` (message_integrations keeps only
  `ProjectKnowledgeMessageProjection`). `MessageAPI` → `InboxAPI` (inbox.api); `MessageActor` stays in inbox.api.
- New `automation/api/producer.py` (`MessageSink`, `MessageConflict`, leaf). `automation/assembly.py`: `assemble_automation(relational,
  clock, caller_id, principal_exists, receipts, changes, notification_observer)` builds the Inbox (+ MessageReceipts) and subscribes
  AgentChangeNotices; `Automation.message_sink(producer_id, recipient=None|"caller")`; `standalone_sink(producer_id, relational, clock,
  principal_exists)` used by condition_reconciliation.
- services.py: one `self.automation = assemble_automation(...)`; `message_api = automation.inbox`; idea top3, project knowledge, work
  dispatch sinks = `automation.message_sink(...)`; `_information_notice` publishes through `message_sink("information.ingress",
  recipient="caller")` (stays in services until P10). `self.message_repository` attribute dropped (unused).
- Producers import `MessageSink` from `oc_app.modules.automation.api`: work lease_messages, system/health (2), message_integrations,
  http_api/message_commands. http_api/message.py imports `InboxAPI, MessageConflict` from `automation.inbox.api`.
- Ledgers: dependencies.yaml rows message→ / →message became automation (contract `MessageSink`); facts.yaml principal-addressed-message
  owner/readers automation; oc-owned-resources `sql.message` owner `automation` + paths; owned-boundary-exceptions path; selftest paths;
  domain.yaml implemented_by; docs/design message.md / automation.md code-evidence paths. check_domain_layout MODULES: message removed.
- check_automation: new `import_direction_errors()` (AST): `automation/api/**` imports nothing under oc_app.modules but itself; a
  component imports only itself, `automation.api`, and `<allowed>.api` (`COMPONENT_IMPORTS` table; add rows in P9–P11), never
  `assembly` or the package root; plus a red fixture.
- Transitional (P7 only): check_oc_app_architecture had one extra error (http_api/message.py → automation.inbox.api seen as bypass
  while automation was still a plain module); gone in P8.

P8 — what changed
- `git mv` automation/{application,domain,adapters,api/facade.py,README.md} → automation/router/; `AutomationAPI` → `RouterAPI`.
  `automation/api` = `AutomationModule` Protocol (facade.py) + producer.py; package root exports only AutomationModule/MessageSink/
  MessageConflict. New automation/README.md.
- router/application: `WakeGate` Protocol in wake.py (P9 moves it to delivery.api), `RouterConnections.is_router_connection` in
  connections.py, `seat_for_client` added to the `AutomationRepository` port.
- assembly: `Automation` (non-frozen) gains `router_repository`, `router`, `wake_gate(deliver)`, `attach_router(work, leases, actor,
  readers, connections, changes)` (injects inbox + module_of/is_external), `is_router_connection()`; module fn
  `router_connection_check(relational)` (catches sqlite3.OperationalError like the old `_router_seats`).
- services: assemble_automation now runs before the fanout (observer = late-bound lambda to `self.notification_fanout.publish`);
  `self.automation_repository = automation.router_repository`; fanout uses `automation.wake_gate(agent_publisher.publish)`;
  `automation_api = automation.attach_router(...)`. authentication.py: `_router_seats` deleted, uses `router_connection_check`.
- check_domain_layout: `COMPONENT_MODULES["automation"] = {"api": (), "inbox": LAYERS, "router": LAYERS}`; automation out of MODULES.
  check_oc_app_architecture `_target_module`: `oc_app.modules.<m>.api.*` of a component module with an `api` component = (`<m>/api`,
  layer `api`) — otherwise every import of `automation.api.producer` is flagged. P9–P11 only add their component rows.

Verification
- Same-output fixture `mcimpl/p7/producers_fixture.py` (real ApplicationServices on fresh stores, fixed clock, patched token_hex):
  work dispatch publish/open_for/resolve, idea top3, information notice (caller recipient), project knowledge pending/resolve, an
  Agent change notice, inbox list, host-watchdog CLI path (standalone_sink) publish+resolve; P8 part: router overview/attention/
  list_messages, seat save, wake gate coalescing, router_connection_check vs old `_router_seats`, RouterCeilingVerifier claims, the
  composed fanout. Start commit vs P8 head: byte-identical. P1 `receipts_fixture.py`: identical (message disposition receipt incl.).
- run_checks (worktree, `mcimpl/run_checks_e.py`): P7 and P8 each 130 run, 5 failed = baseline set minus check_domain_layout/
  check_vertical_ownership, plus environmental check_node_catalog_introspection (no vendor/contexture in the worktree).
  check_product_entrypoints fails only on check_distribution_facade, as at the start commit.
- selftest_relational 28 OK (identities unchanged), preflight 32 OK, transactions 3 failures (auth_bootstrap, all_owner_repositories,
  v1_frozen_upgrade): cold_assembly now passes by coincidence — its stale `len(repositories), 11` matches after
  `message_repository` left ApplicationServices.
- grep `modules[./]message\b|modules/message/|modules[./]automation[./](adapters|application|domain)` outside docs/: 0.
  Production code outside automation imports no MessageApplication/BoundMessageSink/ObjectDbMessageRepository (tests, storage
  selftests and e2e/system/seed.py still import inbox internals to build fixtures — read the P7 criterion as production code).
- Frontend untouched; MCP nodes, capabilities text, seed, team untouched.

Notes for P9–P11
- assembly signature will grow (push publisher, agent publisher → fanout inside assembly); then the late-bound observer lambda and
  `services.automation_wake_gate` wiring can go. `services.automation_repository` is kept only as a channel/attribute.
- Remaining `information.ingress` notice is still `services._information_notice` (P10 moves it into sources).

## P5 team/ops flattened (item B) — commit 18e952453 (main checkout)

What changed
- `git mv capabilities/team/ops.py → management.py`: Roles Inspect/Govern/TeamOps deleted; `management_skills()` (inspect-team,
  govern-team-change) and `management_tools()` (12 Tools) hang on the `team` root (role.py: skills = actions + management,
  tools = management). Team root instructions: the "沿 ops 的 inspect/govern 渐进披露" sentence replaced by
  "读团队用 `inspect-team` 与 list-roster、get-role 等 Tool；改团队只经人批准的草案，按 `govern-team-change` 办；"
  (_NAVIGATION team: 2 spans to the two Skills; `converted` 137→136).
- RENAMED_REFS +14 (dict comprehensions); seed removed exactly team/ops, team/ops/inspect, team/ops/govern; 14 ids identical.
- `graph_managed.BARRIER_PATHS = ("team/security",)`. `graph_team_drafts.BINDING_ALIASES` (12 old Tool paths → team/<tool>);
  draft_commands tries the given path first, then the alias (so an un-upgraded head still resolves the old path).
- Pins: team + 7 team actions re-pinned; three ops Role pins removed; two Skill pins renamed. Architecture: team domain
  runtime_ref + sources.py hand-management ref → `team/list-hands` (one-creator-business/team re-pinned).
- Tests: check_application_root (team-root tools == the 12, no team/ops ref), check_team_domain (opens `team`), test_graph_managed
  (barrier asserts use team/security; expertcompose barrier row is `security`; retired-binding test uses team/get-role; alias test
  keeps binding_of team/ops/inspect/get-role and asserts binding_id == id of team/get-role; NEW test
  `test_team_management_tools_on_the_root_are_not_editable_members`: update_profile list-roster → mutation_protected,
  add_profile get-role → identity_conflict), test_team_graph_authoring import, fixture (3 Roles dropped, rows renamed, team
  program re-synced via `<scratchpad>/mcimpl/fixture_sync.py [--fix REF]`), counts 138 programs / 250 nodes / role 62.
- Frontend: NEW `frontend/workspace/tests/views/team-graph.test.mjs` (Tools/Skills on the team root are not members).
- Also: capabilities.yaml (profile_delegated_tools selector text + ref lines), wire-baseline, domain.yaml, hands.py comment,
  sweep.py comment, Hermes team/cron prompt paths (`team/ops/...` → `team/...`; the Hermes team instance names Tools that no
  longer exist anyway — F9-class staleness, not fixed), docs handbook/12-team, collaboration.md, http.md.

Numbers: Runtime 62/76/112 (250); programs 138; expected_tool_count 112; workspace npm test 116 (+1).

Verification
- B0 edits store (p456/p5_upgrade.out): core_nodes_retired = reconciliation, audit ×2, team/ops ×3; upgrade migrated; (a) cto
  description kept ("B0 edit: ..."), (b) b0-check still on team/team-consult, (c) team/b0-reviewer, (d) team/qa/read-team-role
  binding equals the head's team/get-role binding (binding_id = its node id). Invoking (d) and the core team/get-role in the
  harness both reach the native get-role handler and stop at the same "Accepted Team catalog requires its explicit request
  scope" (the harness has no verified HTTP/MCP context) — parity, not a full authenticated call. audit-bound store refused.
- run_checks: 130 run, 5 failed = P4 set (tails identical except timing). Storage selftests unchanged.
- Frontend: workspace tsc, 116 tests, lint OK; web tsc OK; check:migration OK (16 Surfaces, 48 actions).

## P6 four members out (item B) — commit 597a56dd8 (main checkout)

What changed
- Deleted members: team-consult (.py/.md), project-learner (.py/.md), team-discuss (.py; its .md `git mv`'d to
  `team/actions/discuss.md` and rewritten), personal-assistant (.py; .md `git mv`'d to
  `capabilities/automation/personal_assistant.md` with a "parked for P12" HTML comment; not served; still names
  [[team-consult]] — P12 rewrites it into Skill `automation/personal-assistant`). profiles/__init__ ROSTER −4.
- New actions: `team/discuss` (group use, order 20, uses team/list-roster + team/get-role) and `project/review-portfolio`
  (collection, group review, order 10, uses project/list-projects + project/get-project; body opens work/list-tasks by name,
  no local command). Icons in workspace `resource-actions.ts` GLYPHS (⇆, ⌕); `frontend/web/ui-contract/action-catalog.fixture.json`
  regenerated from `ActionCatalog().list_actions(kind="all")` (indent=1).
- area.md / manage-area-project.md / manage-goal-project.md: `project-learner` → `project/review-portfolio` (navigation spans
  retargeted to the project action); _NAVIGATION blocks of the 4 members removed (converted 136→130); pins: 4 removed,
  2 added, 3 changed.
- `graph_managed.keep_edited_retirements(base, ours, theirs)` + `migrate_from` uses it: a retired seeded node that the old head
  edited (wire differs from old seed) is re-added to the NEW-seed side ("ours") with its old-seed subtree and retired ancestors,
  attached at its old position, presentation entries copied; NodeRefs/uses from it to still-retired nodes become Text/dropped.
  Then the plain three-way merge applies the owner's edits. migrate result has `kept_retired`. (First attempt — dropping the
  nodes from the base instead — fails: other base nodes' NodeRefs point at them.) No Contexture change, no resolutions needed.
  Unit test `test_an_edited_retired_node_is_kept_as_the_owners_node` (pure wires).
- Other refs: deployment/tests/product_runtime_probe.py (Area/Cto instead of PersonalAssistant/TeamConsult),
  hermes/selftest_layout.py (parked path), test_runtime_instruction_reviews (NEW_FIXTURE_IDS +2, ticnote assertion removed),
  fixture (4 rows/programs removed, 3 programs re-synced), check_actions ((50,29,21) + review-portfolio body has no
  python/oc_app.), check_http_api (count 29, project collection +review-portfolio). frontend/contract/consult.ts deleted
  (no importer; its allow-list named project-learner/team-consult).

Numbers: Runtime 58/78/112 (248); programs 136; actions 50 (Agent 29, direct 21); members 38 → 34 (design said 37 → 33; the
count was one off, the −4 is right); workspace npm test 116.

Verification
- B0 edits store (p456/p6_upgrade.out): upgrade migrated, `kept_retired` = [team/team-consult id]; after: compatible, retired
  list empty, (a) cto description kept, (b) team/team-consult/b0-check present (team-consult now the owner's node), (c), (d)
  binding == team/get-role; team-discuss / project-learner / personal-assistant gone. audit-bound store refused. §4.3 both groups OK.
- run_checks: 130 run; after fixing check_http_api the failure set = P5 set (check_http_api rerun alone passes).
- Storage selftests unchanged; frontend workspace/web/client tsc, 116 tests, lint, web scripts 18, check:migration OK.
- hermes/selftest_layout fails only on a missing automation/runtime/Dockerfile (environmental, not from this change).

## Coordinator: B3 merged (P4–P6 in main + P7–P8 from wt-e, no conflicts). Full run 5 failures, all baseline. Removed an untracked __pycache__-only oc_app/modules/message left by the merge — do the same after future moves (untracked __pycache__ dirs of moved modules confuse check_oc_app_architecture).

## P9 delivery (item E) — commit d6c05310c (main checkout, feat/module-consolidation, on a39fac1f6)

What changed
- `git mv oc_app/modules/notifications → automation/delivery` (4 layers kept: `domain/` is not empty — it holds SEVERITIES; the design
  said "no domain"). `application/agent_delivery.py` → `delivery/api/agent_notifications.py` (the 4 plugin contract types; api may not
  import application, and the design wants plugins on `delivery.api`); `NotificationFanout` → `delivery/application/fanout.py`;
  `NotificationAPI` → `DeliveryAPI`. New `delivery/api/wake.py::WakeGate`; router's `RouterWakeGate(WakeGate)` imports it
  (router no longer defines/exports WakeGate).
- assembly: `assemble_automation(..., caller_founder, push=None, agent_notifications=None)` builds push publisher
  (`PyWebPushProvider.from_environment()` by default), the Agent publisher (`configured_agent_notification_publisher`), the fanout
  (push, RouterWakeGate(agent publisher)), the subscription API; Inbox observer = `fanout.publish`. `Automation.delivery`, `.fanout`;
  `Automation.wake_gate()` removed (no user). `notification_observer` param removed. services: only `notification_api = automation.delivery`;
  attributes `notification_repository/notification_publisher/agent_notification_publisher/notification_fanout` gone.
- Alias file `oc_app/modules/notifications.py` (4 types, deletion condition in docstring). integrations/agent_adapters, http_api/notifications,
  storage.py, product-source-manifest allowlist → new paths. sql.notifications owner `automation` + paths; preflight test compares the
  Migration args with `[batch, "notification", 1]`. selftest_transactions cold_assembly: adds `services.notification_api.repository`
  explicitly (count stays 11 → test passes as at start). check_automation COMPONENT_IMPORTS router {"delivery"}, delivery {};
  check_domain_layout delivery = LAYERS, notifications out of MODULES.
- New test `test_agent_entry_adapters::test_a_plugin_importing_the_old_notifications_path_still_loads` (P9 criterion).

Verification
- New fixture `mcimpl/p9/automation_fixture.py` (+ `p9/plugin/p9_old_path_plugin.py`, an external plugin importing the OLD path):
  VAPID env + patched `pywebpush.webpush`; subscribe/update/test/list/delete; urgent message through the inbox observer → push + Agent
  wake; idea-top3 sink publish; router seat on → burst of 3 rings once; information ingest/overview/connections/triage/queue + delivery
  worker run_once (patched Feishu request, fixed utc_now); resident reports (manifest, providers, observation, definition, run with
  information:// result ref, 3 refused refs, list/get/output). Old output: `p9/old.json` (start a39fac1f6, worktree `mcimpl/wt-b4start`).
  P9: identical. `p9/producers_fixture.py` (P7 fixture with fallbacks: `information_api.notify`, router RouterWakeGate,
  `message_api.notification_observer` instead of `services.notification_fanout`) — start output identical to P7's `new8.json`; P9 identical.
- run_checks: 130 run, 5 failed = baseline minus check_domain_layout. check_vertical_ownership fails in the main checkout because it scans
  `.claude/worktrees/*` (environmental; baseline-listed). selftest_relational 28 OK, preflight 32 OK, transactions 3 (auth_bootstrap,
  all_owner_repositories, v1_frozen_upgrade).

## P10 sources (item E) — commit 0605bd164 (main checkout)

What changed
- `git mv oc_app/modules/information → automation/sources` (incl. declaration_data). `InformationAPI` → `SourcesAPI` (InformationActor kept).
  New `sources/application/notice.py::EventNotice(sink, clock)` (+ `EVENT_NOTICE_PRODUCER = "information.ingress"`), body identical to the
  deleted `services._information_notice`; imports only `automation.api.producer.MessageSink`.
- assembly: `assemble_automation(..., caller_permissions, authorize_sources=None)` builds `InformationApplication` exactly as services did,
  notify = `EventNotice(_bound_sink(inbox, "information.ingress", "caller", clock), clock)`; `Automation.sources`; `message_sink` now delegates
  to module fn `_bound_sink`. services: `information_api = automation.sources`; `_information_sink`/`_information_notice` gone.
  Facade `AutomationModule.sources`.
- connection_catalog `repo = parents[5]` (one level deeper; without it lark-outgress would turn "unavailable"). topology.yaml `source_ref`/
  `presence_path` → new paths. These `source_ref` strings are returned by GET /v1/information/connections — the ONLY output difference vs
  the start commit (4 lines in the fixture; states unchanged). Deliberate: keeping the old strings would point at deleted files and fail
  criterion 3's grep.
- Paths: background_workers, check_information(+_delivery), selftest_relational cold-construct list, selftest_transactions, e2e/system/seed.py,
  e2e/coverage-manifest.json, check_external_agent_core_exit, check_repository_hygiene (retired chubbyskills path now under sources),
  oc-owned-resources (sql.information owner automation + paths; outbox exception path; sql.messages writer path), dependencies.yaml
  `resident → automation (SourcesAPI)` (P11 removes it), capabilities/information/tools.py docstring, docs/design/20-modules/information.md
  code-evidence paths. check_automation COMPONENT_IMPORTS sources {}; check_domain_layout sources = LAYERS.

Verification
- automation_fixture: identical to start except the 4 source_ref strings; producers_fixture (info notice via `information_api.notify`) identical.
- run_checks 130 run, 5 failed (same set as P9). check_external_agent_core_exit (not in run_checks) fails with byte-identical output at the
  start commit (4 missing frontend files, unrelated). Storage selftests as P9.

## P11 reports (item E) — commit dc521cb22 (main checkout)

What changed
- `git mv oc_app/modules/resident → automation/reports`. `ResidentAPI` → `ReportsAPI`; `ResultRefCheck = Callable[[str], None]` port in
  reports/application/ports.py (ResidentApplication's `result_ref_authorize` typed with it).
- assembly: `Automation.attach_reports(relational, reporter, project_read, changes)` = the old services block (declarations, configured
  bindings, SqlResidentReportRepository, reported_provider_configurations, ResidentApplication); `_result_ref_check(sources, project_read)`
  closure = the old `services._authorize_resident_result_ref` (same messages/exceptions). `Automation.reports`; facade `reports`.
  services: `resident_api = automation.attach_reports(... project_read=lambda slug: self.project_api.get_project(slug))`,
  `resident_report_repository = resident_api.reports` (tests use it; also keeps selftest_transactions cold_assembly count at 11).
- Registry: new `sql.automation-reports` row (after sql.agent-sessions); preflight scans reports.py, 41 → 43. dependencies.yaml: row
  `resident → automation (SourcesAPI)` removed (internal now; 15 module edges). facts.yaml resident-provider-observation-ledger owner/readers
  automation. check_automation COMPONENT_IMPORTS reports {}; check_domain_layout reports = LAYERS, resident out of MODULES.
- Paths: storage.py, resident_http_fixture, check_resident_reports, test_product_provider_separation, hermes/tests (test_bridge_completion,
  test_report_delivery, integration/check_resident_{hermes,domain}), e2e/coverage-manifest, product-source-manifest exclude entry
  (`.../automation/reports/adapters/hermes.py`), current docs/design code-evidence lines (6 files).
- NOT changed: `hermes/compat/oc_app/modules/resident/**` (Hermes' own archived compat package; the grep criterion hits its two imports in
  hermes/tests/integration — they are `hermes.compat.oc_app.modules.resident`, not OC's module). capabilities/resident/domain.yaml (P12).

Verification
- automation_fixture identical to P10 output (so identical to start except the 4 source_ref strings from P10), incl. resident manifest,
  providers, observation/definition/run reports, the information:// result ref accepted and the three refused refs with identical
  exception types/messages. producers_fixture identical. /v1/resident/* routes are generic ApiRoutes onto the unchanged resident_api methods,
  so the API-level comparison covers their bodies (no HTTP-level diff run).
- check_resident_reports, test_resident_public_mcp, test_product_provider_separation, hermes.tests.test_report_delivery (4) and
  test_bridge_completion (11) pass. hermes/tests/integration/check_resident_{domain,hermes}.py fail identically at the start commit
  (validate_automation / oc_app.modules.schedule — long stale).
- run_checks 130 run, 5 failed (same set as P9/P10). selftest_relational 28 OK, preflight 32 OK, transactions 3 (as start).
- oc_app/modules now: account agent audit authorization automation project space system team work (+ notifications.py alias file).

Notes for P12
- Channel names unchanged (message_api, notification_api, information_api, resident_api, automation_api).
- Wake payload refs still in `automation/delivery/api/agent_notifications.py` (AgentNotificationEvent.instruction and public().reply).
- Same-output fixtures: `mcimpl/p9/automation_fixture.py` (old output `p9/old.json`), `mcimpl/p9/producers_fixture.py` (old `p9/prod_old.json`);
  start worktree `mcimpl/wt-b4start` (a39fac1f6, detached).

## P12 automation MCP (item E, MCP) — commit 5665bc508 (main checkout, feat/module-consolidation)

What changed
- One root `automation`: children `inbox` (Role, new; the 5 message Tools moved from the root), `router` (unchanged), `sources`
  (`git mv capabilities/information/tools.py → capabilities/automation/sources.py`, + `SourcesRole`, text of the old root),
  `reports` (`git mv capabilities/resident → capabilities/automation/reports/`, `ReportsRole`; definitions/runs hang directly
  on it, the `resident/automations` Role is gone and its text merged into reports). Skills on the root: `review` and the new
  `personal-assistant` (Skill per coordinator decision 1, NOT an action → action count stays 50; `personal_assistant.py` loads
  the rewritten `personal_assistant.md`: no team-consult/cto links, OC connects no personal tool, contains "外部 Agent" for
  hermes/selftest_layout). capabilities/information and capabilities/resident (incl. resident/domain.yaml, merged into
  automation/domain.yaml) are gone. application.py roots: agent project work team automation account.
- RENAMED_REFS +28 (5 inbox Tools, information root + 5, resident root + manifest + providers(+4) + definitions(+4) + runs(+5)).
  Seed `--write`: added [automation/inbox, automation/personal-assistant], removed [resident/automations] only; all moved ids
  verified identical to the P11 seed.
- `ROUTER_SURFACE = ("automation/inbox", "automation/router", "automation/review")` (authentication.py).
- Selector alias table `graph_selection.SELECTOR_ALIASES` + `alias_selector()/alias_selectors()`: longest whole-segment prefix,
  rest kept (`resident/providers/list` → `automation/reports/providers/list`); information→automation/sources,
  resident(+/automations)→automation/reports, automation/<msg tool>→automation/inbox/<tool>, reconciliation→agent (+6 Tool
  renames), team/ops(+/inspect,/govern)→team, audit→dropped; a non-empty list that drops to empty fails closed. Applied in
  `anchors()` (so managed claim ceiling + managed header) and in `hosts/service/mcp.py` (static: claim ceiling, and a new
  `AliasedHeaderSurfaceSelector` wrapping HeaderSurfaceSelector for the header). Aliasing is unconditional (old roots cannot exist).
- `resident://manifest` URI kept, `opens="automation/reports/manifest"`. Wake payload (`delivery/api/agent_notifications.py`):
  instruction "open automation/inbox", reply role `automation/inbox`, read/disposition Tools under automation/inbox.
- Text: automation root (inbox/router/sources/reports/review/personal-assistant), review `uses`+body, agent root ("under
  automation/reports"), agent/inventory body + action description, router docstring, presentation zh/en (root description extended;
  information/resident entries removed), Architecture `resident-capabilities` text + sources.py runtime refs (arch pin re-pinned;
  arch node names unchanged). _PINS: 7 renamed, resident/automations removed, 2 new, automation/agent/agent-inventory/reports/review
  re-pinned. _NAVIGATION: resident+resident/automations (4 spans) → automation/reports (3 spans): converted 130 → 129.
- Hermes: `mcp_client.MCPClient` default selection `automation/reports`; `report_refs` accepts root `reports` (deep selection) or
  `automation` (prefix reports); reporting.py selection; information instance selection `automation/sources,team,project,work`
  (service, config example, mock_bootstrap, check_contexture_surface, provider_contract allowed_role_refs), client prompts and
  inbound instruction, README, officer profile; tests (report_delivery, bridge_completion, separation, information_inbound,
  mock_startup). e2e/system/information_turn.py refs. topology.yaml source_ref → capabilities/automation/sources.py.
  docs/runbooks/resident-provider-onboarding.md refs.
- Tests: check_application_root, check_routing_surface (6 roots, skill 79), check_mcp_presentation, routing_cases
  (information case → automation), check_resident_surface (now automation/reports), check_automation_mcp (inbox tree; ROUTER_SURFACE
  reaches exactly the 5 inbox + 9 router Tools + review and not sources/reports/personal-assistant; every wake-payload ref opens;
  legacy claim [information, resident/automations/runs, audit] → {automation/sources, automation/reports/runs}), NEW check in
  check_runtime_http (real served managed wire: router-token discover = {inbox, router, review}, open sources refused;
  legacy-token claim [information, audit] → only sources, reports refused; header `resident` → only reports; resource
  resident://manifest read), test_graph_managed (new alias unit test; 249), test_resident_public_mcp (+ header `resident` alias on
  the static surface), resident_http_fixture, test_product_provider_separation imports, test_runtime_instruction_reviews
  (137 programs, 249 nodes, converted 129, fixture ids), _native 249, fixture (resident/automations row/program dropped, rows renamed
  in place, 2 programs re-synced). capabilities.yaml (tool lines + report policy_exception refs), wire-baseline.

Numbers: Runtime 58/78/112 (248) → 58/79/112 (249): Role −1 resident/automations +1 automation/inbox; Skill +1 personal-assistant;
Tools unchanged (design said Tool +1 because it planned a Tool; coordinator made it a Skill). Roots 6. Architecture 15/1/5.
Programs 136 → 137. expected_tool_count 112. Actions 50 (29/21) unchanged. HUMAN_ROUTES unchanged.

Verification
- B0 graph stores (`p456/graph_upgrade.py`, output `p12/upgrade.out`): edits store compatibility binding_not_found/migratable,
  core_nodes_retired = P6 list + resident/automations, bound_to_retired []; upgrade migrated, kept_retired [team-consult];
  id-checks: automation/sources, automation/reports, automation/inbox/get-message, sources/queue-delivery, reports/manifest,
  reports/definitions, reports/runs/report, reports/providers/diagnose-provider, team/get-role all carry their B0 ids; (a)–(d)
  present, (d) binding == team/get-role. audit-bound store refused. (The invoke probe now stops at
  `authorization_authority_inactive` for both the bound tool and core get-role — identical at the start commit a39fac1f6, so
  harness/env, parity holds.)
- Same-output fixtures (p9/automation_fixture.py → p12_auto.json vs p11_auto.json; producers_fixture → p12_prod.json vs
  p10_prod.json): only intended differences — wake payload instruction/reply refs (3 events), the topology source_ref string, and
  the router's contexture_select claim (`automation` → the three exact paths). Everything else byte-identical.
- run_checks 130 run, 5 failed = same set as P9–P11 (check_distribution_facade, test_runtime_instruction_reviews_native,
  check_oc_app_architecture [2 baseline errors only], check_vertical_ownership, check_product_entrypoints); compare.py: 0 new.
- selftest_relational 28 OK (identities unchanged), preflight 32 OK, transactions 3 (auth_bootstrap, all_owner_repositories,
  v1_frozen_upgrade) as start. Hermes: test_report_delivery, test_bridge_completion, test_information_inbound, test_mock_startup OK;
  tests.integration.test_resident_public_mcp (real Hermes sender over HTTP) 4 OK; test_separation 1 error identical at start commit
  (`connection` evidence kind); selftest_layout only the environmental automation/runtime/Dockerfile.
- grep (non-doc, excl. history docs, hermes/compat, hermes legacy/docs): `resident/…`, `information/…` MCP refs, old message Tool
  paths, `audit/append`: 0 outside the alias tables (graph_selection, generate_graph_seed RENAMED_REFS, graph_team_drafts) and the
  alias tests. Remaining `team/ops` hits are `/api/team/ops/assistant` HTTP strings, P5's alias tables and their tests.
- Frontend untouched (no MCP refs there; HTTP paths unchanged).

Notes for P13
- Current docs still describing the old roots: docs/design/30-interfaces/mcp.md ("十个根 …"), docs/design/20-modules/automation.md /
  information.md / message.md MCP sections, frontend/contract/external-agent-integration.md (only HTTP), ADR 0169 draft says Tool
  personal-assistant → it is a Skill (decision 1).
- Old Hermes against new OC fails with "Resident root not uniquely disclosed" (the header alias maps `resident` to
  automation/reports, whose root is named `reports`) — as designed; release note.

## P13 docs + final acceptance (main checkout, feat/module-consolidation)

What changed
- Current docs: docs/design/20-modules/modules.md (module map per design §十二, the 「前端一级入口 ↔ 后端模块」 table as §2, component
  modules in §3, six MCP roots, code evidence → agent facade / automation producer / assembly / check_domain_layout), automation.md
  (five components table, dependency direction, MCP: inbox/router/sources/reports + review + personal-assistant, ROUTER_SURFACE, delivery
  fanout + plugin path), message.md (→ 「收件箱」, Automation's inbox component, MessageSink, automation/inbox), information.md (→ 「外部事件与可靠
  送达」, sources component, event notice), governance.md (System module with four components; reports section), portfolio.md (§2 Agent
  会话, /v1/agent/* paths, reconcile_* tables and alias), 30-interfaces/mcp.md (six roots, sub-Roles, node ids kept/bound_to_retired,
  ROUTER_SURFACE, SELECTOR_ALIASES), http.md (/v1/agent/* rows, /v1/reconciliation/* alias row, GET /v1/receipts only), application.md
  (six roots; ActionCatalog lists Automation), capabilities.md (50 = 29 + 21, 组合审查, 组织讨论, non-button Skills), composition.md
  (Agent/Automation/System, assemble_automation, channel names), collaboration.md (team management Tools + team/discuss), glossary owner
  Module (ten, component modules), light Resident/Information wording in integrations/observability/data/authorities/runtime/operations/
  task-automation-api. design README index regenerated (gen-design-index). Handbook 04/08/12: 组合审查, 组织讨论.
  `oc_app/modules/automation/README.md`: delivery/sources/reports rows and the assembly wiring (it listed only inbox/router).
- design-branches.yaml `owns` ids (information, message, reconciliation) kept: they are doc-responsibility ids, not packages.
- ADR 0169 (status accepted; personal-assistant = Skill; numbers as built) + docs/adr/README.md via gen-adr-index (147 ADRs).
- Design doc: status line + 「实施结果」 section (actual numbers table, every deviation, final acceptance, what could not be proven).
- docs/briefs/module-consolidation-handoff.md, docs/briefs/module-consolidation-log.md (this log + PLAYBOOK appendix, paths anonymised),
  docs/releases/unreleased.md (three batches; six roots; four members out + two new buttons; no migrations; POST /v1/receipts; bound tools;
  Hermes together; old token selectors; plugin import path).
- Removed untracked __pycache__-only dirs oc_app/modules/automation/{adapters,application,domain} (left by P8's move).

Final acceptance (第六节)
1. oc_app/modules = account agent audit authorization automation project space system team work (+ notifications.py alias file);
   check_domain_layout passes.
2. Runtime roots 6; Runtime 58/79/112 = 249 (design ≈ 58/78/113: personal-assistant is a Skill); Architecture 15/1/5.
3. Migration identities 49 OK (selftest_relational 28 OK); tables 51; RETIRED_DROPS diff vs P0 = the one `_prelude` import line.
4. HUMAN_ROUTES 83 (6 alias_of); check_agent_records pairwise OK; p9 automation_fixture / producers_fixture on HEAD byte-identical to
   P12 outputs (vs start: only wake payload refs, router contexture_select, topology source_ref).
5. B0 graph stores (p456/graph_upgrade.py → p13/upgrade.out): identical to P12 output — edits migrated, kept_retired [team-consult], (a)–(d)
   present, 9 moved ids kept, (d) binding == team/get-role; audit-bound refused. Bound-tool invoke: both stop at
   authorization_authority_inactive (same at start commit) → authenticated call left for the test machine.
6. Router visibility: check_runtime_http + check_automation_mcp pass in the full run.
7. Frontend: tsc workspace/web/client OK; workspace 116 pass (plan said 115: P5 added one); workspace + web lint OK; web scripts 18 pass
   (incl. handbook build); check:migration 16 Surfaces, 48 actions, 139 route fixtures; check-system-e2e OK.
8. Docs: validate-adr strict 147 OK; selftest_doc_lifecycle PASS; selftest_current_system_docs OK; check_current_system_docs PASS (67);
   check_newcomer_acceptance rc 0.
- run_checks (p13.json): 130 run, 5 failed = baseline minus check_domain_layout; compare.py 0 new. selftest_oc_owned_preflight 32 OK;
  selftest_transactions 3 failures (auth_bootstrap, all_owner_repositories, v1_frozen_upgrade).

## 附录：操作手册（实施期间版本）

> 本批的手册是第二轮手册（[第二轮实施日志](data-action-round2-log.md)附录）的延续：开头的说明写本批的范围，
> 中间几节是第二轮原文，最后一节「Module consolidation — guards added by P0」是本批新增的。

> MODULE CONSOLIDATION batch (after rounds one and two, which are merged to master). Plan:
> docs/briefs/module-consolidation-plan.md; design: docs/briefs/module-consolidation-design.md.
> Scope: items A (agent module), B (team management as Tools/actions), C (system module), D (audit as platform service),
> E (merge automation, message, notifications, information, resident into one automation module). The owner ALLOWS the
> automation backend to be restructured in this batch, but its BEHAVIOUR must not change (same HTTP paths, tables,
> message types, waiting_on/attention rules). Multi-member system stays. Durable-table rule unchanged.
> Migration ids and their owner strings in the ledger must stay byte-identical.
> Baseline for this batch: `<scratchpad>/mcimpl/baseline.json`.

### Round-two playbook

Repo: <repo>, branch `feat/module-consolidation` (already checked out in the main checkout).
Plan: docs/briefs/module-consolidation-plan.md (packages and batches).
Design: docs/briefs/module-consolidation-design.md. Inventory: docs/briefs/oc-data-action-inventory/.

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
- Python: `<repo>/.venv/bin/python` (contexture is installed editable from vendor/). Run checks as
  modules from repo root: `.venv/bin/python -m oc_app.tests.check_work`. Scripts under tools/ need `PYTHONPATH=.`.
- Node 22: `export PATH=<scratchpad>/node/node-v22.12.0-linux-arm64/bin:$PATH`
- Frontend checks (all passed at baseline):
  - `cd frontend/workspace && node node_modules/typescript/bin/tsc -b` ; same in frontend/web and frontend/client
  - `cd frontend/workspace && npm test` (98 pass) ; `npm run lint`
  - `cd frontend/web && node --test scripts/*.test.mjs` (19 pass) ; `npm run check:migration`
- Full backend run: `.venv/bin/python <scratchpad>/mcimpl/run_checks.py <out.json>`
  (about 160 checks, several minutes). Baseline results: `<scratchpad>/mcimpl/baseline.json`. A package is done when
  the set of failing checks is a subset of the baseline failures (checks that were deleted together with the feature
  are fine). Compare with `<scratchpad>/mcimpl/compare.py <new.json>`.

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
- Append a short section for your package to `<scratchpad>/mcimpl/LOG.md` with the same content (create if missing).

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

### Module consolidation — guards added by P0 (2026-11-23)
- **Migration identities**: `storage/storage-ops/migration-identities.json` freezes all 49 migrations in ledger order
  (`[id, owner, version, checksum, deps_json, baseline]`). `selftest_relational::test_registered_migration_identities_match_the_frozen_list`
  compares `registered_schemas()` against it. This batch adds no migration: NEVER regenerate or edit that file; if the
  test fails, you changed a `Migration(...)` argument, SQL text, or registration order — undo it. Moving the file that
  holds a `Migration` and changing only imports keeps it green.
- **Seed renames (MCP packages P4/P5/P6/P12)**: `tools/architecture/generate_graph_seed.py` has `RENAMED_REFS: dict[old, new]`.
  Fill it BEFORE `--write`; every moved node needs its own entry (parents and children alike — a Role move is not
  recursive; build entries with a comprehension, e.g. `**{f"team/ops/inspect/{n}": f"team/{n}" for n in (...)}`).
  `--write` then prints `renamed: ["old -> new", ...]` and `removed` lists only real retirements. The generator refuses
  an entry whose old ref still exists or whose new ref does not. Entries are inert once the seed holds the new ref;
  keep them (record of the move). `build()` now returns 4 values `(value, added, removed, moves)`.
- **bound_to_retired**: `ManagedOCGraph.bound_to_retired()` (pure helper `graph_managed.bound_to_retired(seed, head, current_ids)`)
  lists head Tools outside the seed whose binding equals the binding of a seeded Tool missing from this build's manifest.
  `graph_admin.compatibility` checks it FIRST (before compile) and returns `error: "bound_to_retired"`, `migratable: False`,
  plus the list; every other initialized result carries `bound_to_retired: []`; `core_nodes_retired` results now also
  carry the list of retired node ids. `deployment/native/control.py` turns `migratable: False` into
  `runtime_graph_incompatible` (data kept).
- **B0 graph stores** for §4.3 / final acceptance item 5: `<scratchpad>/mcimpl/b0-graph/edits/graph` (a: cto description
  updated, b: Skill `b0-check` on `team/team-consult`, c: new member `team/b0-reviewer`, d: `team/qa/read-team-role` bound
  from `team/ops/inspect/get-role`) and `.../b0-graph/audit-bound/graph` (`team/qa/append-receipt` bound from
  `audit/append`). Node ids in `b0-graph/manifest.json`; builder `make_b0_graph_stores.py`. ALWAYS work on a copy
  (`cp -a .../edits/graph <tmp>/graph`), then:
  `compiled,_,_ = cold_runtime(storage_root=<tmp>/storage, plan_lease_refresher=object())`;
  `asyncio.run(graph_admin.upgrade_core(ManagedGraphSettings("managed", Path("<tmp>/graph")), compiled, release_id="x"))`.
  Note: under `graph_admin._graph` these test-harness stores report `profile_identity_migration_required` even on the B0
  build (the harness catalog differs from the service catalog), so `upgrade_core` on B0 already returns
  `upgraded: True, migrated` — that is the B0 behaviour, not a regression. Expected after P1: audit-bound store refused
  with `bound_to_retired`; after P5/P6: edits store migrates with (a)(c)(d) intact, (b) kept as a user member.
- **check_domain_layout**: plain modules in `MODULES`; component modules in
  `COMPONENT_MODULES = {"system": {"instance": ("api", "application"), "health": (...), ...}}` — the component set must equal
  the subpackages found (a module-level facade package `api` is listed as a component with `()` layers). A module may not
  be in both. `oc_app/modules/notifications.py` (single file) is ignored. After P0 the only failure is
  `operations missing api/ domain/ adapters/`; P2 must move `operations`/`distribution`/`plan` out of `MODULES` and add
  `system` to `COMPONENT_MODULES`, and the check then passes. Each later module move updates both tables.
- Baseline commit for "same output as B0" comparisons: P0 commit 38d0a86c3 (code identical to master 86011cacb apart from the guards); `git worktree add <scratch>/b0 <hash>`.

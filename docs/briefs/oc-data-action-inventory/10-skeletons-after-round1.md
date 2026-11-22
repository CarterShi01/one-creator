# 第一轮之后的机器骨架（路由、建表、MCP 节点）

> 机器生成，反映分支 `feat/data-action-round1` 的提交 `9d5133950`（第一轮 S1–S4 后端已提交，前端 S6 未合入）。
> 基线骨架见 [09-appendix-skeletons.md](09-appendix-skeletons.md)（master `37e73a45e`，未改动）。
> 生成方式沿用 09 的生成脚本，三处改动：动作直接读 `oc_app/capabilities/action_catalog.py` 的 `ACTIONS`（含直接执行的动作）；
> 表来自一个刚完成全部迁移的空数据库（`oc_app.bootstrap.storage.storage_runtime(...).initialize()`），不再按源码里的建表语句列，
> 所以迁移过程中的临时表（`*_next`）和已被删除迁移去掉的表不在 B 表里，另列在 B2；Runtime MCP 节点来自
> `oc_app/architecture/mcp-role-map.v2.json`。

| | 数量 |
|---|---|
| 通用 HTTP 路由（`HUMAN_ROUTES`） | 94 |
| 迁移后的表（含迁移账本） | 57 |
| 源码里有建表语句、迁移后不存在的表 | 36 |
| Runtime MCP 节点 Role / Skill / Tool | 69 / 76 / 128（共 273） |
| 动作登记（全部方式，含 `available=False`） | 44 |

## 附录 A：通用 HTTP 路由全表（机器生成）

| 方法 | 路径 | channel.operation | 状态码 |
|---|---|---|---|
| GET | `/v1/actions` | actions_api.list_actions | 200 |
| GET | `/v1/plan` | plan_api.status | 200 |
| GET | `/v1/system/external-tools` | external_tools_api.overview | 200 |
| GET | `/v1/system/address` | instance_address_api.status | 200 |
| POST | `/v1/system/address` | instance_address_api.change | 200 |
| GET | `/v1/system/update` | instance_update_api.status | 200 |
| POST | `/v1/system/update` | instance_update_api.request | 200 |
| POST | `/v1/work/tasks` | work_api.create_task | 201 |
| POST | `/v1/work/tasks/upgrade-profiles` | work_api.upgrade_task_profiles | 200 |
| POST | `/v1/work/tasks/move` | work_api.move_task | 200 |
| POST | `/v1/work/dependencies/add` | work_api.add_dependency | 200 |
| POST | `/v1/work/dependencies/remove` | work_api.remove_dependency | 200 |
| POST | `/v1/work/tasks/archive` | work_api.archive_task | 200 |
| POST | `/v1/work/comments` | work_api.add_comment | 201 |
| GET | `/v1/work/comments` | work_api.list_comments | 200 |
| GET | `/v1/work/lease` | work_lease_api.task_lease | 200 |
| POST | `/v1/work/lease/control` | work_lease_api.control_task | 200 |
| POST | `/v1/work/lease/answer` | work_lease_api.answer_question | 200 |
| GET | `/v1/work/dispatch` | work_lease_api.dispatch_status | 200 |
| POST | `/v1/work/dispatch/pause` | work_lease_api.set_dispatch_pause | 200 |
| POST | `/v1/work/machines/remove` | work_lease_api.forget_machine | 200 |
| GET | `/v1/reconciliation/overview` | reconciliation_api.overview | 200 |
| GET | `/v1/reconciliation/run` | reconciliation_api.get | 200 |
| GET | `/v1/reconciliation/sessions` | reconciliation_api.list_sessions | 200 |
| GET | `/v1/agent/self` | agent_self_api.read | 200 |
| POST | `/v1/reconciliation/request` | reconciliation_api.request | 201 |
| POST | `/v1/reconciliation/decision` | reconciliation_api.decide | 200 |
| POST | `/v1/reconciliation/resume` | reconciliation_api.resume | 200 |
| GET | `/v1/project-resources/list` | project_api.list_resources | 200 |
| GET | `/v1/project-resources/read` | project_api.read_resource | 200 |
| GET | `/v1/project-resources/search` | project_api.search_resources | 200 |
| POST | `/v1/projects` | project_api.upsert_project | 201 |
| POST | `/v1/projects/pause` | project_api.pause_project | 200 |
| POST | `/v1/projects/resume` | project_api.resume_project | 200 |
| POST | `/v1/projects/archive` | project_api.archive_project | 200 |
| POST | `/v1/project-resources/write` | project_api.write_resource | 200 |
| POST | `/v1/project-resources/upload` | project_api.upload_resource | 200 |
| POST | `/v1/project-resources/append` | project_api.append_resource | 201 |
| POST | `/v1/project-resources/mkdir` | project_api.mkdir_resource | 201 |
| POST | `/v1/project-resources/move` | project_api.move_resource | 200 |
| POST | `/v1/project-resources/trash` | project_api.trash_resource | 200 |
| POST | `/v1/project-resources/restore` | project_api.restore_resource | 200 |
| POST | `/v1/project-resources/ingest-adr` | project_api.ingest_resource_adr | 201 |
| GET | `/v1/project-knowledge/promotions` | project_api.list_knowledge_promotions | 200 |
| GET | `/v1/project-knowledge/promotion` | project_api.get_knowledge_promotion | 200 |
| POST | `/v1/project-knowledge/promotions` | project_api.propose_knowledge | 201 |
| POST | `/v1/project-knowledge/decision` | project_api.decide_knowledge_promotion | 200 |
| POST | `/v1/receipts` | audit_api.append | 201 |
| GET | `/v1/receipts` | audit_api.list_receipts | 200 |
| GET | `/v1/information/events` | information_api.overview | 200 |
| GET | `/v1/information/connections` | information_api.connections | 200 |
| GET | `/v1/information/event` | information_api.get_event | 200 |
| POST | `/v1/information/events` | information_api.ingest | 201 |
| POST | `/v1/information/enrich` | information_api.enrich | 200 |
| POST | `/v1/information/triage` | information_api.record_triage | 200 |
| POST | `/v1/information/deliver` | information_api.queue_delivery | 201 |
| POST | `/v1/information/delivery-result` | information_api.record_delivery | 200 |
| POST | `/v1/team/drafts` | team_api.create_draft | 201 |
| GET | `/v1/team/drafts` | team_api.list_drafts | 200 |
| GET | `/v1/team/draft` | team_api.get_draft | 200 |
| POST | `/v1/team/draft-decision` | team_api.decide_draft | 200 |
| POST | `/v1/team/draft-graph/review` | team_api.review_draft_graph | 200 |
| POST | `/v1/team/draft-graph/dispatch` | team_api.dispatch_draft_graph | 200 |
| GET | `/v1/team/draft-graph/status` | team_api.draft_graph_status | 200 |
| GET | `/v1/resident/manifest` | resident_api.manifest | 200 |
| GET | `/v1/resident/providers` | resident_api.list_providers | 200 |
| GET | `/v1/resident/provider` | resident_api.get_provider | 200 |
| GET | `/v1/resident/automations` | resident_api.list_automations | 200 |
| GET | `/v1/resident/automation` | resident_api.get_automation | 200 |
| GET | `/v1/resident/automation-runs` | resident_api.list_runs | 200 |
| GET | `/v1/resident/automation-run` | resident_api.get_run | 200 |
| GET | `/v1/resident/automation-run-output` | resident_api.get_run_output | 200 |
| GET | `/v1/resident/connections` | resident_api.list_connections | 200 |
| GET | `/v1/resident/connection` | resident_api.get_connection | 200 |
| GET | `/v1/attention` | automation_api.attention | 200 |
| GET | `/v1/automation/overview` | automation_api.overview | 200 |
| GET | `/v1/automation/messages` | automation_api.list_messages | 200 |
| GET | `/v1/automation/message` | automation_api.get_message | 200 |
| POST | `/v1/automation/seen` | automation_api.mark_seen | 200 |
| POST | `/v1/automation/seat` | automation_api.set_seat | 200 |
| POST | `/v1/automation/seat/state` | automation_api.set_seat_state | 200 |
| POST | `/v1/automation/seat/remove` | automation_api.remove_seat | 200 |
| GET | `/v1/automation/definition` | automation_api.get_definition | 200 |
| GET | `/v1/automation/definitions` | automation_api.list_definitions | 200 |
| POST | `/v1/automation/definition` | automation_api.save_definition | 201 |
| POST | `/v1/automation/definition/restore` | automation_api.restore_definition | 201 |
| POST | `/v1/automation/work/confirm` | automation_api.confirm_work | 200 |
| GET | `/v1/automation/task-origin` | automation_api.task_origin | 200 |
| GET | `/v1/storage/health` | storage_health_api.storage_health | 200 |
| GET | `/v1/infrastructure/machines/validate` | infrastructure_api.validate | 200 |
| GET | `/v1/operations/catalog` | operations_api.catalog | 200 |
| GET | `/v1/operations/status` | operations_api.status | 200 |
| GET | `/v1/operations/resident-status` | operations_api.resident_status | 200 |
| GET | `/v1/operations/validate` | operations_api.validate | 200 |

## 附录 B：迁移后的表（机器生成）

| 表 | 定义文件 | 列 |
|---|---|---|
| `area` | oc_app/platform/persistence/object_db.py | slug, owner_ref, status, revision, created_at, updated_at, doc |
| `automation_decision` | oc_app/modules/automation/adapters/sql_repository.py | decision_id, principal_ref, message_ref, task_ref, outcome, created_at, doc |
| `automation_definition` | oc_app/modules/automation/adapters/sql_repository.py | principal_ref, version, saved_at, digest, doc |
| `automation_seat` | oc_app/modules/automation/adapters/sql_repository.py | principal_ref, client_id, state, last_check_in_at, revision, doc |
| `focus` | oc_app/platform/persistence/object_db.py | id, owner_ref, revision, created_at, updated_at, doc |
| `goal` | oc_app/platform/persistence/object_db.py | slug, owner_ref, area, status, revision, created_at, updated_at, doc |
| `hand_host_link` | oc_app/bootstrap/retired_schemas.py | owner_ref, provider, provider_host_ref, machine_ref, paired_by, created_at, revision, doc |
| `information_event` | oc_app/platform/persistence/object_db.py | event_id, source, kind, stage, priority, received_at, updated_at, doc |
| `message` | oc_app/modules/message/adapters/migrations.py | message_id, recipient_ref, producer_id, source_event_key, message_type, kind, priority, completion_policy, state, occurred_at, received_at, resolved_at, withdrawn_at, revision, payload_digest, doc |
| `message_command_receipt` | oc_app/modules/message/adapters/migrations.py | receipt_ref, principal_ref, idempotency_key, message_id, operation, request_digest, created_at, result_doc |
| `message_disposition` | oc_app/modules/message/adapters/migrations.py | message_id, principal_ref, read_at, snoozed_until, acknowledged_at, updated_at, revision, doc |
| `notification_subscription` | oc_app/platform/persistence/object_db.py | subscription_id, principal_id, endpoint_digest, endpoint, p256dh, auth_secret, enabled, minimum_severity, quiet_start, quiet_end, timezone, created_at, updated_at, last_success_at, last_failure_at, doc |
| `oc_access_revision` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, revision, updated_at |
| `oc_account_authority` | oc_app/modules/account/adapters/sql_store.py | id, state, source_digest, format_version, activated_at |
| `oc_account_credential` | oc_app/modules/account/adapters/sql_store.py | hash, label, owner, engine, kind, issued_at, expires_at, revoked, projects, last_seen, migrated, extra |
| `oc_account_device` | oc_app/modules/account/adapters/sql_store.py | user_code, code_challenge, authorization_code_hash, agent, machine_ref, machine_label, project_hint, created_at, expires_at, approved_by, approved_at, consumed_at |
| `oc_account_identity` | oc_app/modules/account/adapters/sql_store.py | issuer, subject, user_id, email, display_name, linked_at, last_login_at |
| `oc_account_identity_claim` | oc_app/modules/account/adapters/sql_store.py | email, user_id, issued_at, expires_at, used_at |
| `oc_account_oauth_client` | oc_app/modules/account/adapters/sql_store.py | client_id, client_name, redirect_uris, grant_types, token_endpoint_auth_method, created_at, revoked, extra |
| `oc_account_oauth_code` | oc_app/modules/account/adapters/sql_store.py | hash, client_id, owner, redirect_uri, scopes, resource, code_challenge, created_at, expires_at, consumed_at, extra |
| `oc_account_oauth_refresh` | oc_app/modules/account/adapters/sql_store.py | hash, client_id, owner, scopes, resource, access_label, created_at, expires_at, revoked, rotated_at, extra |
| `oc_account_user` | oc_app/modules/account/adapters/sql_store.py | id, display_name, role, status, session_epoch, permission_profile, permission_overrides, permission_revision, created_at, activated_at, last_login_at, preferences, extra |
| `oc_assistant_session_binding` | oc_app/bootstrap/retired_schemas.py | provider_id, session_id, tenant_id, principal_ref, created_at |
| `oc_authorization_authority` | oc_app/modules/authorization/adapters/sql_repository.py | id, state, source_digest, format_version, activated_at |
| `oc_authorization_import` | oc_app/modules/authorization/adapters/sql_repository.py | import_id, source_digest, counts, applied_at |
| `oc_capability_assignment` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, principal_id, profile_id, overrides, revision, created_at, updated_at |
| `oc_inbox` | oc_app/platform/messaging/sqlite_store.py | consumer, message_id, payload_hash, received_at |
| `oc_outbox` | oc_app/platform/messaging/sqlite_store.py | message_id, topic, payload_json, created_at, attempts, state, claimed_by, claimed_at, sent_at, last_error, lease_token |
| `oc_resident_report` | oc_app/modules/resident/adapters/reports.py | kind, provider_ref, target_ref, sequence, state, observed_at, payload, payload_digest, reporter_principal_id, idempotency_key, created_at |
| `oc_resident_reporter_binding` | oc_app/modules/resident/adapters/reports.py | provider_ref, principal_id, created_at |
| `oc_resource_scope` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, scope_kind, scope_ref, status, revision, created_at, updated_at |
| `oc_schedule_authority` | oc_app/bootstrap/retired_schemas.py | id, state, source_digest, format_version, activated_at |
| `oc_schedule_ownership` | oc_app/bootstrap/retired_schemas.py | resource_id, owner |
| `oc_scope_membership` | oc_app/modules/authorization/adapters/sql_repository.py | membership_id, tenant_id, scope_kind, scope_ref, principal_id, role, status, revision, created_at, updated_at |
| `oc_storage_migration` | （迁移中生成） | migration_id, owner, version, checksum, dependencies, result, applied_at |
| `oc_team_authority` | oc_app/modules/team/adapters/sql_state.py | id, state, source_digest, format_version, activated_at |
| `oc_team_record` | oc_app/modules/team/adapters/sql_state.py | kind, id, revision, position, payload |
| `oc_tenant` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, status, revision, created_at, updated_at |
| `project` | oc_app/platform/persistence/object_db.py | slug, owner_ref, status, exposure, revision, created_at, updated_at, doc |
| `project_knowledge_promotion` | oc_app/platform/persistence/object_db.py | promotion_id, project, task_id, idempotency_key, state, genre, created_at, updated_at, doc |
| `project_member` | oc_app/platform/persistence/object_db.py | project, principal_ref |
| `project_tree_cutover` | oc_app/platform/persistence/object_db.py | id, state, source_digest, format_version, applied_at, doc |
| `reconcile_operation_receipt` | oc_app/modules/reconciliation/adapters/schema.py | run_ref, operation_id, outcome, updated_at, doc |
| `reconcile_plan` | oc_app/modules/reconciliation/adapters/schema.py | run_ref, plan_digest, created_at, doc |
| `reconcile_run` | oc_app/modules/reconciliation/adapters/schema.py | run_ref, owner_ref, idempotency_key, state, revision, created_at, updated_at, doc |
| `record` | oc_app/platform/persistence/object_db.py | seq, id, owner_ref, at, kind, target_ref, outcome, doc |
| `work_agent_presence` | oc_app/modules/work/adapters/objectdb_leases.py | agent_key, principal, last_seen_at, doc |
| `work_board` | oc_app/modules/work/adapters/objectdb_store.py | project, created_at |
| `work_dispatch_control` | oc_app/modules/work/adapters/objectdb_leases.py | scope, paused, revision, note, updated_by, updated_at |
| `work_plan_change_evidence` | oc_app/platform/persistence/object_db.py | seq, event_id, project, task_id, kind, occurred_at, doc |
| `work_plan_commit_receipt` | oc_app/platform/persistence/object_db.py | receipt_id, project, plan_digest, committed_at, doc |
| `work_task` | oc_app/modules/work/adapters/objectdb_store.py | task_id, project, title, description, status, active, revision, idempotency_key, metadata, created_at, updated_at |
| `work_task_comment` | oc_app/modules/work/adapters/objectdb_store.py | comment_id, task_id, author, body, created_at |
| `work_task_dependency` | oc_app/modules/work/adapters/objectdb_store.py | task_id, depends_on |
| `work_task_lease` | oc_app/modules/work/adapters/objectdb_leases.py | lease_id, project, task_id, attempt_no, state, is_open, unsettled, token_hash, holder_key, expires_at, revision, created_at, updated_at, doc |
| `work_task_lease_event` | oc_app/modules/work/adapters/objectdb_leases.py | event_id, lease_id, project, task_id, kind, actor, summary, doc, created_at |
| `work_task_offer` | oc_app/modules/work/adapters/objectdb_leases.py | task_id, project, offered_at |

### B2：源码里有建表语句、迁移后不存在的表

这些表由删除迁移去掉、只是迁移中的临时名，或属于不在主库里的存储；建表语句按追加式迁移规则保留。

| 建表语句里的表名 | 定义文件 |
|---|---|
| `automation_attempt_binding` | oc_app/platform/persistence/object_db.py |
| `automation_lane` | oc_app/platform/persistence/object_db.py |
| `automation_runner` | oc_app/platform/persistence/object_db.py |
| `founder_signal` | oc_app/platform/persistence/legacy_message_migration.py |
| `message_cutover_guard` | oc_app/modules/message/adapters/migrations.py |
| `message_cutover_intent` | oc_app/modules/message/adapters/migrations.py |
| `oc_account_bootstrap_grant` | oc_app/modules/account/adapters/sql_store.py |
| `oc_account_invite` | oc_app/modules/account/adapters/sql_store.py |
| `oc_account_password_reset_grant` | oc_app/modules/account/adapters/sql_store.py |
| `oc_account_password_reset_request` | oc_app/modules/account/adapters/sql_store.py |
| `oc_usage_authority` | oc_app/modules/team/adapters/sql_usage.py |
| `oc_usage_cursor` | oc_app/modules/team/adapters/sql_usage.py |
| `oc_usage_event` | oc_app/modules/team/adapters/sql_usage.py |
| `oc_usage_status` | oc_app/modules/team/adapters/sql_usage.py |
| `project_adoption_checkpoint` | oc_app/platform/persistence/object_db.py |
| `project_adoption_receipt` | oc_app/platform/persistence/object_db.py |
| `project_adoption_run` | oc_app/platform/persistence/object_db.py |
| `project_automation_policy` | oc_app/platform/persistence/object_db.py |
| `project_binding_ticket` | oc_app/platform/persistence/object_db.py |
| `project_execution_workspace` | oc_app/platform/persistence/object_db.py |
| `project_intent_node` | oc_app/platform/persistence/object_db.py |
| `reconcile_binding` | oc_app/modules/reconciliation/adapters/schema.py |
| `reconcile_coverage` | oc_app/modules/reconciliation/adapters/schema.py |
| `reconcile_operation_receipt_next` | oc_app/modules/reconciliation/adapters/schema.py |
| `reconcile_plan_next` | oc_app/modules/reconciliation/adapters/schema.py |
| `reconcile_run_next` | oc_app/modules/reconciliation/adapters/schema.py |
| `task_session_binding` | oc_app/platform/persistence/object_db.py |
| `work_plan_change_evidence_next` | oc_app/modules/work/adapters/objectdb_receipts.py |
| `work_plan_commit_receipt_next` | oc_app/modules/work/adapters/objectdb_receipts.py |
| `work_task_comment_next` | oc_app/modules/work/adapters/objectdb_store.py |
| `work_task_dependency_next` | oc_app/modules/work/adapters/objectdb_store.py |
| `work_task_lease_event_next` | oc_app/modules/work/adapters/objectdb_store.py |
| `work_task_lease_next` | oc_app/modules/work/adapters/objectdb_store.py |
| `work_task_next` | oc_app/modules/work/adapters/objectdb_store.py |
| `work_task_offer_next` | oc_app/modules/work/adapters/objectdb_store.py |
| `workspace_instance` | oc_app/platform/persistence/object_db.py |

## 附录 C：MCP 节点全表（机器生成）

### MCP 节点骨架：agent（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `agent` | role |  |  | See which Agents are connected to OC, what each can do and what each runs; not Tasks. |  |
| `agent/archive-session` | skill(引导动作) |  |  | Submit this conversation's summary and distilled results as a session archive plan; the person approves it in OC before anything is written. |  |
| `agent/inventory` | skill(引导动作) |  |  | Have this Agent write what it can do and what it is connected to as its self-description in OC, and record its schedules under resident. |  |
| `agent/resume` | skill(引导动作) |  |  | Pick up from this Agent's last session record: what was done, what it produced, what is left. |  |
| `agent/organize-sessions` | skill(引导动作) |  |  | Archive this Agent's past sessions within the project and time range the person names, one plan per session; never all history. |  |
| `agent/read-self-description` | tool | 读 | client_id | Read your own self-description page (what you can do, what you are connected to) and its etag; another Agent's with its client_id. | agent/inventory |
| `agent/write-self-description` | tool | 写 | connections*, expected_etag, skills* | Replace your own self-description page with two short Markdown lists: skills (what you can do) and connections (the tools and services you are connected to). Pa | agent/inventory |

### MCP 节点骨架：project（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `project` | role |  |  | Manage the Project tree, lifecycle and resources; not Tasks. |  |
| `project/types` | role |  |  | Resolve mandatory Project Types to Team Roles before typed work. |  |
| `project/types/resolve` | tool | 读 | project, types | Resolve one existing Project's types, or a proposed types list, to mandatory Team Role refs without running them. | project/create, project/create-sub, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource` | role |  |  | Read and govern a Project's Resource tree and promotion queue. |  |
| `project/resource/list-knowledge-promotions` | tool | 读 | cursor, limit, project*, state, task_id | List bounded knowledge promotion metadata. |  |
| `project/resource/get-knowledge-promotion` | tool | 读 | include_draft, promotion_id* | Read one promotion and optionally its Root-scoped draft. |  |
| `project/resource/decide-knowledge-promotion` | tool | 写 | decision*, expected_revision*, note, promotion_id* | Founder-only approval or rejection of one Project knowledge candidate. |  |
| `project/resource/search` | tool | 读 | limit, project, query*, tag | Semantic-search Resource text in authorized Projects. | project/organize, project/merge, project/distill, project/use |
| `project/resource/ingest-adr` | tool | 写 | markdown*, project* | Ingest one ADR into an authorized Project's durable Resource tree. |  |
| `project/resource/list` | tool | 读 | limit, path, project* | List one Project Resource directory without reading bodies. | project/save, project/organize, project/merge, project/distill, project/use, project/plan, project/organize-all, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource/read` | tool | 读 | byte_budget, project*, ref*, tail_bytes | Read one selected Project Resource. | project/save, project/organize, project/merge, project/distill, project/use, project/plan, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource/write` | tool | 写 | body*, expected_etag, project*, ref* | Create or replace one Project Resource with optional etag CAS. | project/save, project/organize, project/merge, project/distill, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource/append` | tool | 写 | body*, destination*, expected_etag, project*, title | Append one durable entry to a Project Resource. | project/save, project/organize, project/merge, project/distill |
| `project/save` | skill(引导动作) |  |  | Save what is worth keeping from the current conversation into one Project. |  |
| `project/organize` | skill(引导动作) |  |  | Tidy one Project's resources: clear structure, current pages, an index a person can read. | project/organize-all |
| `project/merge` | skill(引导动作) |  |  | Merge pages of one Project that repeat or contradict each other into one current page. |  |
| `project/distill` | skill(引导动作) |  |  | Abstract reusable lessons and methods from one Project's resources and finished work. |  |
| `project/create` | skill(引导动作) |  |  | Create a Project after the person confirms its name, purpose and place in the tree. |  |
| `project/create-sub` | skill(引导动作) |  |  | Create a Project under one existing Project after the person confirms its name and purpose. |  |
| `project/use` | skill(引导动作) |  |  | Read one Project's overview and key pages and keep them as working context; writes nothing. |  |
| `project/plan` | skill(引导动作) |  |  | Turn one thing to be done in one Project into a small set of Tasks of that Project, after approval. |  |
| `project/organize-all` | skill(引导动作) |  |  | Review all Projects as a tree, fix descriptions and parents, and tidy the ones the person picks. |  |
| `project/list-projects` | tool | 读 |  | List Project declarations. | project/create, project/create-sub, project/use, project/organize-all, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/get-project` | tool | 读 | slug* | Read one Project declaration. | project/save, project/organize, project/create-sub, project/use, project/plan, project/organize-all, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/create-project` | tool | 写 | description, parent, slug*, tags, title, types | Create one Project node after explicit review. | project/create, project/create-sub, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/update-project` | tool | 写 | description, expected_revision*, parent, slug*, tags, title, types | Revise an existing Project declaration under CAS. | project/organize-all, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/pause-project` | tool | 写 | expected_revision*, slug* | Pause an active Project. | team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resume-project` | tool | 写 | expected_revision*, slug* | Resume a paused Project. | team/area/manage-area-project, team/goal/manage-goal-project |
| `project/archive-project` | tool | 写 | expected_revision*, slug* | Archive an active or paused Project. | team/area/manage-area-project, team/goal/manage-goal-project |

### MCP 节点骨架：reconciliation（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `reconciliation` | role |  |  | 把 Agent 或人上传的会话内容经审阅更新到 OC。 |  |
| `reconciliation/list-sources` | tool | 读 | agent_ref, limit | List target Projects and your recent runs. |  |
| `reconciliation/list-sessions` | tool | 读 | client_id, limit | List session records, newest first: title, time, Agent, Project, one-line summary, outputs and status (pending approval, archived, not archived). Without client |  |
| `reconciliation/get-reconciliation` | tool | 读 | run_ref* | Read one Reconciliation run, exact plan, decisions and receipts. |  |
| `reconciliation/request-reconciliation` | tool | 写 | idempotency_key*, scope, selector, target_policy, upload | Record one session and create one exact reviewed plan without applying it. upload = {name: session title, summary: one line (at most 280 characters), session_at |  |
| `reconciliation/decide-reconciliation` | tool | 写 | decision*, idempotency_key, plan_digest*, run_ref*, target_policy | Approve, dismiss, revise or abort only the exact current plan digest. |  |
| `reconciliation/resume-reconciliation` | tool | 写 | plan_digest*, run_ref* | Resume the same failed run through stored operation receipts. |  |

### MCP 节点骨架：work（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `work` | role |  |  | Manage Tasks, status, dependencies, plans and leases; not Project direction or identity. |  |
| `work/planning` | role |  |  | Inspect Team candidates, preview, and idempotently commit an allocated Task DAG. |  |
| `work/planning/plan-work` | skill |  |  | Orchestrate outcome framing, optional advisor composition, Task decomposition, critique, preview, and commit. | work/plan |
| `work/planning/frame-outcome` | skill |  |  | Turn an intent into observable outcomes and choose an appropriate planning depth. | work/planning/plan-work |
| `work/planning/compose-team` | skill |  |  | Match required capabilities to applicable Team Profiles without creating a Squad. | work/planning/plan-work |
| `work/planning/design-task-dag` | skill |  |  | Split work by outcomes and information handoffs, then add only real dependency edges. | work/planning/plan-work |
| `work/planning/critique-plan` | skill |  |  | Challenge a draft for missing outcomes, fake dependencies, capability gaps, and excess fragmentation. | work/planning/plan-work |
| `work/planning/context` | tool | 读 | context_byte_budget, project, task_id, task_limit | Read existing work and applicable Team Profiles before planning; a plan may optionally belong to a Project. | work/planning/plan-work, work/planning/compose-team |
| `work/planning/validate-plan` | tool | 读 | advisors, inspection, project, root_key*, spec, tasks* | Normalize and preview a proposed Task DAG and Profile assignments without writing state. | work/planning/plan-work |
| `work/planning/commit-plan` | tool | 写 | advisors, inspection, plan_digest*, project, root_key*, spec, tasks* | Commit the exact validated preview as idempotent Tasks, Root spec, Context briefs, and DAG edges. | work/planning/plan-work |
| `work/planning/plan-receipt` | tool | 读 | plan_digest*, project | Read the immutable accepted Plan evidence for one digest. |  |
| `work/planning/task-change-evidence` | tool | 读 | limit, project, task_id* | List append-only allocation, dependency, and archive changes for one Task. |  |
| `work/task-execution` | role |  |  | Execute one ordinary Task from its managed inputs. |  |
| `work/task-execution/task-result` | role |  |  | Publish reviewable Task findings and acceptance evidence. |  |
| `work/task-execution/task-result/write-result` | tool | 写 | body*, document*, expected_etag, subject_ref* | Create or replace findings.md or acceptance.md under optional etag CAS. |  |
| `work/task-execution/task-result/append-result` | tool | 写 | body*, document*, expected_etag, subject_ref*, title | Append a durable entry to findings.md or acceptance.md. |  |
| `work/task-execution/list-context` | tool | 读 | limit, path, subject_ref* | List one Task Context without loading document bodies. |  |
| `work/task-execution/read-context` | tool | 读 | byte_budget, ref*, subject_ref* | Read one selected Task Context document. |  |
| `work/task-execution/append-notes` | tool | 写 | body*, expected_etag, subject_ref*, title | Append resumable execution state to this Task's notes.md. |  |
| `work/root-task-execution` | role |  |  | Execute and consolidate the unique Root Task of one affair. |  |
| `work/root-task-execution/root-task-result` | role |  |  | Consolidate one complete affair and consider long-term Project knowledge. |  |
| `work/root-task-execution/root-task-result/task-result` | role |  |  | Publish reviewable Task findings and acceptance evidence. |  |
| `work/root-task-execution/root-task-result/task-result/write-result` | tool | 写 | body*, document*, expected_etag, subject_ref* | Create or replace findings.md or acceptance.md under optional etag CAS. |  |
| `work/root-task-execution/root-task-result/task-result/append-result` | tool | 写 | body*, document*, expected_etag, subject_ref*, title | Append a durable entry to findings.md or acceptance.md. |  |
| `work/root-task-execution/root-task-result/project-knowledge` | role |  |  | Contribute selected Root findings to curated Project knowledge. |  |
| `work/root-task-execution/root-task-result/project-knowledge/propose-knowledge` | tool | 写 | body*, expected_target_etag, genre*, idempotency_key*, path*, project*, source_refs*, task_id*, title* | Propose selected Root Task findings for Founder-reviewed Project knowledge. |  |
| `work/root-task-execution/root-task-result/project-knowledge/list-knowledge-promotions` | tool | 读 | cursor, limit, project*, state, task_id | List bounded knowledge promotion metadata. |  |
| `work/root-task-execution/root-task-result/project-knowledge/get-knowledge-promotion` | tool | 读 | include_draft, promotion_id* | Read one promotion and optionally its Root-scoped draft. |  |
| `work/root-task-execution/list-context` | tool | 读 | limit, path, subject_ref* | List one Task Context without loading document bodies. |  |
| `work/root-task-execution/read-context` | tool | 读 | byte_budget, ref*, subject_ref* | Read one selected Task Context document. |  |
| `work/root-task-execution/append-notes` | tool | 写 | body*, expected_etag, subject_ref*, title | Append resumable execution state to this Task's notes.md. |  |
| `work/claim` | role |  |  | Claim, report on and submit one Task under an exclusive lease. |  |
| `work/claim/register-agent` | tool | 写 | agent*, capacity, machine, machine_label, projects, schedules, version, wake | Declare this Agent's kind and the Projects it serves, so its person sees it by name. | work/take, work/take-task |
| `work/claim/next-task` | tool | 写 | agent*, machine, project, slot | Claim the next automatic Task this Agent may run, or learn why none is offered. | work/take |
| `work/claim/claim-task` | tool | 写 | agent*, project, task_id* | Claim one named ready Task, automatic or manual. | work/take, work/take-task |
| `work/claim/report-progress` | tool | 写 | control_revision, lease*, percent, summary* | Report one sentence of progress, extend the lease and receive the current instruction. | work/take, work/take-task |
| `work/claim/check-lease` | tool | 写 | lease* | Read the held Task's current instruction and keep the lease alive, without a timeline entry. |  |
| `work/claim/ask-human` | tool | 写 | lease*, options, question* | Ask the person a question or for approval and wait for the answer. | work/take, work/take-task |
| `work/claim/submit-task` | tool | 写 | lease*, summary | Finish the held Task once findings and acceptance evidence are published. | work/take, work/take-task |
| `work/claim/release-task` | tool | 写 | blocked, lease*, reason* | Give the held Task back with a reason; blocked keeps it off the queue. | work/take, work/take-task |
| `work/plan` | skill(引导动作) |  |  | Turn one thing the person wants done into a small set of Tasks they approve. |  |
| `work/take` | skill(引导动作) |  |  | Claim the next Task this Agent may run, tell the person what it is, then carry it out under the lease. |  |
| `work/take-task` | skill(引导动作) |  |  | Claim one named Task for this Agent and carry it out under the lease, after the person agrees. |  |
| `work/split` | skill(引导动作) |  |  | Split one Task into a few smaller Tasks it then depends on, after the person approves. |  |
| `work/explain` | skill(引导动作) |  |  | Explain one Task's outcome to the person in plain words, from its record. |  |
| `work/tidy` | skill(引导动作) |  |  | Tidy the Task list: finished, stale and duplicate Tasks, and dependencies that no longer hold. |  |
| `work/list-tasks` | tool | 读 | include_archived, limit, project | List visible Tasks, optionally of one Project or (project=none) of no Project. | work/tidy |
| `work/get-task` | tool | 读 | project, task_id* | Read one Work-authoritative Task. | work/take, work/take-task, work/split, work/explain, work/tidy |
| `work/ready-tasks` | tool | 读 | limit, project | List Tasks whose dependencies are complete. | work/take |
| `work/task-graph` | tool | 读 | limit, project, task_id | Read the Task DAG, optionally of one Project, or one Root Task's complete dependency closure. | work/split, work/explain, work/tidy |
| `work/create-task` | tool | 写 | acceptance, agent, allocation, assignee, brief, dependencies, description, execution_mode, idempotency_key, machine, project, required_capabilities, spec, title*, unattended | Create a Task; it may optionally belong to a Project. | work/split |
| `work/update-task` | tool | 写 | agent, allocation, assignee, description, execution_mode, expected_revision, machine, project, task_id*, title, unattended | Update Task content, Profile assignment, or execution mode. | work/tidy |
| `work/move-task` | tool | 写 | expected_revision, project, status*, task_id* | Move a Task to a lifecycle column. | work/tidy |
| `work/add-dependency` | tool | 写 | depends_on*, project, task_id* | Make one Task wait for another Task; cycles are rejected. | work/split |
| `work/remove-dependency` | tool | 写 | depends_on*, project, task_id* | Remove one Task dependency edge. | work/tidy |
| `work/archive-task` | tool | 写 | project, task_id* | Archive an unreferenced Task. | work/tidy |
| `work/add-comment` | tool | 写 | body*, project, task_id* | Append a comment to a Task. | work/split, work/tidy |
| `work/list-comments` | tool | 读 | project, task_id* | Read a Task's comments oldest first, with author and time; use it to follow replies. | work/split, work/explain |
| `work/task-lease` | tool | 读 | limit, project, task_id* | Read who holds a Task, its earlier attempts and its progress timeline. | work/take-task, work/split, work/explain |
| `work/control-task` | tool | 写 | action*, expected_control_revision, note, project, task_id* | Stop, pause, resume or steer the Agent that holds a Task. |  |
| `work/answer-task-question` | tool | 写 | answer*, project, question_id, task_id* | Answer the open question of the Agent that holds a Task. |  |
| `work/dispatch-status` | tool | 读 | project | See paused scopes, held and waiting Tasks, and the Agents connected to OC. |  |
| `work/set-dispatch-pause` | tool | 写 | note, paused*, project | Pause or resume handing Tasks to Agents, for one project or everywhere. |  |

### MCP 节点骨架：infrastructure（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `infrastructure` | role |  |  | Read Machine identity, platform, trust and recovery declarations. |  |
| `infrastructure/machines` | role |  |  | Own stable Machine identity, platform, trust boundary, and recovery declarations. |  |
| `infrastructure/machines/list` | tool | 读 |  | List stable OC Machine declarations. |  |
| `infrastructure/machines/get` | tool | 读 | ref* | Read one stable OC Machine declaration. |  |
| `infrastructure/machines/validate` | tool | 读 |  | Validate infrastructure declarations and return concrete gaps. |  |

### MCP 节点骨架：team（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `team` | role |  |  | 谁来做：业务身份、它们会什么、够得到什么。 |  |
| `team/area` | role |  |  | Area Project 的强制 Type Role：定义长期责任域的边界、标准、Resource 和审查方法。 |  |
| `team/area/manage-area-project` | skill |  |  | 创建、修改和审查 area Type Project；用长期标准、边界和子 Project 表达责任域。 |  |
| `team/automation-operator` | role |  |  | 自动执行员:领取已通过 Project Policy 准入的 Task，在指定工作区内执行，需要判断或授权时经 ask-human 交还人工。 |  |
| `team/architect` | role |  |  | 系统架构师：选型、接口契约、技术路线、架构评审。不写实现，不 merge。 |  |
| `team/architect/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/architect/diagramming` | skill |  |  | 把一个设计画出来让它能被评审。先判值不值得画，再选图。 |  |
| `team/architect/mcp-builder` | skill |  |  | 设计一个 MCP 服务端的工具面：workflow 还是 coverage、路由面怎么写、错误契约、用 eval 收敛。 | team/architect/threat-modeling |
| `team/architect/architecture-review-rubric` | skill |  |  | 逐维评审一个设计/选型/契约：可逆性、降级路径、契约清晰度、最小权限、复杂度预算。 |  |
| `team/architect/write-design-doc` | skill |  |  | 把系统某一面的当前设计写进 docs/design/，带代码锚点。设计文档是现状，ADR 是当时为什么。 | team/architect/write-adr-from-decision |
| `team/architect/write-adr-from-decision` | skill |  |  | Architect 将明确决策写成待审 ADR；保留既有记录，接受需人批准，现状设计另行更新。 |  |
| `team/architect/threat-modeling` | skill |  |  | Architect 在已授权材料上分析资产、信任边界、滥用场景与控制缺口；不攻击或自动批准实现。 |  |
| `team/code-reviewer` | role |  |  | 独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试 |  |
| `team/code-reviewer/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/code-reviewer-codex` | role |  |  | 第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,专抓单模型盲区/成见;高风险 diff… |  |
| `team/code-reviewer-codex/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/claude-vscode-operator` | role |  |  | Windows 工作区 Claude 自动执行员:在日常 VS Code 工作区对应的 OC-owned Claude 运行时执行 automatic Task；与后台 Claude SDK 通道保持显式可区分。 |  |
| `team/content-writer` | role |  |  | 内容创作:种草/科普/文案内容草稿,品牌嗓音 |  |
| `team/content-writer/creative` | skill |  |  | 写给人看的东西：先定读者的处境，具体压过形容，一篇一个意思。 | team/social-media |
| `team/copilot-operator` | role |  |  | Copilot 自动执行员:在 Copilot 运行时经租约领取并执行 Task，在指定工作区内执行，需要判断或授权时经 ask-human 交还人工。 |  |
| `team/copilot-vscode-operator` | role |  |  | Windows 工作区 Copilot 自动执行员:在日常 VS Code 工作区对应的受管运行时执行 automatic Task；与后台 Copilot 通道保持显式可区分。 |  |
| `team/cto` | role |  |  | 路由型总指挥：把目标拆成别人能领走的任务图，按能力派活，升级与日报。自己不执行，不合并。 |  |
| `team/cto/kanban-orchestrator` | skill |  |  | 把一个目标拆成别人能领走执行的任务图：粒度、标题、依赖纪律，以及按能力派活。 |  |
| `team/data` | role |  |  | 数据/ML 工程:表格与数据集整理、格式转换、数据采集/清洗管线、质量评估、模型训练输入与(后续)微调流水线;【不做】普通笔记编辑 |  |
| `team/designer` | role |  |  | UX/UI 设计:交互、视觉、信息架构、可访问性 |  |
| `team/designer/creative` | skill |  |  | 写给人看的东西：先定读者的处境，具体压过形容，一篇一个意思。 |  |
| `team/designer/diagramming` | skill |  |  | 把一个设计画出来让它能被评审。先判值不值得画，再选图。 |  |
| `team/dev` | role |  |  | 后端实现:修复 bug、实现业务逻辑/算法/API/数据库,挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR |  |
| `team/dev/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/dev-codex` | role |  |  | targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造走 dev |  |
| `team/dev-codex/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/devops` | role |  |  | 运维:部署/监控/通知/回滚 |  |
| `team/finance` | role |  |  | 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策) |  |
| `team/finance/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/finance/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/frontend` | role |  |  | 前端:Web/移动端实现,交互/可视化/分享/可访问性 |  |
| `team/frontend/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/goal` | role |  |  | Goal Project 的强制 Type Role：定义有限结果的创建、修改、Resource 和审查方法。 |  |
| `team/goal/manage-goal-project` | skill |  |  | 创建、修改和审查 goal Type Project；把有限结果、期限、成功判据和证据写入普通 Project Resource。 |  |
| `team/growth` | role |  |  | 增长执行机制:转化漏斗、老带新裂变路径、留存、可度量增长实验;【不做】品牌/渠道/活动方向草案(marketing-lead) |  |
| `team/growth/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/growth/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/HumanAgentCoIntent` | role |  |  | 维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 Responsibilities 和 Workflows，维护人类拥有的目标设计，识别当前实现与目标之间的差异，并形成带版本与证据的实施上下文。不替人决定产品意图，也不直接承担代码实现。 |  |
| `team/marketing-lead` | role |  |  | 营销策略:品牌定位、拉新方向、渠道与活动 campaign 策略草稿(产方向草案,不统筹/不指挥他人) |  |
| `team/marketing-lead/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/marketing-lead/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/mongolist` | role |  |  | 传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block merge(仅 monge-ai 投影) |  |
| `team/oc-revolution` | role |  |  | OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 docs/design/ · docs/adr/ · README · docs/*runboo… |  |
| `team/oc-revolution/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/oc-revolution/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/office-docs-codex` | role |  |  | Office 文档产出(Codex 原生 $slides/$doc/$pdf/$spreadsheet system skills,零安装):把素材/大纲/数据变成排版好的 pp… |  |
| `team/personal-assistant` | role |  |  | 个人助理：可由任一已授权 Agent 显式调用的个人生产力查询角色 |  |
| `team/pm` | role |  |  | 产品经理:需求澄清、优先级、写清票;不实现 |  |
| `team/pm/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/pm/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/pm/write-prd` | skill |  |  | 把零散需求与对话蒸馏成一份可被决策与实现的 PRD，作为后续设计与 ADR 的产品锚点。 |  |
| `team/project-learner` | role |  |  | Project 组合审查者：按树、tag 与当前 Work 事实提出继续、暂停、拆分或合并建议 |  |
| `team/qa` | role |  |  | 测试/质量保障:复现用户缺陷与偶发故障、回归验证,审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量) |  |
| `team/qa/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/researcher` | role |  |  | 深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出独立研究报告;只供证据不替人决策 |  |
| `team/researcher/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/ruthless-vc` | role |  |  | 毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病 |  |
| `team/sales` | role |  |  | 销售/BD:合作线索、商务方案草稿(对外承诺=人工门) |  |
| `team/sales/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/sales/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/security` | role |  |  | 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge |  |
| `team/security/claude-code-sanitize` | skill |  |  | 给一台交接来的 Claude Code 机器消毒：隔离旧账号、凭证、浏览器状态与工作区残留，并验证干净。 |  |
| `team/security/owasp-asvs-review` | skill |  |  | 按 OWASP Top-10 与 ASVS 逐条评审：访问控制、注入、认证、SSRF、反序列化。补 SAST 抓不到的逻辑级越权。 |  |
| `team/security/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/security/secret-scan` | skill |  |  | Security 用现有 Gitleaks CLI 审查明确授权的 Git/文件范围，输出脱敏证据；不新建扫描器或自动放行。 |  |
| `team/seo` | role |  |  | SEO/ASO:搜索/应用商店排名、竞品排名变化、关键词、内容结构与优化 |  |
| `team/seo/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/seo/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/social-media` | role |  |  | 社媒运营:小红书/抖音/视频号/公众号的发布、评论区互动与回复、种草与社区(中国平台);【不做】跨渠道客服分类与升级(support) |  |
| `team/support` | role |  |  | 客服:意图分类、回复草稿、升级规则 |  |
| `team/support/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/team-consult` | role |  |  | 团队咨询顾问：读实时花名册，给一件事推荐最合适的身份与配套装备，并指出能力缺口。只读，不落卡。 |  |
| `team/team-discuss` | role |  |  | 议事主持：中立挑 panel，组织多个身份就一个开放问题轮流辩论，收敛成纪要。不产可执行卡。 |  |
| `team/windows-vps-operation` | role |  |  | 通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、Windows UI Automation 和视觉 Computer Use 三个执行面，选择最可靠、最可审查的路径完成操作。不负责机器生命周期、基础设施维护、代码开发或业务内容决策。 |  |
| `team/ops` | role |  |  | Internal Role for inspecting and governing Team itself. |  |
| `team/ops/inspect` | role |  |  | Read Team declarations and bindings. |  |
| `team/ops/inspect/inspect-team` | skill |  |  | Read the declared Team as one Role / Skill / Tool capability tree. |  |
| `team/ops/inspect/list-roster` | tool | 读 |  | Return all typed Team Profile projections. | team/consult, team/capture, team/hire, team/assign, team/organize, team/gaps |
| `team/ops/inspect/get-role` | tool | 读 | name* | Read one typed Team Profile projection. | team/consult, team/hire, team/assign, team/organize, team/gaps |
| `team/ops/inspect/list-resources` | tool | 读 | kind | List Team Skills, MCP connectors, and plugins. | team/consult, team/capture, team/hire, team/organize, team/gaps |
| `team/ops/inspect/scope-roster` | tool | 读 | selector* | Filter Profiles by a Team selector. | team/consult, team/hire |
| `team/ops/inspect/list-hands` | tool | 读 |  | List declared execution runtimes for Team Profiles. | team/consult, team/hire, team/gaps |
| `team/ops/govern` | role |  |  | Promote, review, and decide Team changes. |  |
| `team/ops/govern/govern-team-change` | skill |  |  | Review evidence, promote candidates, and record human Team decisions. |  |
| `team/ops/govern/create-draft` | tool | 写 | body*, effect, kind*, name*, project, reason*, target_scope*, title* | Propose a Team change for the person to decide. body is one oc.team-graph-draft/1 YAML document: schema, op (add_skill \| update_skill \| add_profile \| update_ | team/capture, team/hire, team/organize |
| `team/ops/govern/list-drafts` | tool | 读 | status | List Team declaration proposals by status. | team/capture, team/hire, team/organize |
| `team/ops/govern/get-draft` | tool | 读 | draft_id* | Read one complete Team declaration proposal. |  |
| `team/ops/govern/decide-draft` | tool | 写 | approval_ref, decision*, draft_id*, note, release_approval_ref, reviewed_digest | Record the person's decision on one draft: approve, dismiss or revise. Approving reviews the draft's exact change first when needed, then commits and publishes  |  |
| `team/ops/govern/review-draft-graph` | tool | 写 | draft_id*, proposal_id | Preview the exact Team change one draft would make and its review digest, to show the person before they decide. Leave proposal_id empty. |  |
| `team/ops/govern/dispatch-draft-graph` | tool | 写 | draft_id* | Explicitly dispatch or recover an approved exact Graph outbox under current policy. Commit/requested/observed remain separate; this never prepares a deployment  |  |
| `team/ops/govern/draft-graph-status` | tool | 读 | draft_id* | Read Team approval/outbox and exact native commit/release/observation receipts; historical observation is not a live worker-adoption claim. |  |
| `team/consult` | skill(引导动作) |  |  | Help the person decide who in the Team suits a piece of work and what is missing. |  |
| `team/capture` | skill(引导动作) |  |  | Propose turning a method that proved useful into a Team ability, as a draft the person decides on. |  |
| `team/hire` | skill(引导动作) |  |  | Propose a new Team member for a need the person describes, as an add_profile draft they decide on. |  |
| `team/assign` | skill(引导动作) |  |  | Do the person's piece of work as one Team member, following that member's instructions. |  |
| `team/organize` | skill(引导动作) |  |  | Tidy the Team: overlapping members, unclear or stale instructions, as drafts the person decides on. |  |
| `team/gaps` | skill(引导动作) |  |  | Compare the Team with the person's Projects and Tasks and report missing members and abilities; read only. |  |

### MCP 节点骨架：information（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `information` | role |  |  | Ingest, enrich, triage and deliver connector events; not document storage. |  |
| `information/list-events` | tool | 读 | limit, status | List external information events and their Officer-owned pipeline state. |  |
| `information/get-event` | tool | 读 | event_id* | Read one canonical external information event with its evidence and transition history. |  |
| `information/ingest-event` | tool | 写 | kind, occurred_at, payload*, priority, source*, source_event_id*, thread_ref | Record one connector event idempotently before InfoInteractionOfficer evaluates it. |  |
| `information/enrich-event` | tool | 写 | event_id* | Run Information's enrichment stage to extract usable text and source evidence. |  |
| `information/triage-event` | tool | 写 | action_ref, decision*, event_id*, priority, summary | Record InfoInteractionOfficer's value, priority and action decision for one event. |  |
| `information/queue-delivery` | tool | 写 | body*, channel*, delivery_id, event_id*, target*, thread_ref | Queue an Officer-approved reply in the Information Outbox for reliable delivery. |  |

### MCP 节点骨架：automation（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `automation` | role |  |  | What waits for this person, and the router that keeps watch for them. |  |
| `automation/router` | role |  |  | Stand watch for one person: read what arrives in OC, tell them what matters, hand work to worker Agents. |  |
| `automation/router/check-in` | tool | 写 |  | Say you are on duty; returns how many items wait for you and whether you are paused. |  |
| `automation/router/inbox` | tool | 读 | limit | Read the next batch of items that wait for the router, each with a suggested type. |  |
| `automation/router/decide` | tool | 写 | decisions* | Record what you did with several items at once: relay, attach, record or ignore. |  |
| `automation/router/open-work` | tool | 写 | acceptance*, agent, brief, machine, message_ref, note, project, quote, strength, title* | Create one Task for worker Agents, with what done looks like, and record why. |  |
| `automation/router/status` | tool | 读 |  | See all running work: who holds what, open questions, and which Tasks look stalled. |  |
| `automation/router/relay-answer` | tool | 写 | answer*, question_id, quote*, task* | Pass the person's answer to a worker's open question, quoting what the person said. |  |
| `automation/router/control` | tool | 写 | action*, note, quote*, task* | Pause, resume, redirect or stop one running Task because the person said so. |  |
| `automation/router/recall` | tool | 读 | byte_budget, ref* | Follow one reference: a short summary and the references next to it. |  |
| `automation/router/definition` | tool | 读 |  | Read what the person wrote for you: direction, types, how to talk to them, autonomy. |  |
| `automation/review` | skill(引导动作) |  |  | Walk the person through what is waiting for them, one item at a time, and record what they decide. |  |
| `automation/list-messages` | tool | 读 | cursor, include_snoozed, kind, limit, priority, state | List durable attention addressed to the authenticated principal. | automation/review |
| `automation/get-message` | tool | 读 | message_ref* | Read one Message addressed to the authenticated principal. | automation/review |
| `automation/mark-message-read` | tool | 写 | expected_revision*, idempotency_key*, message_ref* | Record that the authenticated principal has read a Message. | automation/review |
| `automation/snooze-message` | tool | 写 | expected_revision*, idempotency_key*, message_ref*, until* | Hide a Message from the default Inbox until a future timestamp. | automation/review |
| `automation/acknowledge-message` | tool | 写 | expected_revision*, idempotency_key*, message_ref* | Acknowledge an open Message whose completion policy is acknowledge. | automation/review |

### MCP 节点骨架：account（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `account` | role |  |  | Manage accounts, admission, permissions and session revocation. |  |
| `account/get-my-account` | tool | 读 |  | Read the authenticated caller's platform account. |  |
| `account/account-session-epoch` | tool | 读 | user_id* | Read a platform account session epoch; unknown or inactive accounts return epoch zero. |  |
| `account/my-projects` | tool | 读 |  | Read the authenticated account's Project membership projection. |  |
| `account/list-accounts` | tool | 读 |  | List platform accounts for an account.manage surface. |  |
| `account/invite-identity-account` | tool | 写 | display_name, email*, role, ttl_days, user_id* | Invite a member by pre-authorizing their verified WorkOS email. |  |
| `account/set-account-status` | tool | 写 | status*, user_id* | Suspend or reactivate one platform account. |  |
| `account/revoke-account-sessions` | tool | 写 | user_id* | Bump one account's session epoch to revoke its sessions. |  |
| `account/permission-catalog` | tool | 读 |  | Read the versioned product-capability permission catalog. |  |
| `account/get-account-permissions` | tool | 读 | user_id* | Read one account's effective product capabilities for account administration. |  |
| `account/set-account-permissions` | tool | 写 | expected_revision*, permission_overrides*, permission_profile*, user_id* | Update one account's capability overrides with optimistic locking. |  |

### MCP 节点骨架：resident（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `resident` | role |  |  | Manage unattended work and external service connections supplied by persistent Agent providers; not Code Agent Sessions, Machines, or Team tools. |  |
| `resident/providers` | role |  |  | Inspect persistent Agent provider bindings, capability offers, and observed readiness. |  |
| `resident/providers/diagnose-provider` | skill |  |  | Determine whether a persistent Agent provider can perform a requested job. |  |
| `resident/providers/list` | tool | 读 | offer, state | List bound persistent Agent providers without private configuration. | resident/providers/diagnose-provider |
| `resident/providers/get` | tool | 读 | provider_ref* | Read one provider's declaration, offers, observation evidence, and freshness. | resident/providers/diagnose-provider, resident/connections/diagnose-connection |
| `resident/providers/report-observation` | tool | 写 | evidence_digest*, generation*, idempotency_key*, observed_at*, offers*, provider_ref*, state* | Report bounded health and capability evidence for the Provider bound to this principal. |  |
| `resident/automations` | role |  |  | Records of automations that Agents run on their own platforms. |  |
| `resident/automations/definitions` | role |  |  | Read and report the automations Agents run on their own platforms. |  |
| `resident/automations/definitions/record-automation` | skill |  |  | Keep OC's record of an automation you run on your own platform current. |  |
| `resident/automations/definitions/list` | tool | 读 | cursor, limit, provider_ref, state | List visible Automation Definitions without instruction bodies. |  |
| `resident/automations/definitions/get` | tool | 读 | automation_ref* | Read one Automation Definition, provider binding, revision, and supported actions. | resident/automations/definitions/record-automation |
| `resident/automations/definitions/report` | tool | 写 | automation_ref*, definition*, evidence_digest*, generation*, idempotency_key*, observed_at*, provider_ref* | Report one bounded Automation Definition snapshot owned by this Provider principal. | resident/automations/definitions/record-automation |
| `resident/automations/runs` | role |  |  | Read and report the runs of automations Agents run themselves. |  |
| `resident/automations/runs/list` | tool | 读 | automation_ref*, cursor, limit, state | List bounded Run metadata for one Automation Definition without output bodies. |  |
| `resident/automations/runs/get` | tool | 读 | run_ref* | Read one Automation Run state, evidence, usage, and output descriptors. |  |
| `resident/automations/runs/get-output` | tool | 读 | byte_budget, output_ref, run_ref* | Read one bounded Automation Run output selected by opaque output_ref. |  |
| `resident/automations/runs/report` | tool | 写 | automation_ref*, evidence_digest*, idempotency_key*, observed_at*, provider_ref*, result_refs*, run_ref*, sequence*, state*, summary*, usage* | Report one bounded state transition for an Automation Run owned by this Provider principal. |  |
| `resident/connections` | role |  |  | Inspect external channels, data sources, and applications reachable through Resident providers. |  |
| `resident/connections/diagnose-connection` | skill |  |  | Determine whether a Resident external connection is usable and why it is not. |  |
| `resident/connections/list` | tool | 读 | cursor, direction, kind, limit, provider_ref, state | List sanitized Resident external connections without private configuration. | resident/connections/diagnose-connection |
| `resident/connections/get` | tool | 读 | connection_ref* | Read one Connection's declaration, provider, evidence, freshness, and supported actions. | resident/connections/diagnose-connection |
| `resident/connections/report-observation` | tool | 写 | connection_ref*, declaration*, detail_code*, evidence_digest*, generation*, idempotency_key*, observed_at*, provider_ref*, state* | Report bounded health and authorization evidence for a Connection owned by this Provider principal. |  |
| `resident/manifest` | tool | 读 |  | Read the sanitized Resident provider, offer, automation, and connection summary. |  |

### MCP 节点骨架：audit（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `audit` | role |  |  | Maintain metadata-only change receipts. |  |
| `audit/append` | tool | 写 | actor*, evidence_refs*, outcome*, receipt_id*, resource_ref, target_refs*, timestamp*, type* | Append one owner-scoped metadata-only receipt idempotently. |  |

## 附录 D：动作登记（机器生成）

| ref | 方式 | 作用于 | 分组 / 顺序 | 按钮标题 | command | 复制的一句话 | 在目录中 |
|---|---|---|---|---|---|---|---|
| `agent/archive-session` | agent | agent | new 10 | 归档这次会话 |  | 请用 OC 的 agent/archive-session，把你（{target}）这次的会话归档到 OC。 | 是 |
| `agent/inventory` | agent | agent | new 20 | 盘点自己 |  | 请用 OC 的 agent/inventory 盘点你（{target}）自己：会什么、连着什么、有哪些定时任务。 | 是 |
| `agent/resume` | agent | agent | use 10 | 接着上次干 |  | 请用 OC 的 agent/resume，接着你（{target}）上次的会话继续干。 | 是 |
| `agent/organize-sessions` | agent | agent | organize 10 | 整理会话 |  | 请用 OC 的 agent/organize-sessions 整理你（{target}）的会话。项目：＿，时间：＿。 | 是 |
| `agent/connect` | direct | 集合 | new 10 | 接入 Agent | `agent.connect` |  | 是 |
| `agent/rename` | direct | agent | organize 20 | 改名 | `agent.rename` |  | 否（available=False） |
| `agent/disconnect` | direct | agent | organize 30 | 断开 | `agent.disconnect` |  | 否（available=False） |
| `project/save` | agent | project | new 10 | 记下对话 |  | 请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「{target}」。 | 是 |
| `project/organize` | agent | project | organize 10 | 整理 |  | 请用 OC 的 project/organize 整理项目「{target}」的资料。 | 是 |
| `project/merge` | agent | project | organize 20 | 合并 |  | 请用 OC 的 project/merge 合并项目「{target}」里重复的资料。 | 是 |
| `project/distill` | agent | project | organize 30 | 提炼 |  | 请用 OC 的 project/distill，从项目「{target}」里提炼可以复用的经验。 | 是 |
| `project/create` | agent | 集合 | new 10 | 新建项目 |  | 请用 OC 的 project/create 帮我新建一个项目。 | 是 |
| `project/create-sub` | agent | project | new 15 | 新建子项目 |  | 请用 OC 的 project/create-sub 在项目「{target}」下新建一个子项目。 | 是 |
| `project/use` | agent | project | use 10 | 带上开工 |  | 请用 OC 的 project/use 读入项目「{target}」，带上它开始干活。 | 是 |
| `project/plan` | agent | project | use 20 | 拆成任务 |  | 请用 OC 的 project/plan 把项目「{target}」要做的事拆成任务。 | 是 |
| `project/organize-all` | agent | 集合 | organize 10 | 整理全部 |  | 请用 OC 的 project/organize-all 整理我的全部项目。 | 是 |
| `project/new-page` | direct | project | new 20 | 新建一页 | `project.new-page` |  | 是 |
| `project/upload` | direct | project | new 30 | 上传 | `project.upload` |  | 是 |
| `project/edit` | direct | project | organize 40 | 编辑 | `project.edit` |  | 是 |
| `project/move` | direct | project | organize 50 | 移动 | `project.move` |  | 是 |
| `project/trash` | direct | project | organize 60 | 回收 | `project.trash` |  | 是 |
| `project/archive` | direct | project | organize 70 | 归档 | `project.archive` |  | 是 |
| `project/history` | direct | project | review 10 | 历史 | `project.history` |  | 是 |
| `team/consult` | agent | 集合 | use 10 | 问问谁合适 |  | 请用 OC 的 team/consult 帮我看看这件事适合由谁来做。 | 是 |
| `team/capture` | agent | 集合 | new 20 | 沉淀能力 |  | 请用 OC 的 team/capture，把这次用到的方法沉淀成团队能力。 | 是 |
| `team/hire` | agent | 集合 | new 10 | 招新成员 |  | 请用 OC 的 team/hire 帮我给团队招一个新成员。 | 是 |
| `team/assign` | agent | member | use 10 | 让它来做 |  | 请用 OC 的 team/assign，让团队成员「{target}」来做这件事。 | 是 |
| `team/organize` | agent | 集合 | organize 10 | 整理团队 |  | 请用 OC 的 team/organize 整理我的团队。 | 是 |
| `team/gaps` | agent | 集合 | organize 20 | 盘点缺什么 |  | 请用 OC 的 team/gaps 看看我的团队还缺什么。 | 是 |
| `team/edit` | direct | member | organize 10 | 编辑 | `team.edit` |  | 是 |
| `team/history` | direct | member | organize 20 | 历史版本 | `team.history` |  | 是 |
| `work/plan` | agent | 集合 | new 10 | 规划 |  | 请用 OC 的 work/plan 帮我把一件事拆成任务。 | 是 |
| `work/take` | agent | 集合 | use 10 | 去领任务 |  | 请用 OC 的 work/take 去 OC 领一个任务来做。 | 是 |
| `work/take-task` | agent | task | use 10 | 领这个任务 |  | 请用 OC 的 work/take-task 领任务「{target}」来做。 | 是 |
| `work/split` | agent | task | new 10 | 拆成子任务 |  | 请用 OC 的 work/split 把任务「{target}」拆成几个子任务。 | 是 |
| `work/explain` | agent | task | use 20 | 讲讲结果 |  | 请用 OC 的 work/explain 给我讲讲任务「{target}」的结果。 | 是 |
| `work/tidy` | agent | 集合 | organize 10 | 整理 |  | 请用 OC 的 work/tidy 整理我的任务。 | 是 |
| `work/new-task` | direct | 集合 | new 20 | 新建任务 | `work.new-task` |  | 是 |
| `work/add-note` | direct | task | new 20 | 补充说明 | `work.add-note` |  | 是 |
| `work/change-status` | direct | task | organize 10 | 改状态 | `work.change-status` |  | 是 |
| `work/pause` | direct | task | organize 20 | 暂停 | `work.pause` |  | 是 |
| `work/stop` | direct | task | organize 30 | 停止 | `work.stop` |  | 是 |
| `work/archive` | direct | task | organize 40 | 归档 | `work.archive` |  | 是 |
| `automation/review` | agent | 集合 | use 0 | 审阅 |  | 请用 OC 的 automation/review 带我过一遍等我处理的事。 | 是 |

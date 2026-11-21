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
| POST | `/v1/work/tasks/update` | work_api.update_task | 200 |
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
| POST | `/v1/work/dispatch/sweep` | work_lease_api.sweep | 200 |
| POST | `/v1/work/machines/remove` | work_lease_api.forget_machine | 200 |
| GET | `/v1/reconciliation/overview` | reconciliation_api.overview | 200 |
| GET | `/v1/reconciliation/run` | reconciliation_api.get | 200 |
| POST | `/v1/reconciliation/request` | reconciliation_api.request | 201 |
| POST | `/v1/reconciliation/decision` | reconciliation_api.decide | 200 |
| POST | `/v1/reconciliation/resume` | reconciliation_api.resume | 200 |
| GET | `/v1/reconciliation/bindings` | reconciliation_api.list_bindings | 200 |
| POST | `/v1/reconciliation/binding` | reconciliation_api.put_binding | 200 |
| POST | `/v1/reconciliation/binding/state` | reconciliation_api.set_binding_state | 200 |
| POST | `/v1/reconciliation/binding/trigger` | reconciliation_api.trigger_binding | 201 |
| GET | `/v1/project-workspaces` | project_workspace_api.list_workspaces | 200 |
| GET | `/v1/workspaces` | project_workspace_api.list_workspace_instances | 200 |
| GET | `/v1/project-workspace` | project_workspace_api.get_workspace | 200 |
| POST | `/v1/project-workspace` | project_workspace_api.set_workspace | 200 |
| POST | `/v1/project-workspace/select` | project_workspace_api.select_workspace | 200 |
| POST | `/v1/project-workspace/confirm` | project_workspace_api.confirm_workspace | 200 |
| POST | `/v1/project-workspace/revoke` | project_workspace_api.revoke_workspace | 200 |
| GET | `/v1/project-documents/policy` | project_api.get_document_policy | 200 |
| POST | `/v1/project-documents/policy` | project_api.replace_document_policy | 200 |
| GET | `/v1/project-documents/target` | project_api.resolve_document_target | 200 |
| GET | `/v1/project-context/list` | project_api.list_context | 200 |
| GET | `/v1/project-context/read` | project_api.read_context | 200 |
| GET | `/v1/project-resources/list` | project_api.list_resources | 200 |
| GET | `/v1/project-resources/read` | project_api.read_resource | 200 |
| GET | `/v1/project-resources/search` | project_api.search_resources | 200 |
| POST | `/v1/projects` | project_api.upsert_project | 201 |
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
| POST | `/v1/project-knowledge/receipt` | project_api.record_knowledge_promotion_receipt | 200 |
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
| GET | `/v1/team/ops/providers` | team_ops_api.list_providers | 200 |
| GET | `/v1/team/ops/acquisition-sources` | team_ops_api.acquisition_sources | 200 |
| GET | `/v1/team/ops/acquisitions` | team_ops_api.list_acquisitions | 200 |
| GET | `/v1/team/ops/acquisition` | team_ops_api.get_acquisition | 200 |
| POST | `/v1/team/ops/acquisitions` | team_ops_api.create_acquisition | 201 |
| POST | `/v1/team/ops/acquisition/control` | team_ops_api.control_acquisition | 200 |
| POST | `/v1/team/ops/acquisition/refine` | team_ops_api.refine_capability_construction | 200 |
| POST | `/v1/team/ops/acquisition/search` | team_ops_api.search_capabilities | 200 |
| POST | `/v1/team/ops/acquisition/import` | team_ops_api.import_capability | 200 |
| POST | `/v1/team/ops/acquisition/stage` | team_ops_api.stage_capability | 200 |
| POST | `/v1/team/ops/acquisition/check` | team_ops_api.check_capability | 200 |
| POST | `/v1/team/ops/acquisition/change` | team_ops_api.prepare_capability_change | 201 |
| POST | `/v1/team/ops/acquisition/target-validation` | team_ops_api.record_target_validation | 201 |
| POST | `/v1/team/ops/acquisition/submit` | team_ops_api.submit_capability_change | 201 |
| POST | `/v1/team/ops/acquisition/close` | team_ops_api.close_capability_construction | 200 |
| POST | `/v1/team/ops/acquisition/promote` | team_ops_api.promote_capability | 200 |
| GET | `/v1/team/ops/overview` | team_ops_api.overview | 200 |
| POST | `/v1/team/ops/tasksets` | team_ops_api.submit_taskset | 201 |
| GET | `/v1/team/ops/tasksets` | team_ops_api.list_tasksets | 200 |
| POST | `/v1/team/ops/runs` | team_ops_api.run_skill_evolution | 201 |
| GET | `/v1/team/ops/runs` | team_ops_api.list_runs | 200 |
| GET | `/v1/team/ops/run` | team_ops_api.get_run | 200 |
| POST | `/v1/team/ops/run/promote` | team_ops_api.promote_run | 200 |
| GET | `/v1/team/ops/routines` | team_ops_api.list_routines | 200 |
| POST | `/v1/team/ops/routines` | team_ops_api.create_routine | 201 |
| POST | `/v1/team/ops/routine/disable` | team_ops_api.disable_routine | 200 |
| POST | `/v1/team/ops/routine/restore` | team_ops_api.restore_routine | 200 |
| POST | `/v1/team/ops/routine/run` | team_ops_api.run_routine_now | 200 |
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
| GET | `/v1/project-intent/read` | project_intent_api.get_node | 200 |
| GET | `/v1/project-intent/graph` | project_intent_api.read_graph | 200 |
| GET | `/v1/infrastructure/machines/validate` | infrastructure_api.validate | 200 |
| GET | `/v1/operations/catalog` | operations_api.catalog | 200 |
| GET | `/v1/operations/status` | operations_api.status | 200 |
| GET | `/v1/operations/resident-status` | operations_api.resident_status | 200 |
| GET | `/v1/operations/validate` | operations_api.validate | 200 |
| POST | `/v1/workspaces/observe` | project_workspace_api.observe_workspace | 200 |

## 附录 B：建表语句全表（机器生成）

| 表 | 定义文件 | 列 |
|---|---|---|
| `oc_assistant_session_binding` | oc_app/bootstrap/retired_schemas.py | provider_id, session_id, tenant_id, principal_ref, created_at |
| `hand_host_link` | oc_app/bootstrap/retired_schemas.py | owner_ref, machine_ref, revision |
| `oc_schedule_authority` | oc_app/bootstrap/retired_schemas.py | id, source_digest |
| `oc_schedule_ownership` | oc_app/bootstrap/retired_schemas.py | resource_id |
| `oc_account_authority` | oc_app/modules/account/adapters/sql_store.py | id, source_digest |
| `oc_account_user` | oc_app/modules/account/adapters/sql_store.py | id, role, status, session_epoch, permission_profile, permission_revision, created_at, password_algo, password_n, preferences |
| `oc_account_invite` | oc_app/modules/account/adapters/sql_store.py | user_id, issued_at |
| `oc_account_credential` | oc_app/modules/account/adapters/sql_store.py | hash, engine, expires_at, projects |
| `oc_account_device` | oc_app/modules/account/adapters/sql_store.py | user_code, authorization_code_hash, machine_ref, created_at, approved_by |
| `oc_account_password_reset_request` | oc_app/modules/account/adapters/sql_store.py | id, requested_at |
| `oc_account_password_reset_grant` | oc_app/modules/account/adapters/sql_store.py | hash, issued_by, issued_at |
| `oc_account_bootstrap_grant` | oc_app/modules/account/adapters/sql_store.py | id, issued_at |
| `oc_account_identity` | oc_app/modules/account/adapters/sql_store.py | issuer, user_id, email, linked_at |
| `oc_account_identity_claim` | oc_app/modules/account/adapters/sql_store.py | email, issued_at |
| `oc_account_oauth_client` | oc_app/modules/account/adapters/sql_store.py | client_id, redirect_uris, grant_types, token_endpoint_auth_method, created_at, extra |
| `oc_account_oauth_code` | oc_app/modules/account/adapters/sql_store.py | hash, client_id, owner, redirect_uri, resource, created_at, extra |
| `oc_account_oauth_refresh` | oc_app/modules/account/adapters/sql_store.py | hash, client_id, owner, scopes, access_label, revoked, extra |
| `oc_authorization_authority` | oc_app/modules/authorization/adapters/sql_repository.py | id, state, source_digest, format_version, activated_at |
| `oc_tenant` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, status, revision, created_at, updated_at |
| `oc_resource_scope` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, scope_kind, scope_ref, status, revision, created_at, updated_at |
| `oc_scope_membership` | oc_app/modules/authorization/adapters/sql_repository.py | membership_id, tenant_id, scope_kind, scope_ref, principal_id, role, status, revision, created_at, updated_at |
| `oc_capability_assignment` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, principal_id, profile_id, overrides, revision, created_at, updated_at |
| `oc_access_revision` | oc_app/modules/authorization/adapters/sql_repository.py | tenant_id, revision, updated_at |
| `oc_authorization_import` | oc_app/modules/authorization/adapters/sql_repository.py | import_id, source_digest, counts, applied_at |
| `automation_seat` | oc_app/modules/automation/adapters/sql_repository.py | principal_ref, client_id, state, last_check_in_at, revision, doc |
| `automation_definition` | oc_app/modules/automation/adapters/sql_repository.py | principal_ref, version, saved_at, digest, doc |
| `automation_decision` | oc_app/modules/automation/adapters/sql_repository.py | decision_id, principal_ref, message_ref, task_ref, outcome, created_at, doc |
| `message_cutover_intent` | oc_app/modules/message/adapters/migrations.py | id, recipient_ref |
| `message` | oc_app/modules/message/adapters/migrations.py | message_id, recipient_ref, producer_id, source_event_key, message_type, kind, priority, completion_policy, state, occurred_at, received_at, resolved_at, withdrawn_at, revision, payload_digest, doc |
| `message_disposition` | oc_app/modules/message/adapters/migrations.py | message_id, principal_ref, read_at, snoozed_until, acknowledged_at, updated_at, revision, doc |
| `message_command_receipt` | oc_app/modules/message/adapters/migrations.py | receipt_ref, principal_ref, idempotency_key, message_id, operation, request_digest, created_at, result_doc |
| `message_cutover_guard` | oc_app/modules/message/adapters/migrations.py | valid |
| `reconcile_binding` | oc_app/modules/reconciliation/adapters/schema.py | binding_ref, owner_ref, state, revision, updated_at, doc |
| `reconcile_coverage` | oc_app/modules/reconciliation/adapters/schema.py | owner_ref, source_ref, source_epoch, revision, updated_at, doc |
| `reconcile_run` | oc_app/modules/reconciliation/adapters/schema.py | run_ref, owner_ref, binding_ref, idempotency_key, state, revision, created_at, updated_at, doc |
| `reconcile_plan` | oc_app/modules/reconciliation/adapters/schema.py | run_ref, plan_digest, created_at, doc |
| `reconcile_operation_receipt` | oc_app/modules/reconciliation/adapters/schema.py | run_ref, operation_id, outcome, updated_at, doc |
| `oc_resident_reporter_binding` | oc_app/modules/resident/adapters/reports.py | provider_ref, principal_id, created_at |
| `oc_resident_report` | oc_app/modules/resident/adapters/reports.py | kind, provider_ref, target_ref, sequence, state, observed_at, payload, payload_digest, reporter_principal_id, idempotency_key, created_at |
| `oc_team_authority` | oc_app/modules/team/adapters/sql_state.py | id, source_digest |
| `oc_team_{kind}` | oc_app/modules/team/adapters/sql_state.py | id, position |
| `oc_team_record` | oc_app/modules/team/adapters/sql_state.py | kind, id, position |
| `oc_usage_authority` | oc_app/modules/team/adapters/sql_usage.py | id, source_digest |
| `oc_usage_event` | oc_app/modules/team/adapters/sql_usage.py | source, ingested_at, kind, count |
| `oc_usage_cursor` | oc_app/modules/team/adapters/sql_usage.py | source, position |
| `oc_usage_status` | oc_app/modules/team/adapters/sql_usage.py | id |
| `work_task_lease` | oc_app/modules/work/adapters/objectdb_leases.py | lease_id, project, task_id, attempt_no, state, is_open, unsettled, token_hash, holder_key, expires_at, revision, created_at, updated_at, doc |
| `work_task_lease_event` | oc_app/modules/work/adapters/objectdb_leases.py | event_id, lease_id, project, task_id, kind, actor, summary, doc, created_at |
| `work_task_offer` | oc_app/modules/work/adapters/objectdb_leases.py | project, task_id, offered_at |
| `work_dispatch_control` | oc_app/modules/work/adapters/objectdb_leases.py | scope, paused, revision, note, updated_by, updated_at |
| `work_agent_presence` | oc_app/modules/work/adapters/objectdb_leases.py | agent_key, principal, last_seen_at, doc |
| `work_plan_commit_receipt_next` | oc_app/modules/work/adapters/objectdb_receipts.py | receipt_id, project, plan_digest, committed_at, doc |
| `work_plan_change_evidence_next` | oc_app/modules/work/adapters/objectdb_receipts.py | seq, event_id, project, task_id, kind, occurred_at, doc |
| `work_board` | oc_app/modules/work/adapters/objectdb_store.py | project, created_at |
| `work_task` | oc_app/modules/work/adapters/objectdb_store.py | task_id, project, title, description, status, active, revision, idempotency_key, metadata, created_at, updated_at |
| `work_task_dependency` | oc_app/modules/work/adapters/objectdb_store.py | task_id, depends_on |
| `work_task_comment` | oc_app/modules/work/adapters/objectdb_store.py | comment_id, task_id, author, body, created_at |
| `work_task_next` | oc_app/modules/work/adapters/objectdb_store.py | task_id, project, title, description, status, active, revision, idempotency_key, metadata, created_at, updated_at |
| `work_task_dependency_next` | oc_app/modules/work/adapters/objectdb_store.py | task_id, depends_on |
| `work_task_comment_next` | oc_app/modules/work/adapters/objectdb_store.py | comment_id, task_id, author, body, created_at |
| `work_task_lease_next` | oc_app/modules/work/adapters/objectdb_store.py | lease_id, project, task_id, attempt_no, state, is_open, unsettled, token_hash, holder_key, expires_at, revision, created_at, updated_at, doc |
| `work_task_lease_event_next` | oc_app/modules/work/adapters/objectdb_store.py | event_id, lease_id, project, task_id, kind, actor, summary, doc, created_at |
| `work_task_offer_next` | oc_app/modules/work/adapters/objectdb_store.py | task_id, project, offered_at |
| `oc_outbox` | oc_app/platform/messaging/sqlite_store.py | message_id, topic, payload_json, created_at, attempts, state, claimed_by, claimed_at, sent_at, last_error |
| `oc_inbox` | oc_app/platform/messaging/sqlite_store.py | consumer, message_id, payload_hash, received_at |
| `founder_signal` | oc_app/platform/persistence/legacy_message_migration.py | signal_id, producer_id, source_event_id, signal_type, group_name, severity, blocking, state, occurred_at, received_at, resolved_at, payload_digest, doc |
| `area` | oc_app/platform/persistence/object_db.py | slug, owner_ref, status, revision, created_at, updated_at, doc |
| `goal` | oc_app/platform/persistence/object_db.py | slug, owner_ref, area, status, revision, created_at, updated_at, doc |
| `focus` | oc_app/platform/persistence/object_db.py | id, owner_ref, revision, created_at, updated_at, doc |
| `project` | oc_app/platform/persistence/object_db.py | slug, owner_ref, status, exposure, revision, created_at, updated_at, doc |
| `project_member` | oc_app/platform/persistence/object_db.py | project, principal_ref |
| `project_binding_ticket` | oc_app/platform/persistence/object_db.py | ticket_id, ticket_hash, owner_ref, state, expires_at, updated_at, doc |
| `project_tree_cutover` | oc_app/platform/persistence/object_db.py | id, state, source_digest, format_version, applied_at, doc |
| `project_knowledge_promotion` | oc_app/platform/persistence/object_db.py | promotion_id, project, task_id, idempotency_key, state, genre, created_at, updated_at, doc |
| `project_intent_node` | oc_app/platform/persistence/object_db.py | project, id, kind, revision, doc |
| `record` | oc_app/platform/persistence/object_db.py | seq, id, owner_ref, at, kind, target_ref, outcome, doc |
| `work_plan_commit_receipt` | oc_app/platform/persistence/object_db.py | receipt_id, project, plan_digest, committed_at, doc |
| `work_plan_change_evidence` | oc_app/platform/persistence/object_db.py | seq, event_id, project, task_id, kind, occurred_at, doc |
| `project_adoption_run` | oc_app/platform/persistence/object_db.py | run_id, owner_ref, source_id, state, revision, created_at, updated_at, doc |
| `project_adoption_checkpoint` | oc_app/platform/persistence/object_db.py | owner_ref, source_id, cursor_digest, project_ref, updated_at, doc |
| `project_adoption_receipt` | oc_app/platform/persistence/object_db.py | run_id, operation_id, outcome, updated_at, doc |
| `task_session_binding` | oc_app/platform/persistence/object_db.py | binding_id, project, task_id, provider, provider_session_ref, provider_agent_ref, idempotency_key, created_by, created_at, released_at, doc |
| `automation_attempt_binding` | oc_app/platform/persistence/object_db.py | attempt_id, project, task_id, task_revision, prefect_flow_run_ref, task_session_binding_id, idempotency_key, created_at, updated_at, doc |
| `automation_runner` | oc_app/platform/persistence/object_db.py | runner_ref, status, revision, updated_at, doc |
| `automation_lane` | oc_app/platform/persistence/object_db.py | lane_ref, status, revision, updated_at, doc |
| `project_automation_policy` | oc_app/platform/persistence/object_db.py | project, enabled, revision, updated_at, doc |
| `workspace_instance` | oc_app/platform/persistence/object_db.py | workspace_ref, machine_ref, project, root_fingerprint, verification, revision, last_seen_at, doc |
| `project_execution_workspace` | oc_app/platform/persistence/object_db.py | project, machine_ref, verification, revision, updated_at, doc |
| `information_event` | oc_app/platform/persistence/object_db.py | event_id, source, kind, stage, priority, received_at, updated_at, doc |
| `notification_subscription` | oc_app/platform/persistence/object_db.py | subscription_id, principal_id, endpoint_digest, endpoint, p256dh, auth_secret, enabled, minimum_severity, quiet_start, quiet_end, timezone, created_at, updated_at, last_success_at, last_failure_at, doc |
| `{LEDGER}` | storage/migrations.py | migration_id, checksum, result, applied_at |
| `probe` | storage/storage-ops/probe_python_sql.py | id |

## 附录 C：MCP 节点全表（机器生成）

### MCP 节点骨架：agent（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `agent` | role |  |  | See which Agents are connected to OC, what each can do and what each runs; not Tasks. |  |
| `agent/inventory` | skill(引导动作) |  |  | Have this Agent state what it is, what it can do and what it runs on a schedule, and record it in OC. |  |
| `agent/overview` | skill(引导动作) |  |  | Tell the person which Agents are connected to OC, what each is doing and what each runs. |  |

### MCP 节点骨架：project（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `project` | role |  |  | Manage the Project tree, lifecycle, resources and workspace bindings; not Tasks. |  |
| `project/types` | role |  |  | Resolve mandatory Project Types to Team Roles before typed work. |  |
| `project/types/resolve` | tool | 读 | project, types | Resolve one existing Project's types, or a proposed types list, to mandatory Team Role refs without running them. | project/create, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource` | role |  |  | Read and govern a Project's Resource tree and promotion queue. |  |
| `project/resource/document-policy` | tool | 读 | slug* | Read the Project's six-genre storage policy. |  |
| `project/resource/resolve-document` | tool | 读 | genre*, path, slug* | Resolve one stable Project document ref to Project Resource or Project Git. |  |
| `project/resource/update-document-policy` | tool | 写 | document_policy*, expected_revision*, slug* | Replace the complete six-genre storage policy under Project CAS. |  |
| `project/resource/list-knowledge-promotions` | tool | 读 | cursor, limit, project*, state, task_id | List bounded knowledge promotion metadata. |  |
| `project/resource/get-knowledge-promotion` | tool | 读 | include_draft, promotion_id* | Read one promotion and optionally its Root-scoped draft. |  |
| `project/resource/decide-knowledge-promotion` | tool | 写 | decision*, expected_revision*, note, promotion_id* | Founder-only approval or rejection of one Project knowledge candidate. |  |
| `project/resource/record-knowledge-receipt` | tool | 写 | expected_revision*, promotion_id*, receipt* | Record the Git commit receipt for an approved knowledge manifest. |  |
| `project/resource/search` | tool | 读 | limit, project, query*, tag | Semantic-search Resource text in authorized Projects. | project/organize, project/merge, project/distill |
| `project/resource/ingest-adr` | tool | 写 | markdown*, project* | Ingest one ADR into an authorized Project's durable Resource tree. |  |
| `project/resource/list` | tool | 读 | limit, path, project* | List one Project Resource directory without reading bodies. | project/save, project/organize, project/merge, project/distill, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource/read` | tool | 读 | byte_budget, project*, ref*, tail_bytes | Read one selected Project Resource. | project/save, project/organize, project/merge, project/distill, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource/write` | tool | 写 | body*, expected_etag, project*, ref* | Create or replace one Project Resource with optional etag CAS. | project/save, project/organize, project/merge, project/distill, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resource/append` | tool | 写 | body*, destination*, expected_etag, project*, title | Append one durable entry to a Project Resource. | project/save, project/organize, project/merge, project/distill |
| `project/save` | skill(引导动作) |  |  | Save what is worth keeping from the current conversation into one Project. |  |
| `project/organize` | skill(引导动作) |  |  | Tidy one Project's resources: clear structure, current pages, an index a person can read. |  |
| `project/merge` | skill(引导动作) |  |  | Merge pages of one Project that repeat or contradict each other into one current page. |  |
| `project/distill` | skill(引导动作) |  |  | Abstract reusable lessons and methods from one Project's resources and finished work. |  |
| `project/create` | skill(引导动作) |  |  | Create a Project after the person confirms its name, purpose and place in the tree. |  |
| `project/list-projects` | tool | 读 |  | List Project declarations. | project/create, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/get-project` | tool | 读 | slug* | Read one Project declaration. | project/save, project/organize, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/create-project` | tool | 写 | description, parent, slug*, tags, title, types | Create one Project node after explicit review. A Project may be a durable container without a local workspace; bind one separately only when execution needs it. | project/create, team/area/manage-area-project, team/goal/manage-goal-project |
| `project/update-project` | tool | 写 | description, expected_revision*, parent, slug*, tags, title, types | Revise an existing Project declaration under CAS. | team/area/manage-area-project, team/goal/manage-goal-project |
| `project/pause-project` | tool | 写 | expected_revision*, slug* | Pause an active Project. | team/area/manage-area-project, team/goal/manage-goal-project |
| `project/resume-project` | tool | 写 | expected_revision*, slug* | Resume a paused Project. | team/area/manage-area-project, team/goal/manage-goal-project |
| `project/archive-project` | tool | 写 | expected_revision*, slug* | Archive an active or paused Project. | team/area/manage-area-project, team/goal/manage-goal-project |
| `project/list-project-workspaces` | tool | 读 | cursor, limit, project* | List observed, bound, stale, and revoked Workspace instances for one Project. |  |
| `project/select-project-workspace` | tool | 写 | expected_revision, project*, workspace_ref* | Select one active bound Workspace as the Project's default Workspace under CAS. |  |
| `project/revoke-project-workspace` | tool | 写 | expected_revision*, project*, reason*, workspace_ref* | Revoke a Project Workspace binding under CAS, retain audit history, and retire it as the Project's default Workspace. |  |

### MCP 节点骨架：project-intent（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `project-intent` | role |  |  | Manage a Project's normative decisions, constraints, links and review states. |  |
| `project-intent/get-intent-node` | tool | 读 | node_ref* | Read a Project Intent node by stable ref. |  |
| `project-intent/read-intent-graph` | tool | 读 | project* | Read a Project Intent graph and its deterministic errors. |  |
| `project-intent/query-intent-graph` | tool | 读 | depth, kinds, project*, start_refs, states | Read a bounded Project Intent subgraph. |  |
| `project-intent/validate-intent-graph` | tool | 读 | project* | Validate one Project Intent graph without repair. |  |
| `project-intent/ask-intent-context` | tool | 读 | project* | Read deterministic normative material for a Project Intent Ask. |  |
| `project-intent/dream-intent-graph` | tool | 读 | project* | Produce propose-only Project Intent graph findings. |  |
| `project-intent/create-intent-node` | tool | 写 | body, kind*, ordinal, project_ref*, refinement_mode, request_id, title*, truth | Create one Project Intent node with request-id identity. |  |
| `project-intent/patch-intent-node` | tool | 写 | body, expected_revision*, node_ref*, ordinal, refinement_mode, title, truth | CAS-update mutable semantics of a proposed Project Intent node. |  |
| `project-intent/replace-intent-links` | tool | 写 | conflicts_with, constrained_by, expected_revision*, node_ref*, refined_by, supersedes, supported_by | CAS-replace explicit typed links on one Project Intent node. |  |
| `project-intent/accept-intent-node` | tool | 写 | expected_revision*, node_ref*, replacement_ref | Accept a graph-valid proposed node. |  |
| `project-intent/reject-intent-node` | tool | 写 | expected_revision*, node_ref*, replacement_ref | Reject a proposed node. |  |
| `project-intent/archive-intent-node` | tool | 写 | expected_revision*, node_ref*, replacement_ref | Archive a terminal or proposed node. |  |
| `project-intent/supersede-intent-node` | tool | 写 | expected_revision*, node_ref*, replacement_ref | Mark an accepted node superseded by an accepted replacement. |  |

### MCP 节点骨架：reconciliation（机器生成，完整）

| ref | 类型 | 读/写 | 入参(必填*) | 描述 | 被哪些 Skill 引用 |
|---|---|---|---|---|---|
| `reconciliation` | role |  |  | 把 Agent 或人上传的会话内容经审阅更新到 OC。 |  |
| `reconciliation/list-sources` | tool | 读 | agent_ref, limit | List Coverage, recent runs, existing Bindings and target Projects. |  |
| `reconciliation/get-reconciliation` | tool | 读 | run_ref* | Read one Reconciliation run, exact plan, decisions and receipts. |  |
| `reconciliation/request-reconciliation` | tool | 写 | binding_ref, idempotency_key*, scope, selector, target_policy, upload | Collect an authorized scope and create one exact reviewed plan without applying it. |  |
| `reconciliation/decide-reconciliation` | tool | 写 | decision*, idempotency_key, plan_digest*, run_ref*, target_policy | Approve, dismiss, revise or abort only the exact current plan digest. |  |
| `reconciliation/resume-reconciliation` | tool | 写 | plan_digest*, run_ref* | Resume the same failed run through stored operation receipts. |  |
| `reconciliation/list-sync-bindings` | tool | 读 |  | List persistent source scopes and their trigger state. |  |
| `reconciliation/put-sync-binding` | tool | 写 | authorization_ref*, binding_ref, expected_revision, scope_policy, selector*, target_policy, trigger | Create or revise an explicitly authorized continuous reconciliation binding. |  |
| `reconciliation/set-sync-binding-state` | tool | 写 | binding_ref*, expected_revision*, state* | Activate, pause or revoke one persistent SyncBinding under CAS. |  |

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
| `work/task-execution/task-result/read-context` | tool | 读 | byte_budget, ref*, subject_ref* | Read one selected Task Context document. |  |
| `work/task-execution/task-result/write-result` | tool | 写 | body*, document*, expected_etag, subject_ref* | Create or replace findings.md or acceptance.md under optional etag CAS. |  |
| `work/task-execution/task-result/append-result` | tool | 写 | body*, document*, expected_etag, subject_ref*, title | Append a durable entry to findings.md or acceptance.md. |  |
| `work/task-execution/list-context` | tool | 读 | limit, path, subject_ref* | List one Task Context without loading document bodies. |  |
| `work/task-execution/read-context` | tool | 读 | byte_budget, ref*, subject_ref* | Read one selected Task Context document. |  |
| `work/task-execution/append-notes` | tool | 写 | body*, expected_etag, subject_ref*, title | Append resumable execution state to this Task's notes.md. |  |
| `work/root-task-execution` | role |  |  | Execute and consolidate the unique Root Task of one affair. |  |
| `work/root-task-execution/root-task-result` | role |  |  | Consolidate one complete affair and consider long-term Project knowledge. |  |
| `work/root-task-execution/root-task-result/task-result` | role |  |  | Publish reviewable Task findings and acceptance evidence. |  |
| `work/root-task-execution/root-task-result/task-result/read-context` | tool | 读 | byte_budget, ref*, subject_ref* | Read one selected Task Context document. |  |
| `work/root-task-execution/root-task-result/task-result/write-result` | tool | 写 | body*, document*, expected_etag, subject_ref* | Create or replace findings.md or acceptance.md under optional etag CAS. |  |
| `work/root-task-execution/root-task-result/task-result/append-result` | tool | 写 | body*, document*, expected_etag, subject_ref*, title | Append a durable entry to findings.md or acceptance.md. |  |
| `work/root-task-execution/root-task-result/project-knowledge` | role |  |  | Contribute selected Root findings to curated Project knowledge. |  |
| `work/root-task-execution/root-task-result/project-knowledge/document-policy` | tool | 读 | slug* | Read the Project's six-genre storage policy. |  |
| `work/root-task-execution/root-task-result/project-knowledge/resolve-document` | tool | 读 | genre*, path, slug* | Resolve one stable Project document ref to Project Resource or Project Git. |  |
| `work/root-task-execution/root-task-result/project-knowledge/propose-knowledge` | tool | 写 | body*, expected_target_etag, genre*, idempotency_key*, path*, project*, source_refs*, task_id*, title* | Propose selected Root Task findings for Founder-reviewed Project knowledge. |  |
| `work/root-task-execution/root-task-result/project-knowledge/list-knowledge-promotions` | tool | 读 | cursor, limit, project*, state, task_id | List bounded knowledge promotion metadata. |  |
| `work/root-task-execution/root-task-result/project-knowledge/get-knowledge-promotion` | tool | 读 | include_draft, promotion_id* | Read one promotion and optionally its Root-scoped draft. |  |
| `work/root-task-execution/root-task-result/project-knowledge/record-knowledge-receipt` | tool | 写 | expected_revision*, promotion_id*, receipt* | Record the Git commit receipt for an approved knowledge manifest. |  |
| `work/root-task-execution/list-context` | tool | 读 | limit, path, subject_ref* | List one Task Context without loading document bodies. |  |
| `work/root-task-execution/read-context` | tool | 读 | byte_budget, ref*, subject_ref* | Read one selected Task Context document. |  |
| `work/root-task-execution/append-notes` | tool | 写 | body*, expected_etag, subject_ref*, title | Append resumable execution state to this Task's notes.md. |  |
| `work/claim` | role |  |  | Claim, report on and submit one Task under an exclusive lease. |  |
| `work/claim/register-agent` | tool | 写 | agent*, capacity, machine, machine_label, projects, schedules, version, wake | Declare this Agent's kind and the Projects it serves, so its person sees it by name. |  |
| `work/claim/next-task` | tool | 写 | agent*, machine, project, slot | Claim the next automatic Task this Agent may run, or learn why none is offered. |  |
| `work/claim/claim-task` | tool | 写 | agent*, project, task_id* | Claim one named ready Task, automatic or manual. |  |
| `work/claim/report-progress` | tool | 写 | control_revision, lease*, percent, summary* | Report one sentence of progress, extend the lease and receive the current instruction. |  |
| `work/claim/check-lease` | tool | 写 | lease* | Read the held Task's current instruction and keep the lease alive, without a timeline entry. |  |
| `work/claim/ask-human` | tool | 写 | lease*, options, question* | Ask the person a question or for approval and wait for the answer. |  |
| `work/claim/submit-task` | tool | 写 | lease*, summary | Finish the held Task once findings and acceptance evidence are published. |  |
| `work/claim/release-task` | tool | 写 | blocked, lease*, reason* | Give the held Task back with a reason; blocked keeps it off the queue. |  |
| `work/plan` | skill(引导动作) |  |  | Turn one thing the person wants done into a small set of Tasks they approve. |  |
| `work/next` | skill(引导动作) |  |  | Tell the person which Tasks are waiting for them right now, and why. |  |
| `work/explain` | skill(引导动作) |  |  | Explain one Task's outcome to the person in plain words, from its record. |  |
| `work/tidy` | skill(引导动作) |  |  | Tidy the Task list: finished, stale and duplicate Tasks, and dependencies that no longer hold. |  |
| `work/list-tasks` | tool | 读 | include_archived, limit, project | List visible Tasks, optionally of one Project or (project=none) of no Project. | work/next, work/tidy |
| `work/get-task` | tool | 读 | project, task_id* | Read one Work-authoritative Task. | work/explain, work/tidy |
| `work/ready-tasks` | tool | 读 | limit, project | List Tasks whose dependencies are complete. | work/next |
| `work/task-graph` | tool | 读 | limit, project, task_id | Read the Task DAG, optionally of one Project, or one Root Task's complete dependency closure. | work/explain, work/tidy |
| `work/create-task` | tool | 写 | acceptance, agent, allocation, assignee, brief, dependencies, description, execution_mode, idempotency_key, machine, project, required_capabilities, spec, title*, unattended | Create a Task; it may optionally belong to a Project. |  |
| `work/update-task` | tool | 写 | agent, allocation, assignee, description, execution_mode, expected_revision, machine, project, task_id*, title, unattended | Update Task content, Profile assignment, or execution mode. | work/tidy |
| `work/move-task` | tool | 写 | expected_revision, project, status*, task_id* | Move a Task to a lifecycle column. | work/tidy |
| `work/add-dependency` | tool | 写 | depends_on*, project, task_id* | Make one Task wait for another Task; cycles are rejected. |  |
| `work/remove-dependency` | tool | 写 | depends_on*, project, task_id* | Remove one Task dependency edge. | work/tidy |
| `work/archive-task` | tool | 写 | project, task_id* | Archive an unreferenced Task. | work/tidy |
| `work/add-comment` | tool | 写 | body*, project, task_id* | Append a comment to a Task. | work/tidy |
| `work/list-comments` | tool | 读 | project, task_id* | Read a Task's comments oldest first, with author and time; use it to follow replies. | work/next, work/explain |
| `work/task-lease` | tool | 读 | limit, project, task_id* | Read who holds a Task, its earlier attempts and its progress timeline. | work/next, work/explain |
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
| `team/architect/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/architect/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
| `team/code-reviewer` | role |  |  | 独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试 |  |
| `team/code-reviewer/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/code-reviewer/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/code-reviewer/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
| `team/code-reviewer/list-pull-request-files` | tool | 读 | number*, repo* | 列出一个 PR 改了哪些文件，用来判断改动面。 |  |
| `team/code-reviewer/list-pull-requests` | tool | 读 | repo*, state | 列出仓库当前的 PR，可按状态筛。 |  |
| `team/code-reviewer/read-file` | tool | 读 | path*, ref, repo* | 读远端仓库里一个文件的内容，不用先克隆。 |  |
| `team/code-reviewer/read-pull-request` | tool | 读 | number*, repo* | 读一个 PR 的标题、状态与描述。 |  |
| `team/code-reviewer/read-pull-request-diff` | tool | 读 | number*, repo* | 读一个 PR 的完整 diff。评审先读 diff，再读描述。 |  |
| `team/code-reviewer/search-code` | tool | 读 | query*, repo | 在远端仓库里搜代码，用来找既有实现照着写。 |  |
| `team/code-reviewer/start-pull-request-review` | tool | 写 | number*, repo* | 开一份待提交的评审，逐条攒意见。攒完再 submit。 |  |
| `team/code-reviewer/submit-pull-request-review` | tool | 写 | body, event*, number*, repo* | 提交待评审。可以是 COMMENT / APPROVE / REQUEST_CHANGES —— 不会合并。 |  |
| `team/code-reviewer-codex` | role |  |  | 第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,专抓单模型盲区/成见;高风险 diff… |  |
| `team/code-reviewer-codex/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/code-reviewer-codex/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/code-reviewer-codex/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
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
| `team/dev/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/dev/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
| `team/dev/list-commits` | tool | 读 | ref, repo* | 列出一个分支上的提交。 |  |
| `team/dev/list-issues` | tool | 读 | labels, repo*, state | 列出仓库的 issue，可按状态与标签筛。 |  |
| `team/dev/list-pull-requests` | tool | 读 | repo*, state | 列出仓库当前的 PR，可按状态筛。 |  |
| `team/dev/open-pull-request` | tool | 写 | base*, body, head*, repo*, title* | 从一个已经 push 的分支创建 PR。不会合并它。 |  |
| `team/dev/read-file` | tool | 读 | path*, ref, repo* | 读远端仓库里一个文件的内容，不用先克隆。 |  |
| `team/dev/read-issue` | tool | 读 | number*, repo* | 读一个 issue 的标题、状态与正文。 |  |
| `team/dev/read-pull-request` | tool | 读 | number*, repo* | 读一个 PR 的标题、状态与描述。 |  |
| `team/dev/search-code` | tool | 读 | query*, repo | 在远端仓库里搜代码，用来找既有实现照着写。 |  |
| `team/dev-codex` | role |  |  | targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造走 dev |  |
| `team/dev-codex/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/dev-codex/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/dev-codex/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
| `team/devops` | role |  |  | 运维:部署/监控/通知/回滚 |  |
| `team/devops/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/devops/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
| `team/devops/list-commits` | tool | 读 | ref, repo* | 列出一个分支上的提交。 |  |
| `team/devops/list-workflow-jobs` | tool | 读 | repo*, run_id* | 列出一次 CI 运行里的各个 job 与它们的结果。 |  |
| `team/devops/list-workflow-runs` | tool | 读 | branch, repo* | 列出最近的 CI 运行，用来看一条流水线是不是一直在红。 |  |
| `team/devops/read-file` | tool | 读 | path*, ref, repo* | 读远端仓库里一个文件的内容，不用先克隆。 |  |
| `team/devops/read-job-logs` | tool | 读 | job_id*, repo* | 读一个失败 job 的日志。定位 CI 失败先读它，不要靠猜。 |  |
| `team/devops/read-pull-request` | tool | 读 | number*, repo* | 读一个 PR 的标题、状态与描述。 |  |
| `team/devops/read-workflow-run` | tool | 读 | repo*, run_id* | 读一次 CI 运行的状态与结论。 |  |
| `team/finance` | role |  |  | 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策) |  |
| `team/finance/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/finance/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/frontend` | role |  |  | 前端:Web/移动端实现,交互/可视化/分享/可访问性 |  |
| `team/frontend/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/frontend/click` | tool | 写 | element*, ref* | 点一个元素。element 是给人读的描述，ref 来自页面快照。 |  |
| `team/frontend/fill-form` | tool | 写 | fields* | 一次填多个字段。比逐个 type 少几轮往返。 |  |
| `team/frontend/hover` | tool | 写 | element*, ref* | 悬停在一个元素上，用来触发只在 hover 时出现的东西。 |  |
| `team/frontend/navigate` | tool | 写 | url* | 打开一个 URL。 |  |
| `team/frontend/navigate-back` | tool | 写 |  | 后退一步。 |  |
| `team/frontend/press-key` | tool | 写 | key* | 按一个键，如 Escape / Enter / Tab。 |  |
| `team/frontend/resize-viewport` | tool | 写 | height*, width* | 改视口尺寸。验响应式断点用。 |  |
| `team/frontend/select-option` | tool | 写 | element*, ref*, values* | 在一个下拉里选值。 |  |
| `team/frontend/take-page-snapshot` | tool | 读 |  | 取当前页的可访问性快照。**先做这个再动手** —— 后续操作要用它给出的元素 ref。 |  |
| `team/frontend/take-screenshot` | tool | 读 | full_page | 截当前页。给人看用；判断页面结构用快照，不用截图。 |  |
| `team/frontend/type-text` | tool | 写 | element*, ref*, submit, text* | 往一个输入框里打字。 |  |
| `team/frontend/wait-for` | tool | 写 | seconds, text, text_gone | 等某段文字出现或消失。**别用固定时长的睡眠代替它** —— 那是不稳定测试的主要来源。 |  |
| `team/frontend/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/frontend/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
| `team/goal` | role |  |  | Goal Project 的强制 Type Role：定义有限结果的创建、修改、Resource 和审查方法。 |  |
| `team/goal/manage-goal-project` | skill |  |  | 创建、修改和审查 goal Type Project；把有限结果、期限、成功判据和证据写入普通 Project Resource。 |  |
| `team/growth` | role |  |  | 增长执行机制:转化漏斗、老带新裂变路径、留存、可度量增长实验;【不做】品牌/渠道/活动方向草案(marketing-lead) |  |
| `team/growth/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/growth/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/HumanAgentCoIntent` | role |  |  | 维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 Responsibilities 和 Workflows，维护人类拥有的目标设计，识别当前实现与目标之间的差异，并形成带版本与证据的实施上下文。不替人决定产品意图，也不直接承担代码实现。 |  |
| `team/HumanAgentCoIntent/contexture_discover` | tool | 读 |  | List the top-level capabilities this server serves, as short routing cards. Most are roles: open the one that matches the task; its sub-roles arrive with it, on |  |
| `team/HumanAgentCoIntent/contexture_invoke` | tool | 写 | arguments, ref* | Run a tool that changes something. Use this for every tool whose card says read_only: false. The ref and arguments come from that card. A read-only tool is refu |  |
| `team/HumanAgentCoIntent/contexture_invoke_read_only` | tool | 读 | arguments, ref* | Run a tool that leaves the world unchanged. Use this for every tool whose card says read_only: true. The ref and arguments come from that card. A tool that is n |  |
| `team/HumanAgentCoIntent/contexture_open` | tool | 读 | ref* | Open one role, skill or tool by ref. Opening a role returns its instructions and a card for every skill, tool and sub-role it holds, each with the ref that open |  |
| `team/marketing-lead` | role |  |  | 营销策略:品牌定位、拉新方向、渠道与活动 campaign 策略草稿(产方向草案,不统筹/不指挥他人) |  |
| `team/marketing-lead/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/marketing-lead/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/mcp-canary` | role |  |  | 接线验证件（一次性，验完即删）：端到端验证一条外部 MCP 的接线是否通。不干业务活。 |  |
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
| `team/pm/comment-on-issue` | tool | 写 | body*, number*, repo* | 在一个 issue 下留言。 |  |
| `team/pm/list-issues` | tool | 读 | labels, repo*, state | 列出仓库的 issue，可按状态与标签筛。 |  |
| `team/pm/list-pull-requests` | tool | 读 | repo*, state | 列出仓库当前的 PR，可按状态筛。 |  |
| `team/pm/open-issue` | tool | 写 | body, labels, repo*, title* | 建一个 issue。标题写清楚现象，不是猜测的原因。 |  |
| `team/pm/read-issue` | tool | 读 | number*, repo* | 读一个 issue 的标题、状态与正文。 |  |
| `team/pm/search-issues` | tool | 读 | query* | 跨仓库搜 issue，用来查一个问题是不是已经报过。 |  |
| `team/pm/update-issue` | tool | 写 | body, labels, number*, repo*, state, title | 改一个 issue 的标题、正文、状态或标签。 |  |
| `team/project-learner` | role |  |  | Project 组合审查者：按树、tag 与当前 Work 事实提出继续、暂停、拆分或合并建议 |  |
| `team/qa` | role |  |  | 测试/质量保障:复现用户缺陷与偶发故障、回归验证,审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量) |  |
| `team/qa/software-development` | skill |  |  | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 |  |
| `team/qa/click` | tool | 写 | element*, ref* | 点一个元素。element 是给人读的描述，ref 来自页面快照。 |  |
| `team/qa/fill-form` | tool | 写 | fields* | 一次填多个字段。比逐个 type 少几轮往返。 |  |
| `team/qa/hover` | tool | 写 | element*, ref* | 悬停在一个元素上，用来触发只在 hover 时出现的东西。 |  |
| `team/qa/navigate` | tool | 写 | url* | 打开一个 URL。 |  |
| `team/qa/navigate-back` | tool | 写 |  | 后退一步。 |  |
| `team/qa/press-key` | tool | 写 | key* | 按一个键，如 Escape / Enter / Tab。 |  |
| `team/qa/resize-viewport` | tool | 写 | height*, width* | 改视口尺寸。验响应式断点用。 |  |
| `team/qa/select-option` | tool | 写 | element*, ref*, values* | 在一个下拉里选值。 |  |
| `team/qa/take-page-snapshot` | tool | 读 |  | 取当前页的可访问性快照。**先做这个再动手** —— 后续操作要用它给出的元素 ref。 |  |
| `team/qa/take-screenshot` | tool | 读 | full_page | 截当前页。给人看用；判断页面结构用快照，不用截图。 |  |
| `team/qa/type-text` | tool | 写 | element*, ref*, submit, text* | 往一个输入框里打字。 |  |
| `team/qa/wait-for` | tool | 写 | seconds, text, text_gone | 等某段文字出现或消失。**别用固定时长的睡眠代替它** —— 那是不稳定测试的主要来源。 |  |
| `team/qa/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/qa/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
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
| `team/security/look-up-library-docs` | tool | 读 | library_id*, topic | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |  |
| `team/security/resolve-library-id` | tool | 读 | library* | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |  |
| `team/seo` | role |  |  | SEO/ASO:搜索/应用商店排名、竞品排名变化、关键词、内容结构与优化 |  |
| `team/seo/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/seo/research` | skill |  |  | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 |  |
| `team/social-media` | role |  |  | 社媒运营:小红书/抖音/视频号/公众号的发布、评论区互动与回复、种草与社区(中国平台);【不做】跨渠道客服分类与升级(support) |  |
| `team/support` | role |  |  | 客服:意图分类、回复草稿、升级规则 |  |
| `team/support/productivity` | skill |  |  | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 |  |
| `team/team-consult` | role |  |  | 团队咨询顾问：读实时花名册，给一件事推荐最合适的身份与配套装备，并指出能力缺口。只读，不落卡。 |  |
| `team/team-discuss` | role |  |  | 议事主持：中立挑 panel，组织多个身份就一个开放问题轮流辩论，收敛成纪要。不产可执行卡。 |  |
| `team/windows-vps-operation` | role |  |  | 通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、Windows UI Automation 和视觉 Computer Use 三个执行面，选择最可靠、最可审查的路径完成操作。不负责机器生命周期、基础设施维护、代码开发或业务内容决策。 |  |
| `team/windows-vps-operation/browser` | role |  |  | 通过持久登录的远端 Windows 浏览器执行网页操作。 |  |
| `team/windows-vps-operation/browser/browser_click` | tool | 写 | button, doubleClick, element, modifiers, target* | Perform click on a web page |  |
| `team/windows-vps-operation/browser/browser_fill_form` | tool | 写 | fields* | Fill multiple form fields |  |
| `team/windows-vps-operation/browser/browser_hover` | tool | 写 | element, target* | Hover over element on page |  |
| `team/windows-vps-operation/browser/browser_navigate` | tool | 写 | url* | Navigate to a URL |  |
| `team/windows-vps-operation/browser/browser_navigate_back` | tool | 写 |  | Go back to the previous page in the history |  |
| `team/windows-vps-operation/browser/browser_press_key` | tool | 写 | key* | Press a key on the keyboard |  |
| `team/windows-vps-operation/browser/browser_resize` | tool | 写 | height*, width* | Resize the browser window |  |
| `team/windows-vps-operation/browser/browser_select_option` | tool | 写 | element, target*, values* | Select an option in a dropdown |  |
| `team/windows-vps-operation/browser/browser_snapshot` | tool | 读 | boxes, depth, filename, target | Capture accessibility snapshot of the current page, this is better than screenshot |  |
| `team/windows-vps-operation/browser/browser_take_screenshot` | tool | 读 | element, filename, fullPage, target, type* | Take a screenshot of the current page. You can't perform actions based on the screenshot, use browser_snapshot for actions. |  |
| `team/windows-vps-operation/browser/browser_type` | tool | 写 | element, slowly, submit, target*, text* | Type text into editable element |  |
| `team/windows-vps-operation/browser/browser_wait_for` | tool | 读 | text, textGone, time | Wait for text to appear or disappear or a specified time to pass |  |
| `team/windows-vps-operation/windows-ui` | role |  |  | 通过 Windows UI Automation 与系统 primitive 操作原生应用。 |  |
| `team/windows-vps-operation/windows-ui/App` | tool | 写 | mode, name, window_loc, window_size | Open/start/launch applications and manage windows. Keywords: open, start, launch, program, application, window, foreground, focus, resize. Three modes: 'launch' |  |
| `team/windows-vps-operation/windows-ui/Click` | tool | 写 | button, clicks, label, loc | Performs mouse clicks at specified coordinates [x, y] or passing a UI element's label/id. Supports button types: 'left' for selection/activation, 'right' for co |  |
| `team/windows-vps-operation/windows-ui/Clipboard` | tool | 写 | mode*, text | Copy/paste clipboard operations. Keywords: copy, paste, cut, clipboard, text transfer. Use mode="get" to read current clipboard content, mode="set" to set clipb |  |
| `team/windows-vps-operation/windows-ui/FileSystem` | tool | 写 | append, content, destination, encoding, limit, mode*, offset, overwrite, path*, pattern, recursive, show_hidden | Manages file system operations with eight modes: 'read' (read text file contents with optional line offset/limit), 'write' (create or overwrite a file, set appe |  |
| `team/windows-vps-operation/windows-ui/Move` | tool | 写 | drag, label, loc | Moves mouse cursor to coordinates [x, y] or passing a UI element's label/id. Set drag=True to perform a drag-and-drop operation from the current mouse position  |  |
| `team/windows-vps-operation/windows-ui/MultiEdit` | tool | 写 | labels, locs | Enters text into multiple input fields at specified coordinates locs=[[x,y,text], ...] or using labels=[[label,text], ...]. Provide either locs or labels. |  |
| `team/windows-vps-operation/windows-ui/MultiSelect` | tool | 写 | labels, locs, press_ctrl | Selects multiple items such as files, folders, or checkboxes if press_ctrl=True, or performs multiple clicks if False. Pass locs (list of coordinates) or labels |  |
| `team/windows-vps-operation/windows-ui/Notification` | tool | 写 | app_id*, message*, title* | Sends a Windows toast notification with a title and message. |  |
| `team/windows-vps-operation/windows-ui/PowerShell` | tool | 写 | command*, timeout | Shell/command execution. Keywords: shell, run, execute, cmd, terminal, command line, script. A comprehensive system tool for executing any PowerShell commands.  |  |
| `team/windows-vps-operation/windows-ui/Process` | tool | 写 | force, limit, mode*, name, pid, sort_by | List and kill running processes. Keywords: task manager, running tasks, kill, terminate, stop process, PID, CPU, memory usage. Use mode="list" to list running p |  |
| `team/windows-vps-operation/windows-ui/Registry` | tool | 写 | mode*, name, path*, type, value | Read and write the Windows Registry. Keywords: regedit, registry key, HKEY, HKCU, HKLM, Windows settings, registry value. Use mode="get" to read a value, mode=" |  |
| `team/windows-vps-operation/windows-ui/Scrape` | tool | 读 | query, url*, use_dom, use_sampling | Fetch/scrape web page content from a URL. Keywords: scrape, fetch, browse, web, URL, extract, download, read webpage. By default (use_dom=False), performs a lig |  |
| `team/windows-vps-operation/windows-ui/Screenshot` | tool | 读 | display, height_reference_line, use_annotation, width_reference_line | Captures a fast screenshot-first desktop snapshot with cursor position, desktop/window summaries, and an image. This path skips UI tree extraction for speed. Us |  |
| `team/windows-vps-operation/windows-ui/Scroll` | tool | 写 | direction, label, loc, type, wheel_times | Scrolls at coordinates [x, y], a UI element's label/id, or current mouse position if loc=None. Type: vertical (default) or horizontal. Direction: up/down for ve |  |
| `team/windows-vps-operation/windows-ui/Shortcut` | tool | 写 | shortcut* | Executes keyboard shortcuts using key combinations separated by +. Examples: "ctrl+c" (copy), "ctrl+v" (paste), "alt+tab" (switch apps), "win+r" (Run dialog), " |  |
| `team/windows-vps-operation/windows-ui/Snapshot` | tool | 读 | display, height_reference_line, use_annotation, use_dom, use_ui_tree, use_vision, width_reference_line | Take a screenshot and inspect the screen. Keywords: screenshot, screen capture, see screen, observe, look, inspect, UI elements, what's on screen. Captures comp |  |
| `team/windows-vps-operation/windows-ui/Type` | tool | 写 | caret_position, clear, label, loc, press_enter, text* | Types text at specified coordinates [x, y] or passing a UI element's label/id. Set clear=True to clear existing text first, False to append. Set press_enter=Tru |  |
| `team/windows-vps-operation/windows-ui/Wait` | tool | 读 | duration* | Pauses execution for specified duration in seconds. Use when waiting for: applications to launch/load, UI animations to complete, page content to render, dialog |  |
| `team/windows-vps-operation/windows-ui/WaitFor` | tool | 读 | condition*, interval, text, timeout, use_dom, window_name | Waits until a UI condition is satisfied, polling the Windows accessibility tree inside the tool to avoid repeated Snapshot calls. Conditions: text_exists, activ |  |
| `team/windows-vps-operation/computer-use` | role |  |  | 结构化浏览器与 UIA 无法可靠操作时的视觉 Computer Use 兜底。 |  |
| `team/windows-vps-operation/computer-use/click` | tool | 写 | app*, click_count, element_index, mouse_button, x, y | Click an element by index or pixel coordinates from screenshot. This tool is part of plugin `Computer Use`. |  |
| `team/windows-vps-operation/computer-use/drag` | tool | 写 | app*, from_x*, from_y*, to_x*, to_y* | Drag from one point to another using pixel coordinates. This tool is part of plugin `Computer Use`. |  |
| `team/windows-vps-operation/computer-use/get_app_state` | tool | 读 | app* | Get the state of an already running app's key window and return a screenshot and accessibility tree. This must be called once per assistant turn before interact |  |
| `team/windows-vps-operation/computer-use/list_apps` | tool | 读 |  | List the apps on this computer. Returns the set of apps that are currently running, as well as any that have been used in the last 14 days, including details on |  |
| `team/windows-vps-operation/computer-use/perform_secondary_action` | tool | 写 | action*, app*, element_index* | Invoke a secondary accessibility action exposed by an element. This tool is part of plugin `Computer Use`. |  |
| `team/windows-vps-operation/computer-use/press_key` | tool | 写 | app*, key* | Press a key or key-combination on the keyboard, including modifier and navigation keys.   - This supports xdotool's `key` syntax.   - Examples: "a", "Return", " |  |
| `team/windows-vps-operation/computer-use/scroll` | tool | 写 | app*, direction*, element_index*, pages | Scroll an element in a direction by a number of pages. This tool is part of plugin `Computer Use`. |  |
| `team/windows-vps-operation/computer-use/set_value` | tool | 写 | app*, element_index*, value* | Set the value of a settable accessibility element. This tool is part of plugin `Computer Use`. |  |
| `team/windows-vps-operation/computer-use/type_text` | tool | 写 | app*, text* | Type literal text using keyboard input. This tool is part of plugin `Computer Use`. |  |
| `team/ops` | role |  |  | Internal Role for inspecting, developing, governing, and operating Team itself. |  |
| `team/ops/inspect` | role |  |  | Read Team declarations and bindings. |  |
| `team/ops/inspect/inspect-team` | skill |  |  | Read the declared Team as one Role / Skill / Tool capability tree. |  |
| `team/ops/inspect/list-roster` | tool | 读 |  | Return all typed Team Profile projections. | team/consult, team/capture |
| `team/ops/inspect/get-role` | tool | 读 | name* | Read one typed Team Profile projection. | team/consult |
| `team/ops/inspect/list-resources` | tool | 读 | kind | List Team Skills, MCP connectors, and plugins. | team/consult, team/capture |
| `team/ops/inspect/scope-roster` | tool | 读 | selector* | Filter Profiles by a Team selector. | team/consult |
| `team/ops/inspect/list-hands` | tool | 读 |  | List declared execution runtimes for Team Profiles. | team/consult |
| `team/ops/discover` | role |  |  | Find evidence-backed Team gaps and external capabilities. |  |
| `team/ops/discover/discover-team-opportunities` | skill |  |  | Turn recurring unmet work into evidence-backed capability opportunities. |  |
| `team/ops/discover/acquisition-sources` | tool | 读 |  | List capability sources and installed open-source check providers. |  |
| `team/ops/discover/list-acquisitions` | tool | 读 |  | Resume persistent Team capability construction tasks. |  |
| `team/ops/discover/get-acquisition` | tool | 读 | task_id* | Read candidates, pinned files, experiments and assessments for a Team task. |  |
| `team/ops/discover/create-acquisition` | tool | 写 | brief*, goal, request_key, target_role, title | Start a Team capability construction record for introduction, improvement, equipment, merge, retirement, or diagnosis. |  |
| `team/ops/discover/control-capability-construction` | tool | 写 | action*, controller_generation*, expected_revision*, task_id* | Pause or resume the persistent construction record using its current revision and controller generation. |  |
| `team/ops/discover/refine-capability-construction` | tool | 写 | controller_generation*, expected_revision*, goal*, target_role, task_id*, title | Classify a natural-language construction as introduction, improvement, equipment, merge, retirement, or diagnosis and persist the affected Role; requires the cu |  |
| `team/ops/discover/search-capabilities` | tool | 写 | kind, query*, sources*, task_id* | Search selected external sources and persist candidates; partial source failures are retained. |  |
| `team/ops/discover/import-capability` | tool | 写 | kind, task_id*, url* | Add a public HTTPS source to a construction task without installing it. |  |
| `team/ops/develop` | role |  |  | Build and evaluate Team candidates without applying them. |  |
| `team/ops/develop/develop-team-capability` | skill |  |  | Adapt and evaluate Team capabilities behind a proposal boundary. |  |
| `team/ops/develop/stage-capability` | tool | 写 | candidate_id*, component_id, task_id* | Catalog a source pack or fetch one selected component, then fix its exact files and content digest in isolation. |  |
| `team/ops/develop/check-capability` | tool | 写 | candidate_id*, task_id* | Run installed format and security check providers against one pinned candidate. |  |
| `team/ops/develop/prepare-capability-change` | tool | 写 | candidate_id, description*, existing_kind, existing_name, expected_revision*, name*, request_key, task_id* | Prepare one versioned Team declaration change from either a pinned external candidate or an existing Skill/Role, without user-authored YAML. |  |
| `team/ops/develop/record-target-validation` | tool | 写 | change_id*, evidence_refs*, expected_revision*, outcome*, policy_version, provider_run_ref*, summary*, target_hand*, task_id* | Verify a Work lease (task://lease/<id>) that completed a Task, then bind its evidence to one exact prepared change revision. |  |
| `team/ops/develop/submit-capability-change` | tool | 写 | change_id*, expected_revision*, request_key, task_id* | Submit a prepared change with target-Hand evidence for human review; never approve or apply it. |  |
| `team/ops/develop/close-capability-construction` | tool | 写 | evidence_refs*, expected_revision*, outcome*, summary*, task_id* | Complete a diagnosis or advisory construction as no-change or recommendation-only using explicit evidence; never claim deployment. |  |
| `team/ops/develop/submit-taskset` | tool | 写 | note, reviewed*, skill*, tasks* | Submit explicitly reviewed evidence for one Skill evolution run. |  |
| `team/ops/develop/list-tasksets` | tool | 读 | skill | List reviewed Skill evolution evidence sets without transcript bodies. |  |
| `team/ops/develop/run-skill-evolution` | tool | 写 | backend, dry_run, edit_budget, max_tasks, model, skill*, taskset_id* | Run SkillOpt-Sleep against one reviewed taskset and stage only. |  |
| `team/ops/govern` | role |  |  | Promote, review, and decide Team changes. |  |
| `team/ops/govern/govern-team-change` | skill |  |  | Review evidence, promote candidates, and record human Team decisions. |  |
| `team/ops/govern/create-draft` | tool | 写 | body*, effect, kind*, name*, project, reason*, target_scope*, title* | Propose a Team declaration change for review. | team/capture |
| `team/ops/govern/list-drafts` | tool | 读 | status | List Team declaration proposals by status. | team/capture |
| `team/ops/govern/get-draft` | tool | 读 | draft_id* | Read one complete Team declaration proposal. |  |
| `team/ops/govern/promote-run` | tool | 写 | reason, run_id* | Turn one accepted staged provider candidate into a Team draft. |  |
| `team/ops/govern/decide-draft` | tool | 写 | approval_ref, decision*, draft_id*, note, release_approval_ref, reviewed_digest | Record a governance decision. Static approval permits PR/apply; managed approval requires the exact reviewed digest and native Graph/release approval refs, and  |  |
| `team/ops/govern/promote-capability` | tool | 写 | body*, candidate_id*, evidence*, name*, task_id* | Submit an explicit adaptation YAML and stated evidence as a Team Draft; never apply. |  |
| `team/ops/govern/review-draft-graph` | tool | 写 | draft_id*, proposal_id* | Review one trusted operator/source proposal ID against the exact Team Draft/Eval, source, registry and current identity. Never translates a draft body into exec |  |
| `team/ops/govern/dispatch-draft-graph` | tool | 写 | draft_id* | Explicitly dispatch or recover an approved exact Graph outbox under current policy. Commit/requested/observed remain separate; this never prepares a deployment  |  |
| `team/ops/govern/draft-graph-status` | tool | 读 | draft_id* | Read Team approval/outbox and exact native commit/release/observation receipts; historical observation is not a live worker-adoption claim. |  |
| `team/ops/operate` | role |  |  | Operate providers, runs, and background routines. |  |
| `team/ops/operate/operate-team-routines` | skill |  |  | Observe Team Ops providers, runs, and background routines. |  |
| `team/ops/operate/list-providers` | tool | 读 |  | List internal Team Ops MCP providers and their authority ceilings. |  |
| `team/ops/operate/list-runs` | tool | 读 | limit, status | List manual and SkillOpt-cron Team evolution runs. |  |
| `team/ops/operate/get-run` | tool | 读 | run_id* | Read one Team evolution run and its staged candidate. |  |
| `team/ops/operate/list-routines` | tool | 读 | status | List OC-owned projections of provider-native background routines. |  |
| `team/ops/operate/create-routine` | tool | 写 | backend, edit_budget, hour, max_tasks, minute, model, name*, skill*, taskset_id* | Install a daily stage-only SkillOpt cron routine. |  |
| `team/ops/operate/disable-routine` | tool | 写 | routine_id* | Remove a provider cron entry while retaining OC ownership metadata. |  |
| `team/ops/operate/restore-routine` | tool | 写 | routine_id* | Reinstall a disabled provider cron entry from its OC-owned projection. |  |
| `team/ops/operate/run-routine-now` | tool | 写 | dry_run, routine_id* | Run one routine immediately through the same stage-only provider path. |  |
| `team/consult` | skill(引导动作) |  |  | Help the person decide who in the Team suits a piece of work and what is missing. |  |
| `team/capture` | skill(引导动作) |  |  | Propose turning a method that proved useful into a Team ability, as a draft the person decides on. |  |


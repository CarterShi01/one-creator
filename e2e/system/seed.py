"""Seed only the prerequisites for an isolated Cockpit Next system journey.

This module is run by the local stack supervisor before any browser opens.  It
does not create the Task under test: that business action must come from the UI.
"""

from __future__ import annotations

import argparse
import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.account.application.service import client_credential_label
from oc_app.modules.message import ObjectDbMessageRepository
from oc_app.modules.message.domain import canonical_message
from oc_app.modules.information.adapters import ObjectDbInformationRepository
from oc_app.modules.information.domain import canonical_event
from oc_app.modules.project.adapters import ObjectDbKnowledgePromotionRepository
from oc_app.modules.project.adapters import ObjectDbProjectWorkspaceRepository
from oc_app.modules.project.adapters.objectdb_repository import ObjectDbProjectRepository
from oc_app.modules.project.adapters.content_storage import ContentProjectContextStorage
from oc_app.modules.project.adapters.task_context_storage import ContentTaskContextStorage
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.domain import KnowledgePromotion
from oc_app.modules.project.domain.entities import Project
from oc_app.modules.project.domain.workspace import ProjectWorkspace, WorkspaceInstance, workspace_ref
from oc_app.modules.project.policies.knowledge_promotion import promotion_decision
from oc_app.modules.project_intent.adapters import ObjectDbProjectIntentRepository
from oc_app.modules.project_intent.domain import IntentNode, make_ref
from oc_app.modules.team.adapters.filesystem import JsonDraftRepository
from oc_app.modules.work.adapters import ObjectDbWorkStore
from automation.control import AutomationControlRepository, AutomationRunner
from hands.control.adapters import ObjectDbHandsRepository
from hands.control.domain import RuntimeHostLink


FIXTURE_USER = "e2e-owner"
FIXTURE_PROJECT = "system-e2e"
FIXTURE_TENANT = "oc"


def seed(root: Path) -> None:
    resolved = root.resolve()
    os.environ["OC_PLATFORM_ROOT"] = os.fspath(resolved)
    os.environ["OC_STORAGE_ROOT"] = os.fspath(resolved)
    from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
    from oc_app.bootstrap.owner_import import initialize_empty
    from oc_app.modules.account.adapters.sql_store import AccountStore
    from storage.providers.openviking import OpenVikingConfig, OpenVikingStore
    config = OpenVikingConfig.from_env()
    store = OpenVikingStore(config)
    store.initialize()
    store.mkdir("content/projects")

    catalog, runtime = configure_storage(storage_root=resolved)
    runtime.initialize()
    activate_sql_storage(
        catalog=catalog,
        runtime=runtime,
        mode="fresh",
        source_digest="system-e2e-fixture",
    )
    # Managed content uses the HTTP Store; Notebook initializes its independent
    # native FileStore below. Project resolve-only discovery needs no file gate.
    initialize_empty(dataset='account',factory=runtime.relational)
    initialize_empty(dataset='team',factory=runtime.relational)
    initialize_empty(dataset='usage',factory=runtime.relational)
    initialize_empty(dataset='schedule',factory=runtime.relational)

    account_store = AccountStore(factory=runtime.relational)
    result = account_store.adapter(users).ensure_owner(
        FIXTURE_USER,
        display_name="System E2E Owner",
    )
    if result.get("ok") is not True:
        raise RuntimeError("could not seed isolated owner")

    # A Machine is visible in the owner-scoped onboarding surface only when
    # Account has live enrollment evidence for it. The Host link below remains
    # Provider truth; this client credential is the separate admission truth.
    machine_ref = "machine://core-host"
    account_store.adapter(credentials).issue(
        client_credential_label(machine_ref), owner=FIXTURE_USER,
        kind="client", engine="client", machine_ref=machine_ref,
    )

    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    project_repository = ObjectDbProjectRepository(factory=runtime.relational)
    project_repository.put(
        Project(
            slug="quality", title="质量与可靠性", types=["area"],
            description="让系统的关键业务路径持续可验证，并让失败保持可诊断。",
            owner_ref=f"principal://{FIXTURE_USER}", revision=1,
            created_at=timestamp, updated_at=timestamp,
        ),
        expected_revision=None,
    )
    project_repository.put(
        Project(
            slug="system-e2e-readiness", title="端到端验证闭环", parent="quality",
            types=["goal"], tags=["state:active"],
            description="Cockpit Next 必须能像真人一样完成并复核关键业务路径。",
            owner_ref=f"principal://{FIXTURE_USER}", revision=1,
            created_at=timestamp, updated_at=timestamp,
        ),
        expected_revision=None,
    )
    project_repository.put(
        Project(
            slug=FIXTURE_PROJECT,
            title="系统端到端验证",
            parent="quality",
            tags=["category:verification", "goal:system-e2e-readiness"],
            description="仅存在于本次隔离运行中的 Cockpit Next 系统测试项目。",
            owner_ref=f"principal://{FIXTURE_USER}",
            revision=1,
            created_at=timestamp,
            updated_at=timestamp,
        ),
        expected_revision=None,
    )

    # Current Project deep-management reads are authority-backed and body-on-
    # demand. Seed a small valid graph plus a durable Project Resource so the browser
    # proves the real index/detail boundary instead of merely seeing empty tabs.
    intent_repository = ObjectDbProjectIntentRepository(factory=runtime.relational)
    project_ref = f"project://{FIXTURE_PROJECT}"
    intent_ref = make_ref(FIXTURE_PROJECT, "I-000000000013")
    constraint_ref = make_ref(FIXTURE_PROJECT, "C-000000000013")
    assumption_ref = make_ref(FIXTURE_PROJECT, "A-000000000013")
    evidence_ref = make_ref(FIXTURE_PROJECT, "E-000000000013")
    intent_repository.put(IntentNode(
        ref=intent_ref, node_id="I-000000000013", project_ref=project_ref,
        kind="intent", title="验证关键业务路径可以被 Founder 复核",
        body="系统的关键业务路径必须同时留下自动证据与 Founder 可读证据。",
        state="accepted", refinement_mode="all",
        constrained_by=[constraint_ref], supported_by=[evidence_ref], ordinal=10,
        created_by_ref=f"principal://{FIXTURE_USER}", created_at=timestamp,
        updated_at=timestamp, revision=1,
    ), expected_revision=None)
    intent_repository.put(IntentNode(
        ref=constraint_ref, node_id="C-000000000013", project_ref=project_ref,
        kind="constraint", title="不能用合成结果冒充真实 Provider",
        body="Contract 证据只证明协议装配；真实模型质量必须由候选环境证据裁决。",
        state="accepted", ordinal=20, created_by_ref=f"principal://{FIXTURE_USER}",
        created_at=timestamp, updated_at=timestamp, revision=1,
    ), expected_revision=None)
    intent_repository.put(IntentNode(
        ref=assumption_ref, node_id="A-000000000013", project_ref=project_ref,
        kind="assumption", title="Founder 可以从证据快速定位失败原因",
        body="这仍是待验证前提，需要通过逐阶段体验审查确认。",
        state="proposed", truth="unknown", ordinal=30,
        created_by_ref=f"principal://{FIXTURE_USER}", created_at=timestamp,
        updated_at=timestamp, revision=1,
    ), expected_revision=None)
    intent_repository.put(IntentNode(
        ref=evidence_ref, node_id="E-000000000013", project_ref=project_ref,
        kind="evidence", title="系统 E2E Founder Review 收据",
        body="每个 Checkpoint 同时记录页面可见结论、Authority 摘要与传输结果。",
        state="accepted", ordinal=40, created_by_ref=f"principal://{FIXTURE_USER}",
        created_at=timestamp, updated_at=timestamp, revision=1,
    ), expected_revision=None)
    ContentProjectContextStorage(store).project_context(
        FIXTURE_USER, FIXTURE_PROJECT, "resources",
    ).append(
        "memory.md",
        "当前验收顺序以 Founder 业务递进为准；任务执行材料必须经过人工判断后才能提升为长期项目知识。",
        title="系统 E2E 项目记忆",
    )

    # Runtime configuration begins with facts that are normally produced by
    # `oc agent` plus the required Project Binding. Runner is an internal
    # resolution fact: Agent Center intentionally has no naked Runner creation
    # UI. The browser discovers the Agent/location, then only chooses it for the
    # Project and enables the automation policy.
    workspace = "/workspaces/system-e2e"
    root_fingerprint = hashlib.sha256(workspace.encode("utf-8")).hexdigest()
    workspace_repository = ObjectDbProjectWorkspaceRepository(factory=runtime.relational)
    ref = workspace_ref(machine_ref, workspace)
    workspace_repository.put_instance(
        WorkspaceInstance(
            workspace_ref=ref,
            machine_ref=machine_ref,
            workspace=workspace,
            project=FIXTURE_PROJECT,
            root_fingerprint=root_fingerprint,
            verification="bound",
            observed_by="project-binding",
            revision=1,
            first_seen_at=timestamp,
            last_seen_at=timestamp,
        ),
        expected_revision=None,
    )
    workspace_repository.put(
        ProjectWorkspace(
            project=FIXTURE_PROJECT, workspace_ref=ref,
            machine_ref=machine_ref, workspace=workspace,
            verification="confirmed", root_fingerprint=root_fingerprint,
            revision=1, created_by=f"principal://{FIXTURE_USER}",
            updated_by=f"principal://{FIXTURE_USER}",
            created_at=timestamp, updated_at=timestamp,
        ),
        expected_revision=None,
    )
    ObjectDbHandsRepository(factory=runtime.relational).put_host_link(
        RuntimeHostLink(
            owner_ref=f"principal://{FIXTURE_USER}",
            provider_host_ref="system-e2e-host",
            machine_ref=machine_ref,
            paired_by="system-e2e-fixture",
            created_at=timestamp,
        )
    )
    AutomationControlRepository(factory=runtime.relational).put_runner(
        AutomationRunner(
            runner_ref="system-e2e-pi",
            name="System E2E Pi",
            machine_ref=machine_ref,
            hand="pi",
            agent_ref="agent://system-e2e-pi",
            status="enabled",
            max_concurrency=1,
            revision=1,
            created_by="provider://omnigent",
            updated_by="provider://omnigent",
            created_at=timestamp,
            updated_at=timestamp,
        ),
        expected_revision=None,
    )

    # Knowledge-promotion review begins after an agent has completed a real
    # Root Task. That prerequisite lives in the same Work authority the browser
    # journey uses; only the Founder decision is performed by the test. The Task
    # keeps the identifier its seeded evidence and promotion refer to, so Tasks
    # created by the journeys are numbered after it.
    work = ObjectDbWorkStore(factory=runtime.relational)
    work.ensure_project(FIXTURE_PROJECT)
    with runtime.relational.transaction() as connection:
        connection.execute(
            "INSERT INTO work_task(task_id, project, title, description, status, active, "
            "revision, idempotency_key, metadata, created_at, updated_at) "
            "VALUES(9001, ?, ?, ?, 'done', 1, 1, NULL, '{}', ?, ?)",
            (FIXTURE_PROJECT, "系统 E2E：研究来源核验规则",
             "Root Task 已形成 findings，等待 Founder 审核是否沉淀为项目知识。",
             timestamp, timestamp),
        )
    seeded = work.get_task(FIXTURE_PROJECT, "9001")
    if seeded is None or seeded["status"] != "done":
        raise RuntimeError("could not seed the completed Root Task")

    # Seed the Task-owned evidence and pending metadata that precede a Founder
    # knowledge decision. The browser performs the approval and then reads the
    # resulting durable Project document from its owner surface.
    task_storage = ContentTaskContextStorage(store)
    findings = task_storage.write(
        FIXTURE_PROJECT,
        "9001",
        "findings.md",
        "研究结论：所有外部事实都要保留一手来源，无法核验时失败关闭。\n",
        expected_etag=None,
    )
    promotion_id = "kpr_00000000000000000000000000000053"
    draft = task_storage.write(
        FIXTURE_PROJECT,
        "9001",
        f"promotions/{promotion_id}.md",
        "# 来源核验规则\n\n项目研究结论必须引用一手来源；无法核验时明确标记未知。\n",
        expected_etag=None,
    )
    def authorize_fixture_project(slug: str, _write: bool) -> str:
        if slug != FIXTURE_PROJECT:
            raise PermissionError("system E2E fixture only authorizes its seeded project")
        return FIXTURE_USER

    project_context = ProjectContextStorage(
        policy=lambda slug: project_repository.project(slug).document_policy,
        authorize=authorize_fixture_project,
    )
    target = project_context.resolve(FIXTURE_PROJECT, "product", "source-policy.md")
    policy = promotion_decision(
        project=FIXTURE_PROJECT,
        task_id="9001",
        genre="product",
        path="source-policy.md",
        source_refs=[findings["ref"]],
        target=target,
    )
    ObjectDbKnowledgePromotionRepository(factory=runtime.relational).put(
        KnowledgePromotion(
            promotion_id=promotion_id,
            project=FIXTURE_PROJECT,
            task_id="9001",
            task_ref=f"kanban://{FIXTURE_PROJECT}/_work/9001",
            idempotency_key="system-e2e-source-policy-v1",
            genre="product",
            path="source-policy.md",
            title="系统 E2E：来源核验规则",
            draft_ref=draft["ref"],
            source_refs=(findings["ref"],),
            target_ref=target["ref"],
            target_location="desk",
            target=target,
            policy=policy,
            requested_by="system-e2e-agent",
            created_at=timestamp,
            updated_at=timestamp,
        )
    )

    # A deterministic, actionable Message is a prerequisite for the Inbox journey.
    message = canonical_message(
        {
            "source_event_key": "system-e2e-health-review",
            "recipient_ref": f"principal://{FIXTURE_USER}",
            "message_type": "operations.component.red",
            "summary": "系统 E2E：确认健康收据的异常状态",
            "instruction": "检查系统健康页面后完成本次判断。",
            "evidence_refs": ["operations://system-e2e/health"],
            "subject_refs": ["operations://system-e2e/health"],
            "occurred_at": timestamp,
        },
        producer_id="operations.health",
        now=timestamp,
    )
    ObjectDbMessageRepository(factory=runtime.relational).put(message)

    # The connector has already accepted this external event. The browser is
    # responsible for selecting it and explicitly handing it to the Officer.
    ObjectDbInformationRepository(factory=runtime.relational).put(canonical_event(
        {
            "source": "system-e2e-connector",
            "source_event_id": "external-review-request",
            "kind": "message",
            "priority": "p1",
            "thread_ref": "feishu://chat/oc_system_e2e/message/om_source_system_e2e",
            "payload": {"text": "系统 E2E：请 Officer 核验这条外部请求"},
        },
        now=timestamp,
    ))

    # Notebook is an external human-owned authority. Seed one pre-existing
    # source note so the Persona can prove index -> on-demand body -> reload.
    notebook = resolved / "notebook"
    (notebook / "e2e").mkdir(parents=True, exist_ok=True)
    (notebook / "e2e" / "founder-review-path.md").write_text(
        "# Founder Review Path\n\n只在 Cockpit Next 中复核自动 Journey 留下的可见业务结果。\n",
        encoding="utf-8",
    )
    from storage import FileStore
    FileStore(notebook).initialize()

    # A pending, concrete Team Draft is the review Journey's prerequisite.
    # The browser owns the consequential action: explicit confirmation and the
    # approve decision. Approval must stop at the PR/apply boundary.
    draft_repository = JsonDraftRepository(factory=runtime.relational)
    draft_rows = draft_repository.rows()
    draft_rows.extend(
        [
            {
                "draft_id": "trd_system_e2e_review",
                "kind": "role_candidate",
                "status": "pending",
                "title": "系统 E2E：补充发布审计职责",
                "reason": "验证创始人在 Cockpit Next 中审核真实 Team Draft 的闭环。",
                "effect": "批准后只允许进入 PR / apply，不直接修改 Team 声明。",
                "name": "release-auditor",
                "target_scope": "role",
                "body": "name: release-auditor\nmission: verify release evidence\n",
                "source": "team-construction:system-e2e",
                "created_by": "system-e2e-fixture",
                "project": FIXTURE_PROJECT,
                "created_at": timestamp,
                "decision": None,
            }
        ]
    )
    draft_repository.save(draft_rows)

    # The Agent/CLI half creates this short-lived PKCE request. The Journey
    # begins where the founder takes over in the browser; no verifier or final
    # machine credential is made available to the page.
    with account_store.transaction() as connection:
        AccountStore.sync_rows(
            connection,
            "oc_account_device",
            [
                {
                    "user_code": "TEST-2345",
                    "code_challenge": "A" * 43,
                    "authorization_code_hash": None,
                    "agent": "codex",
                    "machine_ref": "machine://system-e2e",
                    "machine_label": "System E2E workstation",
                    "project_hint": FIXTURE_PROJECT,
                    "created_at": timestamp,
                    "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                    "approved_by": None,
                    "approved_at": None,
                    "consumed_at": None,
                }
            ],
        )

    # Production activates Authorization in a reviewed maintenance window.
    # This disposable contract authority follows the same deterministic
    # plan/digest/apply path after all legacy Account and Project facts exist,
    # so browser login is validated against the real tenant policy boundary.
    from oc_app.bootstrap.authorization_cutover import execute_authorization_cutover
    plan = execute_authorization_cutover(
        "plan", database=None, tenant_id=FIXTURE_TENANT,
    )
    if plan.get("status") != "planned":
        raise RuntimeError("could not plan isolated authorization cutover")
    applied = execute_authorization_cutover(
        "apply",
        database=None,
        tenant_id=FIXTURE_TENANT,
        approved_digest=str(plan["approved_digest"]),
    )
    if applied.get("status") != "active":
        raise RuntimeError("could not activate isolated authorization authority")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    seed(args.root)
    print("isolated system fixture ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

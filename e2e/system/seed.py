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

from oc_app.modules.account.adapters import users
from oc_app.modules.founder_communication.adapters import ObjectDbFounderSignalRepository
from oc_app.modules.founder_communication.domain import canonical_signal
from oc_app.modules.information.adapters import ObjectDbInformationRepository
from oc_app.modules.information.domain import canonical_event
from oc_app.modules.memory.adapters import OpenVikingTaskContextStorage
from oc_app.modules.goal.adapters import ObjectDbGoalRepository
from oc_app.modules.goal.domain import Area, Goal
from oc_app.modules.project.adapters import ObjectDbKnowledgePromotionRepository
from oc_app.modules.project.adapters import ObjectDbProjectWorkspaceRepository
from oc_app.modules.project.adapters.objectdb_repository import ObjectDbProjectRepository
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.domain import KnowledgePromotion
from oc_app.modules.project.domain.entities import Project
from oc_app.modules.project.domain.workspace import ProjectWorkspace, WorkspaceInstance, workspace_ref
from oc_app.modules.project.policies.knowledge_promotion import promotion_decision
from oc_app.modules.team.adapters.filesystem import JsonDraftRepository
from oc_app.modules.team.adapters.learning_filesystem import LearningRepository
from hands.control.adapters import ObjectDbHandsRepository
from hands.control.domain import RuntimeHostLink


FIXTURE_USER = "e2e-owner"
FIXTURE_PASSWORD = "local-system-fixture-password"
FIXTURE_PROJECT = "system-e2e"


def seed(root: Path) -> None:
    resolved = root.resolve()
    os.environ["OC_PLATFORM_ROOT"] = os.fspath(resolved)
    os.environ["OC_STORAGE_ROOT"] = os.fspath(resolved)
    from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
    from oc_app.bootstrap.owner_import import initialize_empty
    from oc_app.modules.account.adapters.sql_store import AccountStore
    from storage import OpenVikingConfig, OpenVikingStore
    from storage.providers.openviking.operations import BASE_BRANCHES

    config = OpenVikingConfig.from_env()
    if os.environ.get("OC_DESK_OWNER") != FIXTURE_USER:
        raise ValueError("system E2E requires its explicit fixture Desk owner")
    store = OpenVikingStore(config)
    store.initialize()
    for branch in BASE_BRANCHES:
        store.mkdir(branch)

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

    account_store = AccountStore(factory=runtime.relational)
    result = account_store.adapter(users).ensure_owner(
        FIXTURE_USER,
        display_name="System E2E Owner",
        plain=FIXTURE_PASSWORD,
    )
    if result.get("ok") is not True:
        raise RuntimeError("could not seed isolated owner")

    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    goal_repository = ObjectDbGoalRepository(factory=runtime.relational)
    goal_repository.save_area(
        Area(
            slug="quality",
            title="质量与可靠性",
            why="让系统的关键业务路径持续可验证，并让失败保持可诊断。",
            budget=10,
            standard="关键 Journey 可重复运行且结果可由 Founder 复核。",
            status="active",
            objects=["Journey", "Evidence"],
            owner_ref=f"principal://{FIXTURE_USER}",
            revision=1,
            created_at=timestamp,
            updated_at=timestamp,
        ),
        expected_revision=None,
    )
    goal_repository.save_goal(
        Goal(
            slug="system-e2e-readiness",
            area="quality",
            title="端到端验证闭环",
            why="Cockpit Next 必须能像真人一样完成并复核关键业务路径。",
            horizon="2099-Q4",
            success=["自动 Journey 与 Founder review 都能得到可追溯证据。"],
            status="active",
            owner_ref=f"principal://{FIXTURE_USER}",
            revision=1,
            created_at=timestamp,
            updated_at=timestamp,
        ),
        expected_revision=None,
    )
    project_repository = ObjectDbProjectRepository(factory=runtime.relational)
    project_repository.put(
        Project(
            slug=FIXTURE_PROJECT,
            title="系统端到端验证",
            category="verification",
            area="quality",
            description="仅存在于本次隔离运行中的 Cockpit Next 系统测试项目。",
            members=[FIXTURE_USER],
            owner_ref=f"principal://{FIXTURE_USER}",
            revision=1,
            created_at=timestamp,
            updated_at=timestamp,
        ),
        expected_revision=None,
    )

    # Runtime configuration begins with facts that are normally produced by
    # `oc agent` plus the required Project Binding.  The completed Agent-side
    # creation already fixed this Workspace; the browser only configures the
    # default Runner and enables the automation policy.
    machine_ref = "machine://core-host"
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

    # Seed the Task-owned evidence and pending metadata that precede a Founder
    # knowledge decision. The browser performs the approval and then reads the
    # resulting durable Project document from its owner surface.
    task_storage = OpenVikingTaskContextStorage(store)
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

    # A deterministic, actionable FounderSignal is a prerequisite for the
    # personal triage Journey. The browser still performs the mark/restore
    # operations being tested; seed only supplies the upstream business fact.
    signal = canonical_signal(
        {
            "source_event_id": "system-e2e-health-review",
            "signal_type": "operations.component.red",
            "summary": "系统 E2E：确认健康收据的异常状态",
            "guide": "检查系统健康页面后完成本次判断。",
            "evidence_ref": {"label": "系统健康", "href": "/?v=onboarding&system=health"},
            "action_ref": {"label": "打开系统健康", "href": "/?v=onboarding&system=health"},
            "subject_refs": ["operations://system-e2e/health"],
            "occurred_at": timestamp,
        },
        producer_id="operations.health",
        now=timestamp,
    )
    ObjectDbFounderSignalRepository(factory=runtime.relational).put(signal)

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

    # One Session-grounded recommendation lets the browser exercise the
    # human judgement boundary that precedes capability construction.
    with LearningRepository(factory=runtime.relational).edit() as state:
        state["recommendations"].append(
            {
                "recommendation_id": "rec_system_e2e_research",
                "task_id": "learn_system_e2e",
                "batch_ids": ["batch_system_e2e"],
                "title": "系统 E2E：加强研究结论的来源核验",
                "rationale": "多次 Session 显示研究结论需要更明确的一手来源与失败关闭规则。",
                "target_ref": "role:researcher",
                "fingerprint": "system-e2e-research-source-grounding",
                "status": "pending",
                "evidence_refs": ["session://system-e2e/research-review"],
                "created_at": timestamp,
                "updated_at": timestamp,
            }
        )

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    seed(args.root)
    print("isolated system fixture ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

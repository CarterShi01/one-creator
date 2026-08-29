"""WorkExecution multi-Session ordering, persistence and CAS invariants."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from pydantic import ValidationError

from oc_app.modules.execution.adapters import ObjectDbExecutionOrchestrationRepository
from oc_app.modules.execution.application import ExecutionActor, ExecutionOrchestrationApplication
from oc_app.modules.execution.domain import ExecutionOrchestrationConflict
from hands.control.adapters import ObjectDbHandsRepository
from hands.control.domain import (
    ManagedSessionBinding, RuntimeSessionUsageView,
)


NOW = "2026-08-29T16:00:00Z"
PROJECT = "project://alpha"
WORKITEM = "workitem://alpha/wi-1"
CARD = "card://alpha/unit/7"
ROLES = {
    "developer": "agent://dev",
    "reviewer": "agent://reviewer",
    "fixer": "agent://fixer",
}


class Provider:
    name = "omnigent"

    def get_session_usage(self, ref: str) -> RuntimeSessionUsageView:
        index = int(ref.removeprefix("session_"))
        return RuntimeSessionUsageView(
            provider=self.name, session_ref=ref,
            input_tokens=index * 10, output_tokens=index,
            total_tokens=index * 11, cache_read_input_tokens=None,
            cache_creation_input_tokens=None,
            total_cost_usd=None if index == 3 else index / 10,
            reported_models=1, observed_at=NOW,
        )


def _workitem() -> dict:
    return {
        "ref": WORKITEM, "project_ref": PROJECT, "status": "active",
        "runtime": {"board_ref": "kanban://alpha/unit"},
        "execution_policy": {"allowed_role_refs": list(ROLES.values())},
    }


def _binding(index: int, kind: str) -> ManagedSessionBinding:
    return ManagedSessionBinding(
        binding_id="rtb_" + f"{index:032x}", owner_ref="principal://founder",
        provider_session_ref=f"session_{index}", origin="automated",
        project_ref=PROJECT, workitem_ref=WORKITEM, card_ref=CARD,
        role_ref=ROLES[kind], executor_kind="codex-native",
        idempotency_key=f"session:{index}", created_at=NOW,
    )


def _evidence(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-runtime-orchestration-") as directory:
        database = Path(directory) / "objects.sqlite3"
        repository = ObjectDbExecutionOrchestrationRepository(database)
        runtime_repository = ObjectDbHandsRepository(database)
        lookups: list[str] = []
        provider = Provider()
        app = ExecutionOrchestrationApplication(
            repository=repository,
            actor=lambda: ExecutionActor("founder", founder=True),
            clock=lambda: NOW,
            workitem_lookup=lambda ref: lookups.append(ref) or json.loads(json.dumps(_workitem())),
            binding_lookup=lambda owner, identity: (
                value.model_dump(mode="json")
                if (value := runtime_repository.binding(owner, identity)) else None
            ),
            session_usage=lambda ref: provider.get_session_usage(ref).as_dict(),
            usage_provider_name=lambda: provider.name,
        )
        created = app.create(
            project_ref=PROJECT, workitem_ref=WORKITEM, card_ref=CARD,
            developer_role_ref=ROLES["developer"],
            reviewer_role_ref=ROLES["reviewer"], fixer_role_ref=ROLES["fixer"],
            idempotency_key="flow:alpha:7", max_fixer_rounds=1,
        )
        flow = created["orchestration"]
        assert created["created"] is True and flow["state"] == "active"
        assert lookups == [WORKITEM] and flow["steps"] == []
        deduped = app.create(
            project_ref=PROJECT, workitem_ref=WORKITEM, card_ref=CARD,
            developer_role_ref=ROLES["developer"],
            reviewer_role_ref=ROLES["reviewer"], fixer_role_ref=ROLES["fixer"],
            idempotency_key="flow:alpha:7", max_fixer_rounds=1,
        )
        assert deduped["created"] is False
        assert lookups == [WORKITEM], "idempotent retry must not re-read mutable authority"

        for index, kind in enumerate(("developer", "reviewer", "fixer", "reviewer"), 1):
            runtime_repository.put_binding(_binding(index, kind))

        orchestration_id = flow["orchestration_id"]
        result = app.append_step(
            orchestration_id, expected_revision=1, step_key="developer-1",
            kind="developer", role_ref=ROLES["developer"],
            binding_id=_binding(1, "developer").binding_id, outcome="produced",
            evidence_sha256=_evidence("developer result"), attempt=1,
        )
        assert result["orchestration"]["revision"] == 2
        result = app.append_step(
            orchestration_id, expected_revision=2, step_key="reviewer-1",
            kind="reviewer", role_ref=ROLES["reviewer"],
            binding_id=_binding(2, "reviewer").binding_id,
            parent_step_key="developer-1", outcome="changes-requested",
            evidence_sha256=_evidence("review decision"), attempt=1,
        )
        result = app.append_step(
            orchestration_id, expected_revision=3, step_key="fixer-1",
            kind="fixer", role_ref=ROLES["fixer"],
            binding_id=_binding(3, "fixer").binding_id,
            parent_step_key="reviewer-1", outcome="produced",
            evidence_sha256=_evidence("fix result"), attempt=1,
        )
        result = app.append_step(
            orchestration_id, expected_revision=4, step_key="reviewer-2",
            kind="reviewer", role_ref=ROLES["reviewer"],
            binding_id=_binding(4, "reviewer").binding_id,
            parent_step_key="fixer-1", outcome="accepted",
            evidence_sha256=_evidence("accepted review"), attempt=2,
        )
        accepted = result["orchestration"]
        assert accepted["state"] == "review-accepted" and accepted["revision"] == 5
        assert "developer result" not in json.dumps(accepted)
        assert accepted.get("workitem_acceptance_ref") is None

        usage = app.usage(orchestration_id)
        assert usage["authority"] == "provider-live-read"
        assert usage["totals"] == {
            "input_tokens": 100, "output_tokens": 10, "total_tokens": 110,
            "cache_read_input_tokens": None,
            "cache_creation_input_tokens": None,
            "total_cost_usd": 0.7,
        }
        assert usage["coverage"] == {
            "sessions": 4, "priced_sessions": 3, "unpriced_sessions": 1,
            "token_reported_sessions": 4, "complete_pricing": False,
        }
        assert len(usage["data"]) == 4
        assert "total_cost_usd" not in json.dumps(app.get(orchestration_id)), (
            "live usage must not be copied into the OC ledger"
        )

        # Reviewer acceptance is intentionally not WorkItem acceptance.
        try:
            app.close(
                orchestration_id, expected_revision=5,
                outcome="workitem-accepted",
            )
        except ExecutionOrchestrationConflict:
            pass
        else:
            raise AssertionError("review acceptance must not complete the WorkItem")
        closed = app.close(
            orchestration_id, expected_revision=5,
            outcome="workitem-accepted",
            workitem_acceptance_ref="record://workitem-acceptance/alpha-7",
        )
        assert closed["state"] == "workitem-accepted" and closed["revision"] == 6
        replayed_close = app.close(
            orchestration_id, expected_revision=5,
            outcome="workitem-accepted",
            workitem_acceptance_ref="record://workitem-acceptance/alpha-7",
        )
        assert replayed_close == closed, "lost close response must converge without another CAS"
        released = app.close(
            orchestration_id, expected_revision=6, outcome="released",
        )
        assert released["relationship"] == "released"
        assert released["state"] == "workitem-accepted"
        assert released["workitem_acceptance_ref"] == "record://workitem-acceptance/alpha-7"
        assert app.close(
            orchestration_id, expected_revision=6, outcome="released",
        ) == released

        persisted = app.get(orchestration_id)
        assert persisted == released
        assert app.list(project_ref=PROJECT, workitem_ref=WORKITEM)["count"] == 0
        listing = app.list(
            project_ref=PROJECT, workitem_ref=WORKITEM, include_released=True,
        )
        assert listing["count"] == 1 and listing["data"][0]["orchestration_id"] == orchestration_id

        # Duplicate delivery is safe even if the caller holds an old revision.
        again = app.append_step(
            orchestration_id, expected_revision=1, step_key="reviewer-2",
            kind="reviewer", role_ref=ROLES["reviewer"],
            binding_id=_binding(4, "reviewer").binding_id,
            parent_step_key="fixer-1", outcome="accepted",
            evidence_sha256=_evidence("accepted review"), attempt=2,
        )
        assert again["deduped"] is True and again["orchestration"]["revision"] == 7

        # A separate flow proves graph validation rejects a reviewer before
        # produced developer evidence, and CAS preserves the untouched plan.
        second = app.create(
            project_ref=PROJECT, workitem_ref=WORKITEM, card_ref=CARD,
            developer_role_ref=ROLES["developer"],
            reviewer_role_ref=ROLES["reviewer"], fixer_role_ref=ROLES["fixer"],
            idempotency_key="flow:alpha:bad", max_fixer_rounds=0,
        )["orchestration"]
        try:
            app.append_step(
                second["orchestration_id"], expected_revision=1,
                step_key="reviewer-1", kind="reviewer",
                role_ref=ROLES["reviewer"],
                binding_id=_binding(2, "reviewer").binding_id,
                parent_step_key="missing", outcome="accepted",
                evidence_sha256=_evidence("invalid"), attempt=1,
            )
        except ValidationError:
            pass
        else:
            raise AssertionError("reviewer without produced parent must fail closed")
        assert app.get(second["orchestration_id"])["revision"] == 1

        try:
            app.append_step(
                second["orchestration_id"], expected_revision=99,
                step_key="developer-1", kind="developer",
                role_ref=ROLES["developer"],
                binding_id=_binding(1, "developer").binding_id,
                outcome="produced", evidence_sha256=_evidence("valid"), attempt=1,
            )
        except ExecutionOrchestrationConflict:
            pass
        else:
            raise AssertionError("stale orchestration revision must fail closed")


if __name__ == "__main__":
    check()
    print("WorkExecution orchestration: ordering, digest ledger, CAS and independent acceptance pass")

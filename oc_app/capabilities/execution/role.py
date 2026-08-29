"""Stable WorkExecution namespace composed from Execution and WorkPlan capabilities."""

from contexture import Role

from oc_app.capabilities.work_plan import (
    BoardSummary, CardContext, CardSubgraph, CommitPlan,
    ProjectBoardSummary, ReassignCard,
)

from .tools import (
    AppendOrchestrationStep, BlockCard, CancelCard, CheckRun,
    CloseOrchestration, CompleteCard, ControlBlockCard, ControlCompleteCard,
    CreateOrchestration, NextWork, ObserveCard, OrchestrationGet,
    OrchestrationUsage, Orchestrations, ParsePending, PendingWork, RenewRun,
    ReportWork, RespondWork, UnblockCard, WorkChanges,
)


class WorkExecutionRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work-execution",
            description="Own execution attempts, leases, HITL, recovery and events over a WorkPlan Card DAG.",
            instructions=(
                "WorkItem owns the outcome; WorkPlan owns Card and DAG facts; Execution owns "
                "attempts, leases, HITL and transition orchestration. Runner and Cockpit are clients."
            ),
            tools=[
                ParsePending(), ObserveCard(), CardContext(), BoardSummary(), ProjectBoardSummary(),
                CheckRun(), RenewRun(), CompleteCard(), BlockCard(), ControlCompleteCard(),
                ControlBlockCard(), CancelCard(), UnblockCard(), ReassignCard(), CardSubgraph(),
                CommitPlan(), NextWork(), PendingWork(), RespondWork(), WorkChanges(), ReportWork(),
                CreateOrchestration(), OrchestrationGet(), OrchestrationUsage(),
                Orchestrations(), AppendOrchestrationStep(), CloseOrchestration(),
            ],
        )


__all__ = ["WorkExecutionRole"]

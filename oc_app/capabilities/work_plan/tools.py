"""Contexture Tool declarations for WorkPlan-owned operations."""

from contexture import Tool


class CardContext(Tool):
    def __init__(self) -> None:
        super().__init__(name="card-context", description="Read the worker-facing context projection for one scoped Card.", read_only=True)

    async def invoke(self, card_id: str, board: str, session: bool = False,
                     receiver: str = "assistant", budget: int = 12) -> dict:
        del session, receiver, budget
        return self.channels.work_plan_api.card_context(card_id, board)


class BoardSummary(Tool):
    def __init__(self) -> None:
        super().__init__(name="board-summary", description="Read scoped Card summaries for one bound WorkItem board.", read_only=True)

    async def invoke(self, board: str, *, status: str | None = None, limit: int = 200) -> dict:
        return self.channels.work_plan_api.board_summary(board, status=status, limit=limit)


class ProjectBoardSummary(Tool):
    def __init__(self) -> None:
        super().__init__(name="project-board-summary", description="Read Card summaries across visible boards in one Project.", read_only=True)

    async def invoke(self, project: str, *, limit_per_board: int = 200) -> dict:
        return self.channels.work_plan_api.project_board_summary(project, limit_per_board=limit_per_board)


class ReassignCard(Tool):
    def __init__(self) -> None:
        super().__init__(name="reassign-card", description="Change the assigned Role on one scoped Card.")

    async def invoke(self, card_id: str, assignee: str, board: str) -> dict:
        return self.channels.work_plan_api.reassign_card(card_id, assignee, board)


class CardSubgraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="card-subgraph", description="Read the bounded Card dependency subgraph rooted at one scoped Card.", read_only=True)

    async def invoke(self, card_id: str, board: str, limit: int = 1000) -> dict:
        return self.channels.work_plan_api.card_subgraph(card_id, board, limit)


class CommitPlan(Tool):
    def __init__(self) -> None:
        super().__init__(name="commit-plan", description="Write or extend the validated Card DAG for one active WorkItem.")

    async def invoke(self, workitem_ref: str, subtasks: list[dict], planner_ref: str | None = None,
                     workflow_ref: str | None = None) -> dict:
        return self.channels.work_plan_api.commit_plan(
            workitem_ref, subtasks, planner_ref=planner_ref, workflow_ref=workflow_ref
        )


__all__ = [
    "BoardSummary", "CardContext", "CardSubgraph", "CommitPlan",
    "ProjectBoardSummary", "ReassignCard",
]

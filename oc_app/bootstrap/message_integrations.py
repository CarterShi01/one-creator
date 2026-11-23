"""Composition adapters from source-domain events into Message commands.

Source applications own their event ports and remain independent of Automation.
This composition-layer adapter binds the Project knowledge event shape to a
producer-scoped MessageSink without creating a Project -> Automation module edge.
The deployment-bound recipient lives with the Inbox
(``automation.inbox.adapters.recipient``).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..modules.automation.api import MessageSink
from ..kernel.references import task_ref


@dataclass(frozen=True, slots=True)
class ProjectKnowledgeMessageProjection:
    sink: MessageSink

    def pending(self, promotion: dict) -> dict:
        project = str(promotion["project"])
        promotion_id = str(promotion["promotion_id"])
        task_id = str(promotion["task_id"])
        return self.sink.publish(
            source_event_key=f"pending:{promotion_id}",
            message_type="project.knowledge-promotion.pending",
            summary=f"{project} 有一条 Task 知识等待确认",
            instruction="核对来源与长期价值后，批准写入项目文档或拒绝。",
            evidence_refs=(f"project-knowledge://{promotion_id}",),
            subject_refs=(
                f"project://{project}", task_ref(task_id),
                f"project-knowledge://{promotion_id}",
            ),
            occurred_at=str(promotion["created_at"]),
        )

    def resolve(self, promotion: dict) -> dict:
        return self.sink.resolve(
            source_event_key=f"pending:{promotion['promotion_id']}",
            resolved_at=str(promotion["updated_at"]),
        )


__all__ = ["ProjectKnowledgeMessageProjection"]

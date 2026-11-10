"""Composition adapters from source-domain events into Message commands.

Source applications own their event ports and remain independent of Message.
This composition-layer adapter binds the Project knowledge event shape to a
producer-scoped MessageSink without creating a Project -> Message module edge.
"""

from __future__ import annotations

from dataclasses import dataclass
import os

from ..modules.message.api import MessageSink
from ..kernel.references import task_ref
from ..modules.message.domain.model import principal_ref


def configured_message_recipient_ref() -> str:
    """Return the deployment-bound recipient for deterministic producers.

    Account roles do not imply an inbox routing policy: a deployment may have
    several active owners.  The composition root therefore requires one
    explicit principal ref instead of guessing from role or login activity.
    MessageApplication still verifies that the selected principal is active at
    command time.
    """

    value = os.environ.get("OC_MESSAGE_RECIPIENT_REF", "").strip()
    try:
        return principal_ref(value)
    except ValueError:
        raise RuntimeError(
            "OC_MESSAGE_RECIPIENT_REF must be an explicit principal:// reference"
        ) from None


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


__all__ = ["ProjectKnowledgeMessageProjection", "configured_message_recipient_ref"]

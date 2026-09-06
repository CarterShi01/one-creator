"""Founder Communication projection for Project-owned promotion decisions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlencode


class FounderSignalSink(Protocol):
    """Narrow integration port consumed by the Project projection."""

    def publish(self, *, source_event_id: str, signal_type: str, summary: str,
                evidence_ref: dict, occurred_at: str, action_ref: dict | None = None,
                guide: str = "", subject_refs: tuple[str, ...] = ()) -> dict: ...
    def resolve(self, *, source_event_id: str, resolved_at: str = "") -> dict: ...


def _href(project: str, promotion_id: str) -> str:
    return "/?" + urlencode({
        "v": "map", "kind": "projects", "obj": f"project:{project}",
        "ptab": "knowledge", "promotion": promotion_id,
    })


@dataclass(frozen=True, slots=True)
class ProjectKnowledgeFounderSignals:
    sink: FounderSignalSink

    def pending(self, promotion: dict) -> dict:
        project = str(promotion["project"])
        promotion_id = str(promotion["promotion_id"])
        task_id = str(promotion["task_id"])
        href = _href(project, promotion_id)
        return self.sink.publish(
            source_event_id=f"pending:{promotion_id}",
            signal_type="project.knowledge-promotion.pending",
            summary=f"{project} 有一条 Task 知识等待确认",
            guide="核对来源与长期价值后，批准写入项目文档或拒绝。",
            evidence_ref={"label": f"Task #{task_id} 的候选", "href": href},
            action_ref={"label": "审核知识提升", "href": href},
            subject_refs=(
                f"project://{project}", f"kanban://{project}/_work/{task_id}",
                f"project-knowledge://{promotion_id}",
            ),
            occurred_at=str(promotion["created_at"]),
        )

    def resolve(self, promotion: dict) -> dict:
        return self.sink.resolve(
            source_event_id=f"pending:{promotion['promotion_id']}",
            resolved_at=str(promotion["updated_at"]),
        )


__all__ = ["ProjectKnowledgeFounderSignals"]

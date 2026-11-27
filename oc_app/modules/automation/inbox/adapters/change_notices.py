"""Tell a person that one of their Agents changed something of theirs.

A committed write already publishes a resource change so open pages refresh.
That signal has no memory: a person who was not looking never learns of it.
This adapter turns the same signal into one durable, low-priority
Message per changed thing, addressed to the person whose Agent made the write.
It stays open until they look, so a run of edits is one dot, not a hundred.

Only writes through an Agent connection count. What a person does in the
client themself is not news to them.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from contexture import current_principal

from oc_app.platform.operation_context import current_operation

from ..application import MessageApplication

_AGENT_CREDENTIALS = frozenset({"hand", "oauth_mcp"})
_PRODUCERS = {"project": "project.changes", "team": "team.changes", "work": "work.changes",
              "agent": "agent.changes"}
#: What an Agent did to its own record, by the change's ``event``.
_AGENT_EVENTS = {"session-archived": "Agent 归档了一段会话", "self-description": "Agent 更新了自述"}
#: Everything in the Team area shares one dot; its ids are drafts and runs.
TEAM_SUBJECT = "oc-app://team"
#: Second subject of a Team change that touched one member (a decided draft).
TEAM_MEMBER_PREFIX = "oc-app://team/member/"


def _subject(resource: str, identity: str, scope: object) -> tuple[str, str] | None:
    if resource == "project" and identity.startswith("project://"):
        slug = identity.removeprefix("project://").split("/", 1)[0]
        return (f"project://{slug}", f"项目「{slug}」里有 Agent 做的改动") if slug else None
    if resource == "team":
        profile = scope.get("profile") if isinstance(scope, Mapping) else None
        if profile:
            return TEAM_SUBJECT, f"团队成员「{profile}」有 Agent 做的改动"
        return TEAM_SUBJECT, "团队里有 Agent 做的改动"
    if resource == "agent" and identity.startswith("agent://"):
        # Only an archived session or a new self-description is news; a run's
        # own progress (event "session") only refreshes the open page.
        event = scope.get("event") if isinstance(scope, Mapping) else None
        summary = _AGENT_EVENTS.get(str(event))
        return (identity, summary) if summary else None
    if resource == "work" and identity.isdigit():
        # Only a Task's own content. Lease heartbeats and progress are not news.
        if not isinstance(scope, Mapping) or scope.get("origin") != "task":
            return None
        return f"work://task/{identity}", f"任务 #{identity} 有 Agent 做的改动"
    return None


def _operation_subjects(paths: tuple[str, ...]) -> tuple[str, tuple[str, ...]] | None:
    refs: list[str] = []
    primary = ""
    for path in paths:
        parts = path.split("/")
        if parts[0] == "projects" and len(parts) > 1:
            resource, ref = "project", f"project://{parts[1]}"
        elif parts[0] == "team":
            resource, ref = "team", TEAM_SUBJECT
        elif parts[0] == "work" and len(parts) > 1 and parts[1].isdigit():
            resource, ref = "work", f"work://task/{parts[1]}"
        elif parts == ["work"]:
            resource, ref = "work", "oc-app://work"
        elif parts[0] == "agents" and len(parts) > 1:
            resource, ref = "agent", f"agent://{parts[1]}"
        else:
            continue
        primary = primary or resource
        if ref not in refs:
            refs.append(ref)
    return (primary, tuple(refs)) if primary else None


@dataclass(frozen=True, slots=True)
class AgentChangeNotices:
    messages: MessageApplication
    clock: Callable[[], str]

    def __call__(self, change) -> None:
        producer = _PRODUCERS.get(change.resource)
        if producer is None:
            return
        principal = current_principal()
        if principal is None or not principal.subject:
            return
        if str(principal.claims.get("credential_kind") or "") not in _AGENT_CREDENTIALS:
            return
        found = _subject(change.resource, change.resource_id, change.scope)
        if found is None:
            return
        operation = current_operation()
        if operation is not None and getattr(change, "operation_id", None) == operation.operation_id:
            grouped = _operation_subjects(operation.scope)
            if grouped is not None:
                # Stable fields and event key make retries, later writes and
                # writes after acknowledgment one durable notice per intent.
                resource, refs = grouped
                self.messages.publish(
                    _PRODUCERS[resource], source_event_key=f"operation:{operation.operation_id}",
                    recipient_ref=f"principal://{principal.subject}",
                    message_type=f"{resource}.change", summary="Agent 有一项改动记录",
                    instruction="", subject_refs=(refs[0], f"oc-app://change-operation/{operation.operation_id}"),
                    occurred_at=operation.started_at,
                )
                return
        subject, summary = found
        message_type = f"{change.resource}.change"
        if self.messages.open_for(producer, message_type, subject):
            return
        now = self.clock()
        profile = change.scope.get("profile") if (
            change.resource == "team" and isinstance(change.scope, Mapping)) else None
        # A decided draft also names its member, so the page can group it there.
        refs = (subject, f"{TEAM_MEMBER_PREFIX}{profile}") if profile else (subject,)
        self.messages.publish(
            producer, source_event_key=f"change:{subject}:{now}:{secrets.token_hex(4)}",
            recipient_ref=f"principal://{principal.subject}", message_type=message_type,
            summary=summary, instruction="", subject_refs=refs, occurred_at=now,
        )


__all__ = ["AgentChangeNotices", "TEAM_MEMBER_PREFIX", "TEAM_SUBJECT"]

#!/usr/bin/env python3
"""An Agent's write leaves one durable notice per changed thing, for its owner only."""

from pathlib import Path
from tempfile import TemporaryDirectory

from contexture import Principal
from contexture.core.principal import bound

from oc_app.modules.automation.inbox.adapters.change_notices import TEAM_SUBJECT, AgentChangeNotices
from oc_app.modules.automation.inbox import MessageActor, MessageApplication, ObjectDbMessageRepository
from oc_app.platform.resource_changes import ChangePublisher


def main() -> None:
    with TemporaryDirectory(prefix="oc-change-notices-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        publisher = ChangePublisher()
        messages = MessageApplication(
            ObjectDbMessageRepository(path), actor=lambda: MessageActor("carter"),
            clock=lambda: "2026-11-13T10:00:00Z", principal_exists=lambda ref: True,
            changes=publisher,
        )
        publisher.observe(AgentChangeNotices(messages, lambda: "2026-11-13T10:00:00Z"))

        def open_notices():
            return [row["message"] for row in messages.list_messages()["messages"]]

        agent = Principal(subject="carter", client_id="oc-hand-claude",
                          claims={"credential_kind": "hand"})
        person = Principal(subject="carter", claims={"credential_kind": "account_session"})

        # Nobody is calling (a background sweep), or the person edits themself: no notice.
        publisher.publish("project", "project://site")
        with bound(person):
            publisher.publish("project", "project://site")
        assert open_notices() == []

        with bound(agent):
            publisher.publish("project", "project://site")
            publisher.publish("project", "project://site/resources/a.md")  # same project
            publisher.publish("team", "draft_1")
            publisher.publish("team", "team://operations")
            publisher.publish("work", "7")                                 # a lease heartbeat
            publisher.publish("work", "7", scope={"origin": "task"})
            publisher.publish("work", "project://site")                    # a board refresh
            publisher.publish("space", "projects/site/a.md")
        notices = open_notices()
        assert sorted((row["message_type"], row["subject_refs"][0]) for row in notices) == [
            ("project.change", "project://site"), ("team.change", TEAM_SUBJECT),
            ("work.change", "work://task/7"),
        ]
        assert {row["recipient_ref"] for row in notices} == {"principal://carter"}
        assert all(row["kind"] == "update" and row["priority"] == "low" for row in notices)

        # Once the person has looked, the next change is news again.
        project = next(row for row in notices if row["message_type"] == "project.change")
        messages.acknowledge(project["ref"], 0, "seen-1")
        with bound(agent):
            publisher.publish("project", "project://site")
        assert sum(row["message_type"] == "project.change" for row in open_notices()) == 1

        # An Agent's run progress only refreshes pages; its archived session is news.
        with bound(agent):
            publisher.publish("agent", "agent://connection-x", scope={"event": "session"})
        assert not any(row["message_type"] == "agent.change" for row in open_notices())
        with bound(agent):
            publisher.publish("agent", "agent://connection-x", scope={"event": "session-archived"})
        assert any(row["message_type"] == "agent.change" for row in open_notices())

        # A decided Team draft names its member as a second subject (R1-S6-3).
        team = next(row for row in open_notices() if row["message_type"] == "team.change")
        messages.acknowledge(team["ref"], 0, "seen-team")
        with bound(agent):
            publisher.publish("team", "draft_2", scope={"profile": "dev"})
        team = next(row for row in open_notices() if row["message_type"] == "team.change")
        assert team["subject_refs"] == [TEAM_SUBJECT, "oc-app://team/member/dev"], team
        assert "「dev」" in team["summary"]

        # A failing observer never fails the write it watched.
        publisher.observe(lambda change: 1 / 0)
        with bound(agent):
            publisher.publish("project", "project://other")
        publisher.close()
    print("Change notice checks: PASS")


if __name__ == "__main__":
    main()

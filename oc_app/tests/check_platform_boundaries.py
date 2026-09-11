"""Executable contracts for invocation policy and reliable messaging."""

from __future__ import annotations

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from oc_app.platform.invocation import ApprovalMode, CapabilityPolicyRegistry
from oc_app.platform.messaging import OutboxMessage, OutboxWorker, SqliteMessageStore


class Dispatcher:
    def __init__(self) -> None:
        self.fail = True
        self.seen: list[str] = []

    async def publish(self, *, message_id: str, topic: str, payload) -> None:
        if self.fail:
            self.fail = False
            raise RuntimeError("temporary")
        self.seen.append(f"{message_id}:{topic}:{payload['revision']}")


def check_policy() -> None:
    tools = {"goal/get-goal": True, "goal/upsert-goal": False}
    registry = CapabilityPolicyRegistry.from_tool_inventory(tools)
    registry.assert_complete(tools)
    assert registry.resolve("goal/get-goal").approval is ApprovalMode.NONE
    command = registry.resolve("goal/upsert-goal")
    assert command.approval is ApprovalMode.CAPABILITY_POLICY
    assert command.requires_idempotency
    try:
        registry.resolve("goal/unknown")
    except KeyError:
        pass
    else:
        raise AssertionError("unknown Tool policy must fail closed")


async def check_messaging() -> None:
    with TemporaryDirectory() as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "messages.db").initialize()
        store = SqliteMessageStore(Path(directory) / "messages.db")
        message = OutboxMessage(
            message_id="goal:42:created",
            topic="goal.created",
            payload={"goal_id": "42", "revision": 1},
            created_at="2026-08-25T00:00:00Z",
        )
        assert store.append(message)
        assert not store.append(message)
        try:
            store.append(
                OutboxMessage(
                    message_id=message.message_id,
                    topic=message.topic,
                    payload={"revision": 2},
                    created_at=message.created_at,
                )
            )
        except ValueError:
            pass
        else:
            raise AssertionError("outbox idempotency conflict must fail")

        dispatcher = Dispatcher()
        worker = OutboxWorker(worker_id="test-worker", store=store, dispatcher=dispatcher)
        assert await worker.run_once() == (0, 1)
        assert await worker.run_once() == (1, 0)
        assert dispatcher.seen == ["goal:42:created:goal.created:1"]
        assert not store.claim(worker_id="another", limit=10)

        assert store.record(consumer="projection", message_id=message.message_id, payload_hash="a")
        assert not store.record(consumer="projection", message_id=message.message_id, payload_hash="a")
        try:
            store.record(consumer="projection", message_id=message.message_id, payload_hash="b")
        except ValueError:
            pass
        else:
            raise AssertionError("inbox idempotency conflict must fail")


def main() -> int:
    check_policy()
    asyncio.run(check_messaging())
    print("oc_app platform: policy coverage and Outbox/Inbox fencing pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

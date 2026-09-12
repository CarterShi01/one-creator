#!/usr/bin/env python3
"""Focused checks for the Officer-owned Information pipeline."""

from pathlib import Path
from tempfile import TemporaryDirectory

from oc_app.modules.information.application import ContentOutgressApplication
from oc_app.modules.information.adapters import InformationConnectionCatalog, LazySqliteOutboxStore
from oc_app.platform.messaging import OutboxMessage
from oc_app.modules.information.adapters import ObjectDbInformationRepository
from oc_app.modules.information.api import InformationActor
from oc_app.modules.information.application import InformationApplication
from oc_app.platform.messaging import SqliteMessageStore
from oc_app.modules.information.adapters.outbox import SqliteInformationUnitOfWork


class FakeIngress:
    def enrich(self, item: dict) -> dict:
        return {"source_text": str(item.get("text") or ""), "source_kind": "text"}


class FakeProcessor:
    def descriptor(self) -> dict:
        return {"status": "configured", "detail": "fixture", "instance_id": "information", "role": "info-interaction-officer"}

    def start_event(self, event: dict) -> dict:
        return {"run_id": "run_" + "a" * 32, "information_event_id": event["event_id"]}

    def identity(self) -> dict:
        return {
            "instance_id": "information",
            "tool_plane": {"oc-app": {"status": "ready"}, "web": {"status": "ready"}},
        }


def main() -> None:
    ticks = iter(f"2026-09-06T01:00:{second:02d}Z" for second in range(30))
    clock = lambda: next(ticks)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        lazy_path = Path(directory) / "lazy.db"
        lazy = LazySqliteOutboxStore(lazy_path)
        assert not lazy_path.exists()
        from storage.api import SqlStorageError
        try:
            lazy.append(OutboxMessage("uninitialized", "test", {}, "now"))
        except SqlStorageError:
            pass
        else:
            raise AssertionError("lazy adapter must not initialize a missing DB")
        assert not lazy_path.exists()
        storage_runtime(lazy_path).initialize()
        lazy.append(OutboxMessage("lazy_1", "information.delivery.test", {"ok": True}, clock()))
        assert lazy_path.exists()
        app = InformationApplication(
            repository=ObjectDbInformationRepository(path),
            ingress=FakeIngress(),
            outgress=ContentOutgressApplication(SqliteMessageStore(path), clock=clock),
            actor=lambda: InformationActor("founder", frozenset({"information.manage"})),
            clock=clock,
            processor=FakeProcessor(),
            catalog=InformationConnectionCatalog(),
            uow=lambda: SqliteInformationUnitOfWork(storage_runtime(path).relational, clock=clock),
        )
        topology = app.connections()
        assert topology["schema"] == "oc.information-connections/1"
        assert topology["processor"]["runtime_state"] == "connected"
        assert {row["id"] for row in topology["capabilities"]} == {
            "transport-intake", "officer-triage", "content-enrichment",
            "cross-domain-action", "reliable-delivery",
        }
        connections = {row["id"]: row for row in topology["connections"]}
        assert connections["oc-app"]["state"] == "connected"
        assert connections["lark-ingress"]["state"] == "declared"
        assert set(connections) == {
            "lark-ingress", "feed-ingress", "oc-app", "web", "lark-outgress",
        }
        first = app.ingest(source="lark", source_event_id="om_1", payload={"text": "需要回复"})
        duplicate = app.ingest(source="lark", source_event_id="om_1", payload={"text": "需要回复"})
        assert first["created"] is True and duplicate["created"] is False
        event_id = first["event"]["event_id"]
        assert app.process(event_id)["run"]["information_event_id"] == event_id
        assert app.enrich(event_id)["event"]["stage"] == "enriched"
        assert app.record_triage(event_id=event_id, decision="reply", priority="p1")["event"]["stage"] == "triaged"
        delivered = app.queue_delivery(
            event_id=event_id, channel="lark", target="ou_1", body="已经处理",
        )
        assert delivered["event"]["stage"] == "actioned"
        queued = SqliteMessageStore(path).claim(worker_id="information-test", limit=10)
        assert len(queued) == 1
        assert queued[0].topic == "information.delivery.lark"
        assert queued[0].payload["decided_by"] == "info-interaction-officer"
        receipt = app.record_delivery(
            event_id=event_id, delivery_id=delivered["delivery"]["delivery_id"],
            outcome="delivered", receipt_ref="lark-message://om_reply",
        )
        assert receipt["event"]["stage"] == "delivered"
        overview = app.overview()
        assert overview["provider"] == "information-hermes"
        assert overview["counts"]["delivered"] == 1

        second = app.ingest(source="rss", source_event_id="item_2", payload={"title": "只归档"})
        archived = app.record_triage(event_id=second["event"]["event_id"], decision="archive")
        assert archived["event"]["stage"] == "archived"
        try:
            app.queue_delivery(event_id=archived["event"]["event_id"], channel="rss", target="x", body="x")
        except ValueError as error:
            assert "Officer-triaged reply" in str(error)
        else:
            raise AssertionError("archive decision entered the Information Outbox")
    print("information checks: PASS")


if __name__ == "__main__":
    main()

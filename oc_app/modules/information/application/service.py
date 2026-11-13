"""Information use cases governed by InfoInteractionOfficer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from oc_app.kernel.permissions import require_permission
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..api import InformationActor
from ..domain import STAGES, canonical_event, transition
from .ports import InformationRepository, InformationUnitOfWork


@dataclass(slots=True)
class InformationApplication:
    repository: InformationRepository
    ingress: object
    outgress: object
    actor: Callable[[], InformationActor]
    clock: Callable[[], str]
    processor: object | None = None
    catalog: object | None = None
    uow: Callable[[], InformationUnitOfWork] | None = None
    authorize: Callable[[str], None] | None = None
    changes: ChangePublisher | None = None

    def _changed(self, event: dict) -> None:
        identity = str(event["event_id"])
        emit_change(self.changes, "information", identity, scope={
            "read_path": "/v1/information/event", "query": {"event_id": identity},
        })

    def _save(self, event: dict, *, expected_updated_at: str) -> dict:
        saved = self.repository.save(event, expected_updated_at=expected_updated_at)
        self._changed(saved)
        return saved

    def _authorize(self, action: str) -> None:
        if self.authorize is not None:
            self.authorize(action)

    def _manage(self) -> None:
        self._authorize("update")
        require_permission(self.actor().permissions, "information.manage")

    def _event(self, event_id: str) -> dict:
        event = self.repository.get(str(event_id or "").strip())
        if event is None:
            raise KeyError(f"information event not found: {event_id}")
        return event

    def overview(self, status: str = "", limit: int = 100) -> dict:
        self._authorize("read")
        stage = str(status or "").strip().lower()
        if stage and stage not in STAGES:
            raise ValueError("unknown information stage")
        counts = self.repository.counts()
        processor = self.processor.descriptor() if self.processor is not None else {
            "status": "unavailable", "detail": "External Information processor is not connected",
            "instance_id": "information", "role": "info-interaction-officer",
        }
        return {
            "ok": True,
            "schema": "oc.information-overview/1",
            "observed_at": self.clock(),
            "owner": "information",
            "provider": "external-agent",
            "officer": "info-interaction-officer",
            "stages": list(STAGES),
            "counts": {name: counts.get(name, 0) for name in STAGES},
            "events": self.repository.list(stage, limit),
            "processor": processor,
            "source": {"ok": True, "state": "ready"},
        }

    def get_event(self, event_id: str) -> dict:
        self._authorize("read")
        return {"ok": True, "event": self._event(event_id)}

    def connections(self) -> dict:
        self._authorize("read")
        descriptor = self.processor.descriptor() if self.processor is not None else {
            "status": "unavailable", "detail": "External Information processor is not connected",
            "instance_id": "information", "role": "info-interaction-officer",
        }
        identity: dict = {}
        identity_error = ""
        if self.processor is not None and descriptor.get("status") == "configured":
            try:
                identity = self.processor.identity()
            except Exception as error:
                identity_error = type(error).__name__
        topology = self.catalog.snapshot(identity) if self.catalog is not None else {
            "capabilities": [], "connections": [],
        }
        return {
            "ok": True,
            "schema": "oc.information-connections/1",
            "observed_at": self.clock(),
            "owner": "information",
            "provider": "external-agent",
            "officer": "info-interaction-officer",
            "processor": {
                **descriptor,
                "runtime_state": "connected" if identity else "unavailable",
                **({"runtime_error": identity_error} if identity_error else {}),
            },
            **topology,
        }

    def ingest(self, **command: object) -> dict:
        self._manage()
        event = canonical_event(dict(command), now=self.clock())
        result = self.repository.put(event)
        if result["created"]:
            self._changed(result["event"])
        return {
            "ok": True,
            "created": result["created"],
            "event": result["event"],
            "ref": f"information://event/{event['event_id']}",
        }

    def process(self, event_id: str) -> dict:
        self._manage()
        event = self._event(event_id)
        if event["stage"] in {"delivered", "archived"}:
            raise ValueError("completed Information events cannot start another Officer run")
        if self.processor is None:
            raise RuntimeError("external Information processor is not connected")
        run = self.processor.start_event(event)
        return {"ok": True, "event_id": event["event_id"], "run": run}

    def enrich(self, event_id: str) -> dict:
        self._manage()
        event = self._event(event_id)
        enriched = self.ingress.enrich(event["payload"])
        updated = transition(
            event, "enriched", now=self.clock(), facts={"enrichment": enriched},
        )
        return {"ok": True, "event": self._save(
            updated, expected_updated_at=event["updated_at"],
        )}

    def record_triage(self, **command: object) -> dict:
        self._manage()
        event = self._event(str(command.get("event_id") or ""))
        decision = str(command.get("decision") or "").strip().lower()
        if decision not in {"reply", "route", "digest", "archive", "discard"}:
            raise ValueError("decision must be reply, route, digest, archive or discard")
        priority = str(command.get("priority") or event["priority"]).strip().lower()
        if priority not in {"p0", "p1", "p2", "p3"}:
            raise ValueError("priority must be p0, p1, p2 or p3")
        target = "archived" if decision in {"archive", "discard"} else "triaged"
        facts = {
            "priority": priority,
            "triage": {
                "decision": decision,
                "summary": str(command.get("summary") or "").strip(),
                "action_ref": str(command.get("action_ref") or "").strip(),
                "decided_by": "info-interaction-officer",
            },
        }
        updated = transition(event, target, now=self.clock(), facts=facts)
        return {"ok": True, "event": self._save(
            updated, expected_updated_at=event["updated_at"],
        )}

    def queue_delivery(self, **command: object) -> dict:
        self._manage()
        if self.uow is None:
            raise RuntimeError("Information delivery requires an atomic unit of work")
        with self.uow() as unit:
            event_id = str(command.get("event_id") or "").strip()
            event = unit.repository.get(event_id)
            if event is None:
                raise KeyError(f"information event not found: {event_id}")
            if event["stage"] != "triaged" or event.get("triage", {}).get("decision") != "reply":
                raise ValueError("only an Officer-triaged reply may enter the Information Outbox")
            delivery = unit.outgress.queue(
                event_id=event["event_id"],
                channel=str(command.get("channel") or event["source"]),
                target=str(command.get("target") or ""),
                body=str(command.get("body") or ""),
                thread_ref=str(command.get("thread_ref") or event.get("thread_ref") or ""),
                delivery_id=str(command.get("delivery_id") or ""),
            )
            updated = transition(event, "actioned", now=self.clock(), facts={"delivery": delivery})
            saved = unit.repository.save(updated, expected_updated_at=event["updated_at"])
            unit.commit()
        self._changed(saved)
        return {"ok": True, "delivery": delivery, "event": saved}

    def record_delivery(self, **command: object) -> dict:
        self._manage()
        event = self._event(str(command.get("event_id") or ""))
        delivery_id = str(command.get("delivery_id") or "").strip()
        if event["stage"] != "actioned" or event.get("delivery", {}).get("delivery_id") != delivery_id:
            raise ValueError("delivery receipt does not match the actioned Information event")
        outcome = str(command.get("outcome") or "").strip().lower()
        if outcome not in {"delivered", "failed"}:
            raise ValueError("delivery outcome must be delivered or failed")
        delivery = {
            **event["delivery"],
            "state": outcome,
            "receipt_ref": str(command.get("receipt_ref") or "").strip(),
            "error": str(command.get("error") or "").strip()[:2000],
        }
        updated = transition(event, outcome, now=self.clock(), facts={"delivery": delivery})
        return {"ok": True, "event": self._save(
            updated, expected_updated_at=event["updated_at"],
        )}


__all__ = ["InformationApplication"]

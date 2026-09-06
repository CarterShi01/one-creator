"""Host-watchdog condition reporting without copying diagnostic prose."""

from __future__ import annotations

from dataclasses import dataclass

from oc_app.modules.founder_communication.application import FounderSignalSink


_SUBJECT = "operations://learning-observability"


@dataclass(frozen=True, slots=True)
class LearningObservabilityFounderSignals:
    sink: FounderSignalSink

    def reconcile(self, *, stale: bool, observed_at: str) -> dict:
        rows = self.sink.open_for(
            signal_type="operations.learning_observability.stale", subject_ref=_SUBJECT,
        )
        if stale:
            if rows:
                return {"published": 0, "resolved": 0}
            value = self.sink.publish(
                source_event_id=f"learning-stale:{observed_at}",
                signal_type="operations.learning_observability.stale",
                summary="学习可观测性回执已陈旧或从未产生",
                guide="检查 Storage 备份与 usage sweep 的独立宿主定时任务，恢复后本条自动解决。",
                evidence_ref={"label": "learning heartbeat",
                              "href": "repo://one-creator/storage/storage-ops/learning_heartbeat.sh"},
                action_ref={"label": "查看 watchdog", "href": _SUBJECT},
                subject_refs=(_SUBJECT,),
                occurred_at=observed_at,
            )
            return {"published": 1 if value.get("created") else 0, "resolved": 0}
        for row in rows:
            self.sink.resolve(
                source_event_id=str(row["source_event_id"]), resolved_at=observed_at,
            )
        return {"published": 0, "resolved": len(rows)}


__all__ = ["LearningObservabilityFounderSignals"]

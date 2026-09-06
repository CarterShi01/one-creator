"""Deterministic Operations conditions reported to the Founder inbox."""

from __future__ import annotations

from dataclasses import dataclass

from oc_app.modules.founder_communication.application import FounderSignalSink


@dataclass(frozen=True, slots=True)
class OperationsFounderSignals:
    sink: FounderSignalSink

    def reconcile_components(self, resources: list[dict], results: dict[str, dict], *,
                             observed_at: str) -> dict:
        published = resolved = 0
        live_subjects: set[str] = set()
        for resource in resources:
            name = str(resource.get("name") or "").strip()
            if not name:
                continue
            subject = f"operations://component/{name}"
            live_subjects.add(subject)
            open_rows = self.sink.open_for(
                signal_type="operations.component.red", subject_ref=subject,
            )
            result = results.get(name) if isinstance(results.get(name), dict) else {}
            if result.get("state") == "red":
                if not open_rows:
                    recovery = resource.get("recovery") if isinstance(resource.get("recovery"), dict) else {}
                    self.sink.publish(
                        source_event_id=f"component-red:{name}:{observed_at}",
                        signal_type="operations.component.red",
                        summary=f"{name} 的运行健康检查为红",
                        guide=str(recovery.get("how") or "按 Operations 声明中的 recovery 指引恢复该组件。"),
                        evidence_ref={"label": f"{name} health",
                                      "href": subject},
                        action_ref={"label": "查看恢复声明",
                                    "href": "repo://one-creator/oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml"},
                        subject_refs=(subject,),
                        occurred_at=observed_at,
                    )
                    published += 1
            elif result.get("state") in {"ok", "skip"}:
                for row in open_rows:
                    self.sink.resolve(
                        source_event_id=str(row["source_event_id"]), resolved_at=observed_at,
                    )
                    resolved += 1
        for row in self.sink.open(signal_type="operations.component.red"):
            subjects = set(str(value) for value in row.get("subject_refs") or ())
            if not subjects.intersection(live_subjects):
                self.sink.resolve(
                    source_event_id=str(row["source_event_id"]), resolved_at=observed_at,
                )
                resolved += 1
        return {"published": published, "resolved": resolved}


__all__ = ["OperationsFounderSignals"]

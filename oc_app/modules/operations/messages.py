"""Deterministic Operations conditions reported to the owner inbox."""

from __future__ import annotations

from dataclasses import dataclass

from oc_app.modules.message.api import MessageSink


@dataclass(frozen=True, slots=True)
class OperationsMessages:
    sink: MessageSink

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
                message_type="operations.component.red", subject_ref=subject,
            )
            result = results.get(name) if isinstance(results.get(name), dict) else {}
            if result.get("state") == "red":
                if not open_rows:
                    recovery = resource.get("recovery") if isinstance(resource.get("recovery"), dict) else {}
                    self.sink.publish(
                        source_event_key=f"component-red:{name}:{observed_at}",
                        message_type="operations.component.red",
                        summary=f"{name} 的运行健康检查为红",
                        instruction=str(recovery.get("how") or "按 Operations 声明中的 recovery 指引恢复该组件。"),
                        evidence_refs=(subject, "repo://one-creator/oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml"),
                        subject_refs=(subject,),
                        occurred_at=observed_at,
                    )
                    published += 1
            elif result.get("state") in {"ok", "skip"}:
                for row in open_rows:
                    self.sink.resolve(
                        source_event_key=str(row["source_event_key"]), resolved_at=observed_at,
                    )
                    resolved += 1
        for row in self.sink.open(message_type="operations.component.red"):
            subjects = set(str(value) for value in row.get("subject_refs") or ())
            if not subjects.intersection(live_subjects):
                self.sink.resolve(
                    source_event_key=str(row["source_event_key"]), resolved_at=observed_at,
                )
                resolved += 1
        return {"published": published, "resolved": resolved}


__all__ = ["OperationsMessages"]

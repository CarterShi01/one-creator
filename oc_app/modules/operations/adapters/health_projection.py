"""Request-safe Operations catalog projection over declarations and landed health.

The HTTP path must never execute Doctor.  This adapter reads the declaration
authority and, when present, joins the content-bounded receipt Doctor already
wrote to ``ops/.state/health.json``.  Missing or malformed receipts stay
explicitly ``unknown``; they never become a calm-looking ``skip``.
"""

from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Callable
from typing import Any, Protocol


class OperationalDeclarationSource(Protocol):
    def edges(self) -> list[dict]: ...
    def expectations(self) -> list[dict]: ...
    def resources(self) -> list[dict]: ...
    def findings(self) -> list[str]: ...


_REPO = Path(__file__).resolve().parents[4]
_DEFAULT_RECEIPT = _REPO / "ops" / ".state" / "health.json"


def _presence(value: object) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if not text:
        return False
    return not text.startswith(("todo", "missing", "absent", "offline", "retired"))


class PersistedOperationsProjection:
    def __init__(self, receipt_path: str | Path | None = None, *,
                 runtime_snapshot: Callable[[], object] | None = None,
                 runtime_source: Callable[[], str] | None = None) -> None:
        self.receipt_path = Path(receipt_path) if receipt_path else _DEFAULT_RECEIPT
        self.runtime_snapshot = runtime_snapshot
        self.runtime_source = runtime_source or (lambda: "activity")

    def _receipt(self) -> tuple[bool, str | None, dict[str, dict[str, Any]]]:
        try:
            document = json.loads(self.receipt_path.read_text(encoding="utf-8"))
            results = document.get("results")
            if not isinstance(results, dict):
                raise ValueError("results missing")
            at = document.get("at")
            return True, str(at) if at is not None else None, {
                str(key): value for key, value in results.items() if isinstance(value, dict)
            }
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return False, None, {}

    def catalog(self, declarations: OperationalDeclarationSource) -> dict:
        available, observed_at, landed = self._receipt()
        impacts: dict[str, set[str]] = {}
        for edge in declarations.edges():
            if edge.get("rel") == "backed_by":
                impacts.setdefault(str(edge.get("dst") or ""), set()).add(
                    str(edge.get("src") or "").split("://", 1)[-1]
                )
        declared_expectations: dict[str, list[dict]] = {}
        for item in declarations.expectations():
            declared_expectations.setdefault(str(item.get("asserts") or ""), []).append(item)

        buckets: dict[str, list[dict]] = {}
        for resource in declarations.resources():
            name, ref = str(resource.get("name") or ""), str(resource.get("ref") or "")
            result = landed.get(name, {}) if available else {}
            health = str(result.get("state") or "unknown")
            if health not in {"ok", "red", "skip"}:
                health = "unknown"
            landed_expectations = {
                str(row.get("name") or ""): row
                for row in result.get("expectations", []) if isinstance(row, dict)
            }
            expectations = []
            for declared in declared_expectations.get(ref, []):
                current = landed_expectations.get(str(declared.get("name") or ""), {})
                state = str(current.get("state") or "unknown")
                if state not in {"ok", "red", "skip"}:
                    state = "unknown"
                expectations.append({
                    "name": str(declared.get("name") or ""),
                    "severity": "critical" if declared.get("severity") == "critical" else "warn",
                    "state": state,
                    "detail": str(current.get("detail") or "尚无可用的健康回执"),
                    "source": "declared" if declared.get("source") == "declared" else "derived",
                })
            atom = {
                "name": name,
                "ref": ref,
                "owner_ref": resource.get("owner_ref"),
                "title": resource.get("title"),
                "description": resource.get("description"),
                "category": resource.get("category", "mechanism"),
                "domain": resource.get("domain"),
                "layer": resource.get("layer"),
                "platform": resource.get("platform"),
                "engine": resource.get("engine"),
                "machine_ref": resource.get("machine_ref"),
                "status": resource.get("status"),
                "modes": list(resource.get("modes") or []),
                "declared_in": resource.get("declared_in"),
                "recover_how": (resource.get("recovery") or {}).get("how"),
                "presence": _presence(resource.get("presence")),
                "health": health,
                "health_detail": str(result.get("detail") or "健康回执不可用"),
                "critical": bool(resource.get("critical")),
                "freshness_hours": result.get("freshness_hours"),
                "expectations": expectations,
                "impacted_capabilities": sorted(impacts.get(ref, set())),
            }
            buckets.setdefault(str(atom["category"]), []).append(atom)
        for rows in buckets.values():
            rows.sort(key=lambda row: (str(row.get("domain") or ""), row["name"]))
        result = {
            "available": True,
            "health_available": available,
            "observed_at": observed_at,
            "buckets": buckets,
            "findings": declarations.findings(),
            "count": sum(len(rows) for rows in buckets.values()),
        }
        source = self.runtime_source()
        if source in {"shadow", "omnigent"} and self.runtime_snapshot is not None:
            snapshot = self.runtime_snapshot()
            result["runtime_inventory"] = {
                "source": source,
                "authority": "omnigent" if source == "omnigent" else "legacy-probe",
                "availability": snapshot.availability,
                "observed_at": snapshot.observed_at,
                "linked_machine_refs": list(snapshot.linked_machine_refs),
            }
            if source == "omnigent":
                self._apply_runtime_truth(buckets, snapshot)
        return result

    @staticmethod
    def _apply_runtime_truth(buckets: dict[str, list[dict]], snapshot) -> None:
        linked = set(snapshot.linked_machine_refs)
        by_machine: dict[str, list[tuple[object, dict]]] = {}
        for node in snapshot.nodes:
            provenance = snapshot.node_sources.get(node.node_id, {})
            if provenance.get("source") != "omnigent" or node.machine_ref not in linked:
                continue
            by_machine.setdefault(str(node.machine_ref), []).append((node, provenance))
        for machine in buckets.get("machine", []):
            ref = str(machine.get("ref") or "")
            if ref not in linked:
                machine["agent_runtime"] = {"source": "legacy-probe", "managed": False}
                continue
            rows = by_machine.get(ref, [])
            machine["agent_runtime"] = {
                "source": "omnigent", "managed": True,
                "availability": snapshot.availability,
                "observed_at": snapshot.observed_at,
                "online": (any(node.health == "ok" for node, _ in rows)
                           if snapshot.availability == "available" else None),
                "executors": sorted({node.executor for node, _ in rows if node.executor != "unknown"}),
                "active_sessions": sum(node.active for node, _ in rows),
            }
        for hand in buckets.get("hand", []):
            machine_ref = str(hand.get("machine_ref") or "")
            if machine_ref not in linked:
                hand["runtime_truth"] = {"source": "legacy-probe", "managed": False}
                continue
            matches = [
                (node, provenance) for node, provenance in by_machine.get(machine_ref, [])
                if node.executor == str(hand.get("engine") or "")
            ]
            available = snapshot.availability == "available" and bool(matches)
            healthy = available and any(node.health == "ok" for node, _ in matches)
            hand.update({
                "presence": healthy,
                "health": "ok" if healthy else "unknown",
                "health_detail": (
                    "Omnigent linked Host reports this Harness"
                    if healthy else "Omnigent runtime truth is unavailable or Harness is absent"
                ),
                "runtime_truth": {
                    "source": "omnigent", "managed": True,
                    "availability": snapshot.availability,
                    "observed_at": snapshot.observed_at,
                    "configured": bool(matches),
                    "active_sessions": sum(node.active for node, _ in matches),
                    "capacity_basis": (
                        matches[0][1].get("capacity_basis") if matches else None
                    ),
                },
            })


__all__ = ["PersistedOperationsProjection"]

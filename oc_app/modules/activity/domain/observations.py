"""Activity application services: ingestion plus pure observed-state projections."""

from __future__ import annotations

import datetime as dt
import fnmatch
from typing import Callable

from .entities import AgentNode, Dismissal, MachineActivity, Sighting


def _now(value: str | Callable[[], str]) -> str:
    stamp = value() if callable(value) else value
    if not str(stamp):
        raise ValueError("Activity server clock returned an empty timestamp")
    return str(stamp)


def parse(stamp: str | None) -> dt.datetime | None:
    text = str(stamp or "").strip()
    if not text:
        return None
    try:
        value = dt.datetime.fromisoformat(text.removesuffix("Z") + ("+00:00" if text.endswith("Z") else ""))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def policy(document: dict | None = None) -> dict:
    document = document or {
        "presence": {"runner_seconds": 90, "interactive_seconds": 300},
        "scan": {"retention_days": 90, "ignore_path_globs": []},
        "candidates": {"min_turns": 10, "window_days": 90, "max_open": 5},
    }
    result = {name: dict(document.get(name) or {}) for name in ("presence", "scan", "candidates")}
    required = (("presence", "runner_seconds"), ("presence", "interactive_seconds"),
                ("scan", "retention_days"), ("candidates", "min_turns"), ("candidates", "window_days"))
    for section, field in required:
        if type(result[section].get(field)) is not int or result[section][field] <= 0:
            raise ValueError(f"invalid activity policy {section}.{field}")
    if result["scan"]["retention_days"] < result["candidates"]["window_days"]:
        raise ValueError("activity retention must cover the candidate window")
    return result


def merge_sightings(rows: list[dict]) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    for row in rows or []:
        key = (str(row.get("engine") or ""), str(row.get("session_id") or ""))
        if not key[1]:
            continue
        current = merged.get(key)
        if current is None:
            merged[key] = dict(row)
            continue
        newer, older = (row, current) if str(row.get("last_at") or "") >= str(current.get("last_at") or "") else (current, row)
        value = dict(newer)
        value["turns"] = int(current.get("turns") or 0) + int(row.get("turns") or 0)
        value["size_bytes"] = int(current.get("size_bytes") or 0) + int(row.get("size_bytes") or 0)
        value["first_at"] = min(item for item in (current.get("first_at"), row.get("first_at")) if item)
        value["last_at"] = max(item for item in (current.get("last_at"), row.get("last_at")) if item)
        merged[key] = value
    return sorted(merged.values(), key=lambda item: str(item.get("last_at") or ""), reverse=True)


def _within(stamp: str, now: dt.datetime, seconds: float) -> bool:
    moment = parse(stamp)
    return moment is not None and (now - moment).total_seconds() <= seconds


def beat(repository: object, node_id: str, *, at: str | Callable[[], str], **changes) -> AgentNode:
    stamp = _now(at)
    existing = repository.node(node_id)
    value = existing.model_dump(mode="json") if existing else {"node_id": node_id, "last_seen": stamp, "updated_at": stamp}
    if changes.get("projects") is not None:
        changes["projects"] = sorted({str(item).strip() for item in changes["projects"] if str(item).strip()})[:100]
    value.update({name: item for name, item in changes.items() if item is not None})
    value.update({"last_seen": stamp, "updated_at": stamp})
    node = AgentNode.model_validate(value)
    repository.put_node(node)
    return node


def scan(repository: object, machine: str, *, sightings: list[dict], at: str | Callable[[], str], machine_ref: str | None = None, policy_document: dict | None = None) -> MachineActivity:
    stamp, rules = _now(at), policy_document or policy()
    now = parse(stamp) or dt.datetime.now(dt.timezone.utc)
    retention = float(rules["scan"]["retention_days"]) * 86400
    ignored = rules["scan"].get("ignore_path_globs") or []
    filtered = [row for row in merge_sightings(sightings)
                if _within(str(row.get("last_at") or ""), now, retention)
                and not any(fnmatch.fnmatch(str(row.get("repo_root") or ""), str(glob)) for glob in ignored)][:500]
    existing = repository.machine(machine)
    value = existing.model_dump(mode="json") if existing else {"machine": machine, "machine_ref": machine_ref or f"machine://{machine}", "dismissals": []}
    value.update({"sightings": filtered, "scanned_at": stamp, "updated_at": stamp})
    if machine_ref is not None:
        value["machine_ref"] = machine_ref
    activity = MachineActivity.model_validate(value)
    repository.put_machine(activity)
    return activity


def dismiss(repository: object, machine: str, entries: list[dict], *, at: str | Callable[[], str]) -> MachineActivity:
    current = repository.machine(machine)
    if current is None:
        raise KeyError(machine)
    stamp, seen = _now(at), {item.repo_root for item in current.dismissals}
    additions = [Dismissal.model_validate({**entry, "at": entry.get("at") or stamp}) for entry in entries]
    value = current.model_copy(update={"dismissals": current.dismissals + [item for item in additions if item.repo_root not in seen], "updated_at": stamp})
    repository.put_machine(value)
    return value


def presence(nodes: list[AgentNode], *, now: str | None = None, policy_document: dict | None = None, kind: str | None = None) -> list[dict]:
    moment, rules = parse(now) if now else dt.datetime.now(dt.timezone.utc), policy_document or policy()
    out = []
    for node in nodes:
        if kind and node.kind != kind:
            continue
        threshold = rules["presence"]["interactive_seconds" if node.kind == "interactive" else "runner_seconds"]
        seen = parse(node.last_seen)
        age = (moment - seen).total_seconds() if seen else None
        freshness = "fresh" if age is not None and age <= threshold else "unknown"
        value = node.model_dump(mode="json")
        # `updated_at` is persistence provenance, not part of the public
        # presence projection (which has always exposed server `last_seen`).
        value.pop("updated_at", None)
        value.update({"age_seconds": round(age, 1) if age is not None else None, "freshness": freshness, "known": freshness == "fresh"})
        out.append(value)
    return sorted(out, key=lambda item: (not item["known"], item["node_id"]))


def schedulable(nodes: list[AgentNode], *, now: str | None = None,
                policy_document: dict | None = None) -> list[dict]:
    """Return Runner seats that are fresh, healthy, and have spare capacity.

    This is Activity's placement pre-filter, not Work's routing policy.  Keeping
    it beside ``presence`` ensures both APIs evaluate freshness from one policy.
    """

    return [row for row in presence(nodes, now=now, policy_document=policy_document)
            if row["kind"] == "runner" and row["known"] and row["health"] == "ok"
            and row["active"] < row["capacity"]]


def candidates(machines: list[MachineActivity], *, now: str | None = None, policy_document: dict | None = None) -> list[dict]:
    moment, rules = parse(now) if now else dt.datetime.now(dt.timezone.utc), policy_document or policy()
    window, minimum = rules["candidates"]["window_days"] * 86400, rules["candidates"]["min_turns"]
    out: dict[tuple[str, str], dict] = {}
    for machine in machines:
        dismissed = {item.repo_root for item in machine.dismissals}
        for row in machine.sightings:
            if row.project or row.repo_root in dismissed or not _within(row.last_at, moment, window):
                continue
            key = machine.machine, row.repo_root
            value = out.setdefault(key, {"machine": machine.machine, "machine_ref": machine.machine_ref, "repo_root": row.repo_root, "sessions": 0, "turns": 0, "engines": set(), "last_at": "", "first_at": ""})
            value["sessions"] += 1; value["turns"] += row.turns; value["engines"].add(row.engine)
            value["last_at"] = max(value["last_at"], row.last_at); value["first_at"] = min(filter(None, (value["first_at"], row.first_at)))
    result = []
    for value in out.values():
        if value["turns"] >= minimum:
            value["engines"] = sorted(value["engines"]); result.append(value)
    return sorted(result, key=lambda item: (-item["turns"], -item["sessions"], item["repo_root"]))[:rules["candidates"].get("max_open") or None]


def project_activity(machines: list[MachineActivity]) -> list[dict]:
    """Project activity is a projection of anchored sightings, never a cache."""

    grouped: dict[str, dict] = {}
    for machine in machines:
        for sighting in machine.sightings:
            if not sighting.project:
                continue
            entry = grouped.setdefault(sighting.project, {"project": sighting.project, "sessions": 0, "turns": 0, "machines": set(), "last_at": ""})
            entry["sessions"] += 1
            entry["turns"] += sighting.turns
            entry["machines"].add(machine.machine)
            entry["last_at"] = max(entry["last_at"], sighting.last_at)
    result = []
    for entry in grouped.values():
        entry["machines"] = sorted(entry["machines"])
        result.append(entry)
    return sorted(result, key=lambda item: item["last_at"], reverse=True)


def panorama(nodes: list[AgentNode], machines: list[MachineActivity], *, seats: list[dict] = (), work: list[dict] = (), roles: dict[str, list] | None = None, now: str | None = None, policy_document: dict | None = None) -> dict:
    """Join declared Infra seats, observed presence, and live Work facts."""

    projected = presence(nodes, now=now, policy_document=policy_document)
    by_hand: dict[str, list[dict]] = {}
    by_runtime: dict[tuple[str, str], list[dict]] = {}
    for row in projected:
        if row["hand_ref"]:
            by_hand.setdefault(row["hand_ref"], []).append(row)
        if row.get("machine_ref") and row.get("executor"):
            by_runtime.setdefault(
                (str(row["machine_ref"]), str(row["executor"])), []
            ).append(row)
    work_by_node: dict[str, list[dict]] = {}
    for item in work:
        work_by_node.setdefault(str(item.get("node_id") or ""), []).append({name: item.get(name) for name in ("card_ref", "project", "workitem_ref", "role")})
    activity_by_project = {row["project"]: row for row in project_activity(machines)}
    rows, seen = [], set()
    for seat in seats:
        hand_ref = str(seat.get("hand_ref") or "")
        observed = by_hand.get(hand_ref) or []
        # Runtime-backed seats deliberately have no static placement identity.
        # During migration, a declared seat may still supply presentation
        # metadata; join it by explicit Machine identity + executor kind.
        if not observed:
            observed = by_runtime.get(
                (str(seat.get("machine_ref") or ""), str(seat.get("engine") or ""))
            ) or []
        if not observed:
            rows.append(_panorama_row(_absent(), seat, work_by_node, roles or {}))
            continue
        for row in observed:
            seen.add(row["node_id"])
            rows.append(_panorama_row(row, seat, work_by_node, roles or {}))
    for row in projected:
        if row["node_id"] not in seen:
            rows.append(_panorama_row(row, {}, work_by_node, roles or {}, undeclared=True))
    stamp = now or dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    return {"at": stamp, "seats": rows, "projects": sorted(activity_by_project.values(), key=lambda item: item["last_at"], reverse=True), "unknown_seats": sum(1 for row in rows if not row["known"])}


def overview(nodes: list[AgentNode], machines: list[MachineActivity], *, now: str | None = None, policy_document: dict | None = None, kind: str | None = None) -> dict:
    seats = presence(nodes, now=now, policy_document=policy_document, kind=kind)
    pending = candidates(machines, now=now, policy_document=policy_document)
    return {"seats": {"total": len(seats), "known": sum(row["known"] for row in seats), "unknown": sum(not row["known"] for row in seats), "busy": sum(row["active"] > 0 for row in seats), "by_kind": {value: sum(row["kind"] == value for row in seats) for value in sorted({row["kind"] for row in seats})}}, "candidates": len(pending), "machines": [{"machine": row.machine, "machine_ref": row.machine_ref, "sightings": len(row.sightings), "dismissals": len(row.dismissals), "scanned_at": row.scanned_at} for row in machines], "how_to": {"看全景": "activity_query(view='panorama')", "看存量入口": "activity_query(view='candidates')"}}


def query(repository: object, *, view: str | None = None,
          kind: str | None = None, machine: str | None = None,
          at: str | Callable[[], str] | None = None,
          panorama_facts: Callable[[], dict] | dict | None = None,
          policy_document: dict | None = None) -> dict:
    """Select an Activity projection using host-supplied runtime facts only.

    Activity owns telemetry and projection selection.  The single panorama
    join deliberately receives a complete host facts port: Infra seats, Work
    placement, and Team role placements are not Activity persistence and must
    not be reconstructed from foreign repositories here.
    """

    nodes, machines = repository.nodes(), repository.machines()
    if machine:
        machines = [row for row in machines if row.machine == machine]
    now = _now(at) if at is not None else None
    if view == "panorama":
        if panorama_facts is None:
            raise RuntimeError("Activity panorama requires the host activity_panorama_facts channel")
        facts = panorama_facts() if callable(panorama_facts) else panorama_facts
        if not isinstance(facts, dict):
            raise ValueError("Activity panorama facts must be a mapping")
        return panorama(nodes, machines, seats=facts.get("seats", ()),
                        work=facts.get("work", ()), roles=facts.get("roles", {}), now=now,
                        policy_document=policy_document)
    if view == "candidates":
        return {"candidates": candidates(machines, now=now, policy_document=policy_document)}
    if view == "projects":
        return {"projects": project_activity(machines)}
    if view == "presence":
        return {"presence": presence(nodes, now=now, kind=kind, policy_document=policy_document)}
    return overview(nodes, machines, now=now, kind=kind, policy_document=policy_document)


def _absent() -> dict:
    return {"node_id": None, "kind": None, "driver": "", "executor": "", "hand_ref": None, "machine_ref": None, "projects": [], "project": None, "capacity": 0, "active": 0, "health": "unknown", "renew_errors": 0, "last_error": "", "last_seen": "", "age_seconds": None, "freshness": "unknown", "known": False}


def _panorama_row(row: dict, seat: dict, work_by_node: dict[str, list[dict]], roles: dict[str, list], undeclared: bool = False) -> dict:
    doing = [dict(item) for item in work_by_node.get(str(row["node_id"] or ""), [])]
    for item in doing:
        if item.get("role"):
            item["placements"] = list(roles.get(item["role"]) or [])
    return {"hand_ref": row["hand_ref"] or seat.get("hand_ref"), "machine_ref": row["machine_ref"] or seat.get("machine_ref"), "engine": seat.get("engine") or row["executor"] or None, "title": seat.get("title"), "node_id": row["node_id"], "kind": row["kind"], "freshness": row["freshness"], "known": row["known"], "health": row["health"], "capacity": row["capacity"], "active": row["active"], "projects": row["projects"], "project": row["project"], "last_seen": row["last_seen"], "age_seconds": row["age_seconds"], "last_error": row["last_error"], "doing": doing, "undeclared": undeclared}


__all__ = ["beat", "candidates", "dismiss", "merge_sightings", "overview", "panorama", "parse", "policy", "presence", "project_activity", "query", "scan", "schedulable"]

"""Store-backed Operation snapshots and the conservative resource read model.

Snapshots and file changes share the content store's cross-process root lock.
An intent is durable before a file is touched; the applied marker is durable
before the legacy history append. No long-lived Operation holds that lock.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
import re
import time
from typing import Any
from uuid import uuid4


ROOT = "content/.oc/history/operations"
MAX_MUTATIONS = 1000
MAX_CALLS = 500
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
LEASE_SECONDS = 1800
_ID = re.compile(r"op_(\d{8})_[0-9a-f]{32}\Z")
_EVIDENCE_STATES = frozenset({"committed", "applied"})


class OperationConflict(RuntimeError):
    """A closed Operation, changed idempotency request or unresolved retry."""


class OperationLimit(ValueError):
    """A documented Operation or query budget was exceeded."""


def instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Operation clock must include a timezone")
    return parsed.astimezone(timezone.utc)


def expires(at: str) -> str:
    return (instant(at) + timedelta(seconds=LEASE_SECONDS)).isoformat().replace("+00:00", "Z")


def has_commits(row: dict) -> bool:
    return (any(item["state"] in _EVIDENCE_STATES or item.get("error", {}).get("committed")
                for item in row["mutations"])
            or any(error.get("committed") for error in row["errors"]))


class OperationJournal:
    def __init__(self, history: Any, clock: Callable[[], str]):
        self.history, self.store, self.clock = history, history.store, clock
        self.files = self.store.scope(ROOT)

    @staticmethod
    def path(operation_id: str) -> str:
        match = _ID.fullmatch(str(operation_id))
        if match is None:
            raise ValueError("invalid Operation id")
        day = match[1]
        return f"{day[:4]}-{day[4:6]}-{day[6:]}/{operation_id}.json"

    def get(self, operation_id: str) -> dict:
        try:
            stored = self.files.read(self.path(operation_id), byte_budget=MAX_SNAPSHOT_BYTES)
        except FileNotFoundError:
            raise FileNotFoundError("Operation not found") from None
        if stored.get("truncated"):
            raise OperationLimit("Operation journal exceeds its snapshot budget")
        row = json.loads(bytes(stored["data"]))
        if row.get("id") != operation_id or row.get("schema") != "oc.operation/1":
            raise ValueError("invalid Operation journal")
        return row

    def save(self, row: dict, *, renew: bool = True) -> None:
        row["updated_at"] = self.clock()
        row["revision"] += 1
        if renew and row.get("finished_at") is None:
            row["expires_at"] = expires(row["updated_at"])
        data = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(data) > MAX_SNAPSHOT_BYTES:
            raise OperationLimit("Operation exceeds its 4 MiB journal budget")
        for attempt in range(4):
            try:
                self.files.write(self.path(row["id"]), data)
                break
            except PermissionError as error:
                # Windows indexers can briefly hold an otherwise atomic
                # replacement. Only this idempotent snapshot is retried.
                if os.name != "nt" or getattr(error, "winerror", None) not in {5, 32, 33} or attempt == 3:
                    raise
                time.sleep(0.01 * (2 ** attempt))

    def begin(self, *, identity: dict, intent: str, scope: list[str], source: str,
              parent_ref: str | None = None) -> dict:
        now = self.clock()
        day = instant(now).strftime("%Y%m%d")
        row = {
            "schema": "oc.operation/1", "id": f"op_{day}_{uuid4().hex}",
            "intent": intent, "identity": identity, "scope": scope, "source": source,
            "parent_ref": parent_ref, "status": "open", "started_at": now,
            "updated_at": now, "finished_at": None, "expires_at": expires(now),
            "revision": 0, "mutations": [], "calls": {}, "errors": [],
        }
        with self.store.locked(create=True):
            self.save(row)
        return row

    def rows(self) -> Iterator[dict]:
        try:
            days = self.files.list("", hash_content=False, limit=10000)
        except FileNotFoundError:
            return
        if len(days) == 10000:
            raise OperationLimit("Operation day index exceeds its scan budget")
        for day in sorted((item["name"] for item in days if item["kind"] == "directory"), reverse=True):
            entries = self.files.list(day, hash_content=False, limit=10000)
            if len(entries) == 10000:
                raise OperationLimit("Operation day exceeds 9999 records; archive history before continuing")
            rows = [self.get(item["name"][:-5]) for item in entries
                    if item["kind"] == "file" and item["name"].endswith(".json")]
            yield from sorted(rows, key=lambda row: (row["started_at"], row["id"]), reverse=True)

    def update(self, operation_id: str, change: Callable[[dict], None], *, renew=True) -> dict:
        with self.store.locked(create=True):
            row = self.get(operation_id)
            change(row)
            self.save(row, renew=renew)
            return row

    def mutation(self, operation_id: str, mutation_id: str, change: Callable[[dict], None]) -> dict:
        def mutate(row):
            for item in row["mutations"]:
                if item["id"] == mutation_id:
                    change(item)
                    return
            raise FileNotFoundError("Mutation not found")
        return self.update(operation_id, mutate)


def resource_deltas(row: dict) -> list[dict]:
    """Only collapse an uninterrupted chain of this Operation's history edges.

    Equal content digests alone are insufficient: another writer can change
    A→B→A in between. The predecessor history id proves adjacency, including
    across explicit moves; independent add/delete paths never imply a rename.
    """
    deltas: list[dict] = []
    active: dict[str, dict] = {}
    for mutation in row["mutations"]:
        if mutation["state"] == "failed":
            continue
        path, target = mutation["path"], mutation.get("target") or mutation["path"]
        delta = active.get(path)
        if delta is None:
            delta = {
                "id": mutation["id"], "path": path, "target": target,
                "resource_ref": mutation["resource_ref"], "kind": mutation.get("kind", "file"),
                "projection": mutation.get("projection", "file"), "segments": [],
                "mutation_ids": [], "interleaved": False,
            }
            deltas.append(delta)
        segments = delta["segments"]
        previous = segments[-1] if segments else None
        adjacent = bool(previous and mutation["state"] == "committed"
                        and previous["state"] == "committed"
                        and (mutation.get("previous_evidence_id") or mutation.get("previous_history_id"))
                        == (previous.get("evidence_id") or previous.get("history_id"))
                        and (previous.get("evidence_id") or previous.get("history_id")) is not None
                        and previous["after"] == mutation.get("before")
                        and previous["after_exists"] == mutation["before_exists"]
                        and previous["after_path"] == path)
        if previous and not adjacent:
            delta["interleaved"] = True
        if adjacent:
            previous.update(after=mutation.get("after"), after_exists=mutation["after_exists"],
                            after_path=target, history_id=mutation.get("history_id"),
                            evidence_id=mutation.get("evidence_id"))
            previous["mutation_ids"].append(mutation["id"])
        else:
            segments.append({
                "before": mutation.get("before"), "after": mutation.get("after"),
                "before_exists": mutation["before_exists"], "after_exists": mutation["after_exists"],
                "before_path": path, "after_path": target, "state": mutation["state"],
                "history_id": mutation.get("history_id"), "mutation_ids": [mutation["id"]],
                "evidence_id": mutation.get("evidence_id"),
            })
        delta["target"] = target
        delta["mutation_ids"].append(mutation["id"])
        if target != path:
            active.pop(path, None)
        active[target] = delta
    for delta in deltas:
        first, last = delta["segments"][0], delta["segments"][-1]
        uncertain = any(segment["state"] != "committed" for segment in delta["segments"])
        delta["net_change"] = "unknown" if delta["interleaved"] or uncertain else (
            "none" if first["before_exists"] == last["after_exists"]
            and first["before"] == last["after"] and first["before_path"] == last["after_path"]
            else "changed")
        delta["change"] = (
            "move" if delta["path"] != delta["target"] else
            "create" if not first["before_exists"] and last["after_exists"] else
            "delete" if first["before_exists"] and not last["after_exists"] else "update")
    return deltas


def operation_view(row: dict, *, detail=False) -> dict:
    deltas = resource_deltas(row)
    identity = row["identity"]
    result = {
        "id": row["id"], "ref": f"oc-app://change-operation/{row['id']}", "intent": row["intent"],
        "actor": identity["principal"], "credential_kind": identity["credential_kind"],
        "source": row["source"], "scope": row["scope"], "status": row["status"],
        "started_at": row["started_at"], "updated_at": row["updated_at"],
        "finished_at": row["finished_at"], "revision": row["revision"],
        "mutation_count": len(row["mutations"]), "resource_count": len(deltas),
        "changed_count": sum(delta["net_change"] == "changed" for delta in deltas),
        "no_net_change": bool(deltas) and all(delta["net_change"] == "none" for delta in deltas),
        "interleaved": any(delta["interleaved"] for delta in deltas),
        "history_ids": [item["history_id"] for item in row["mutations"] if item.get("history_id")],
        "owner_history_ids": [item["owner_history_id"] for item in row["mutations"] if item.get("owner_history_id")],
        "paths": sorted({path for item in row["mutations"]
                         for path in (item["path"], item.get("target")) if path}),
        "errors": deepcopy(row["errors"]), "parent_ref": row.get("parent_ref"),
    }
    if detail:
        result["deltas"] = deltas
        result["mutations"] = [{key: value for key, value in item.items()
                                if key not in {"request_fingerprint"}} for item in row["mutations"]]
        result["calls"] = [
            {"key": key, "state": item["state"], "error": item.get("error")}
            for key, item in row["calls"].items()
        ]
    return result


__all__ = [
    "OperationConflict", "OperationJournal", "OperationLimit", "operation_view",
    "resource_deltas", "has_commits", "instant", "MAX_MUTATIONS", "MAX_CALLS",
]

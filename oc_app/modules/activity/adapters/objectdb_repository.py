"""Last-writer-wins adapter for Activity's two central Object DB tables."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain import AgentNode, MachineActivity


class ObjectDbActivityRepository:
    """Tenant-scoped telemetry rows; intentionally no compare-and-swap API."""

    def __init__(self, path: str | Path | None = None, *, owner_ref: str = "principal://founder") -> None:
        self._path = path
        self._owner_ref = owner_ref if owner_ref.startswith("principal://") else f"principal://{owner_ref}"

    def nodes(self) -> list[AgentNode]:
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT * FROM agent_node WHERE owner_ref=? ORDER BY node_id", (self._owner_ref,)
            ).fetchall()
        return [self._decode_node(row) for row in rows]

    def node(self, node_id: str) -> AgentNode | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT * FROM agent_node WHERE node_id=? AND owner_ref=?", (node_id, self._owner_ref)
            ).fetchone()
        return self._decode_node(row) if row else None

    def put_node(self, node: AgentNode) -> bool:
        value = node.model_dump(mode="json")
        key = value.pop("node_id")
        columns = {
            "node_id": key, "owner_ref": self._owner_ref, "kind": value.pop("kind"),
            "hand_ref": value.pop("hand_ref"), "machine_ref": value.pop("machine_ref"),
            "health": value.pop("health"), "last_seen": value.pop("last_seen"),
            "updated_at": value.pop("updated_at"),
            "doc": json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        }
        return self._upsert("agent_node", "node_id", key, columns)

    def machines(self) -> list[MachineActivity]:
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT * FROM machine_activity WHERE owner_ref=? ORDER BY machine", (self._owner_ref,)
            ).fetchall()
        return [self._decode_machine(row) for row in rows]

    def machine(self, machine: str) -> MachineActivity | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT * FROM machine_activity WHERE machine=? AND owner_ref=?", (machine, self._owner_ref)
            ).fetchone()
        return self._decode_machine(row) if row else None

    def put_machine(self, activity: MachineActivity) -> bool:
        value = activity.model_dump(mode="json")
        key = value.pop("machine")
        columns = {
            "machine": key, "owner_ref": self._owner_ref, "machine_ref": value.pop("machine_ref"),
            "scanned_at": value.pop("scanned_at"), "updated_at": value.pop("updated_at"),
            "doc": json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        }
        return self._upsert("machine_activity", "machine", key, columns)

    def _upsert(self, table: str, key_column: str, key: str, columns: dict) -> bool:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            existing = connection.execute(
                f"SELECT 1 FROM {table} WHERE {key_column}=? AND owner_ref=?", (key, self._owner_ref)
            ).fetchone()
            names = list(columns)
            update = ",".join(f"{name}=excluded.{name}" for name in names if name != key_column)
            connection.execute(
                f"INSERT INTO {table}({','.join(names)}) VALUES({','.join('?' for _ in names)}) "
                f"ON CONFLICT({key_column}) DO UPDATE SET {update}",
                tuple(columns[name] for name in names),
            )
        return existing is None

    @staticmethod
    def _decode_node(row) -> AgentNode:
        value = json.loads(row["doc"])
        # Legacy ActivityRows duplicated indexed fields in ``doc`` and maps a
        # nullable index to ``""``.  Preserve that document representation;
        # only new oc_app rows need their deliberately omitted fields filled
        # from the indexed projection.
        value.setdefault("node_id", row["node_id"])
        for name in ("kind", "hand_ref", "machine_ref", "health", "last_seen", "updated_at"):
            value.setdefault(name, row[name])
        return AgentNode.model_validate(value)

    @staticmethod
    def _decode_machine(row) -> MachineActivity:
        value = json.loads(row["doc"])
        value.setdefault("machine", row["machine"])
        for name in ("machine_ref", "scanned_at", "updated_at"):
            value.setdefault(name, row[name])
        return MachineActivity.model_validate(value)


__all__ = ["ObjectDbActivityRepository"]

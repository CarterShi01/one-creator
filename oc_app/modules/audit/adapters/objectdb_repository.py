from __future__ import annotations

import json

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from ..domain import ReceiptRejected


class ObjectDbReceiptRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    def append(self, owner_ref: str, record: dict) -> dict:
        encoded = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        with self._write() as connection:
            existing = connection.execute(
                "SELECT doc,owner_ref FROM record WHERE id=?", (record["receipt_id"],)
            ).fetchone()
            if existing is not None:
                if existing["owner_ref"] != owner_ref or existing["doc"] != encoded:
                    raise ReceiptRejected("receipt_id already exists with different content or owner")
                return {"ok": True, "deduped": True, "record": record,
                        "ref": f"records://{record['receipt_id']}"}
            connection.execute(
                "INSERT INTO record(id,owner_ref,at,kind,target_ref,outcome,doc) VALUES(?,?,?,?,?,?,?)",
                (record["receipt_id"], owner_ref, record["timestamp"], record["type"],
                 record["target_refs"][0], record["outcome"], encoded),
            )
        return {"ok": True, "deduped": False, "record": record,
                "ref": f"records://{record['receipt_id']}"}

    def list(self, owner_ref: str, limit: int = 200) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM record WHERE owner_ref=? ORDER BY seq DESC LIMIT ?",
                (owner_ref, max(1, min(int(limit), 500))),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def _list_by_security_class(self, security: bool, limit: int) -> list[dict]:
        bounded = max(1, min(int(limit), 500))
        operator = "LIKE" if security else "NOT LIKE"
        with self._read() as connection:
            rows = connection.execute(
                f"SELECT doc FROM record WHERE target_ref {operator} ? "
                "ORDER BY seq DESC LIMIT ?",
                ("cockpit://account/%", bounded),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def list_team(self, limit: int = 200) -> list[dict]:
        return self._list_by_security_class(False, limit)

    def list_security(self, limit: int = 200) -> list[dict]:
        return self._list_by_security_class(True, limit)


__all__ = ["ObjectDbReceiptRepository"]

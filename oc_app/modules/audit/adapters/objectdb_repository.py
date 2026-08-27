import json

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain import ReceiptRejected


class ObjectDbReceiptRepository:
    def __init__(self, path=None) -> None:
        self.path = path

    def append(self, owner_ref: str, record: dict) -> dict:
        encoded = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        with connect(self.path) as connection, immediate_transaction(connection):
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
        with connect(self.path) as connection:
            rows = connection.execute(
                "SELECT doc FROM record WHERE owner_ref=? ORDER BY seq DESC LIMIT ?",
                (owner_ref, max(1, min(int(limit), 500))),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]


__all__ = ["ObjectDbReceiptRepository"]

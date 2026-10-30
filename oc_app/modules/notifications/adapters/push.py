"""SQLite subscription storage and standards-based Web Push adapter."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
from urllib.parse import urlparse

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from oc_app.bootstrap.storage import repository_factory
from oc_app.platform.persistence.object_db import NOTIFICATION_SCHEMA_SQL
from storage.migrations import Migration
from storage.relational import SQLiteFactory, SQLiteRepository

from ..application.ports import PushDeliveryError


def _number_from_environment(name: str, default: str, cast):
    try:
        return cast(os.environ.get(name, default))
    except (TypeError, ValueError):
        return cast(0)


def schema_contributions() -> tuple[Migration, ...]:
    # This contribution is composed last by bootstrap so it is an append-only
    # migration for existing OC databases.
    return (Migration(
        "notification.v1", "notification", 1, NOTIFICATION_SCHEMA_SQL,
        baseline=True,
    ),)


class ObjectDbNotificationRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    @staticmethod
    def _encode(value: dict) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def put(self, value: dict) -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT subscription_id,principal_id,created_at FROM notification_subscription WHERE endpoint_digest=?",
                (value["endpoint_digest"],),
            ).fetchone()
            if row is not None and str(row["principal_id"]) != value["principal_id"]:
                raise PermissionError("push subscription belongs to another account")
            created = row is None
            if row is not None:
                value = {**value, "subscription_id": str(row["subscription_id"]), "created_at": str(row["created_at"])}
                connection.execute(
                    "UPDATE notification_subscription SET endpoint=?,p256dh=?,auth_secret=?,enabled=?,minimum_severity=?,quiet_start=?,quiet_end=?,timezone=?,updated_at=?,doc=? WHERE subscription_id=?",
                    (value["endpoint"], value["p256dh"], value["auth"], 1 if value["enabled"] else 0,
                     value["minimum_severity"], value["quiet_start"], value["quiet_end"], value["timezone"],
                     value["updated_at"], self._encode(value), value["subscription_id"]),
                )
            else:
                connection.execute(
                    "INSERT INTO notification_subscription(subscription_id,principal_id,endpoint_digest,endpoint,p256dh,auth_secret,enabled,minimum_severity,quiet_start,quiet_end,timezone,created_at,updated_at,last_success_at,last_failure_at,doc) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (value["subscription_id"], value["principal_id"], value["endpoint_digest"], value["endpoint"],
                     value["p256dh"], value["auth"], 1, value["minimum_severity"], value["quiet_start"],
                     value["quiet_end"], value["timezone"], value["created_at"], value["updated_at"], None, None,
                     self._encode(value)),
                )
        return {"created": created, "subscription": value}

    def get(self, subscription_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute("SELECT doc,enabled,last_success_at,last_failure_at FROM notification_subscription WHERE subscription_id=?", (subscription_id,)).fetchone()
        if row is None:
            return None
        return json.loads(row["doc"]) | {"enabled": bool(row["enabled"]), "last_success_at": row["last_success_at"], "last_failure_at": row["last_failure_at"]}

    def list_for(self, principal_id: str) -> tuple[dict, ...]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc,enabled,last_success_at,last_failure_at FROM notification_subscription WHERE principal_id=? ORDER BY updated_at DESC,subscription_id",
                (principal_id,),
            ).fetchall()
        return tuple(json.loads(row["doc"]) | {"enabled": bool(row["enabled"]), "last_success_at": row["last_success_at"], "last_failure_at": row["last_failure_at"]} for row in rows)

    def enabled(self) -> tuple[dict, ...]:
        with self._read() as connection:
            rows = connection.execute("SELECT doc FROM notification_subscription WHERE enabled=1 ORDER BY subscription_id").fetchall()
        return tuple(json.loads(row["doc"]) for row in rows)

    def update(self, subscription_id: str, principal_id: str, changes: dict, now: str) -> dict:
        with self._write() as connection:
            row = connection.execute("SELECT doc FROM notification_subscription WHERE subscription_id=? AND principal_id=?", (subscription_id, principal_id)).fetchone()
            if row is None:
                raise KeyError(subscription_id)
            value = json.loads(row["doc"]) | changes | {"updated_at": now}
            connection.execute(
                "UPDATE notification_subscription SET enabled=?,minimum_severity=?,quiet_start=?,quiet_end=?,timezone=?,updated_at=?,doc=? WHERE subscription_id=?",
                (1 if value["enabled"] else 0, value["minimum_severity"], value["quiet_start"], value["quiet_end"], value["timezone"], now, self._encode(value), subscription_id),
            )
        return value

    def delete(self, subscription_id: str, principal_id: str) -> bool:
        with self._write() as connection:
            cursor = connection.execute("DELETE FROM notification_subscription WHERE subscription_id=? AND principal_id=?", (subscription_id, principal_id))
            return cursor.rowcount > 0

    def delivery(self, subscription_id: str, *, succeeded: bool, now: str, disable: bool = False) -> None:
        field = "last_success_at" if succeeded else "last_failure_at"
        with self._write() as connection:
            row = connection.execute("SELECT doc FROM notification_subscription WHERE subscription_id=?", (subscription_id,)).fetchone()
            if row is None:
                return
            value = json.loads(row["doc"])
            if disable:
                value["enabled"] = False
            connection.execute(
                f"UPDATE notification_subscription SET {field}=?,enabled=CASE WHEN ? THEN 0 ELSE enabled END,doc=? WHERE subscription_id=?",
                (now, 1 if disable else 0, self._encode(value), subscription_id),
            )


class PyWebPushProvider:
    def __init__(self, *, public_key: str = "", private_key: str = "", subject: str = "", ttl: int = 3600, timeout_seconds: float = 10.0) -> None:
        self.public_key = public_key.strip()
        self.private_key = private_key.strip().replace("\\n", "\n")
        self.subject = subject.strip()
        self.ttl = ttl
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_environment(cls) -> "PyWebPushProvider":
        return cls(
            public_key=os.environ.get("OC_WEB_PUSH_VAPID_PUBLIC_KEY", ""),
            private_key=os.environ.get("OC_WEB_PUSH_VAPID_PRIVATE_KEY", ""),
            subject=os.environ.get("OC_WEB_PUSH_SUBJECT", ""),
            ttl=_number_from_environment("OC_WEB_PUSH_TTL_SECONDS", "3600", int),
            timeout_seconds=_number_from_environment("OC_WEB_PUSH_TIMEOUT_SECONDS", "10", float),
        )

    def capabilities(self) -> dict:
        configured = False
        try:
            public = base64.b64decode(
                self.public_key + "=" * (-len(self.public_key) % 4), altchars=b"-_", validate=True,
            )
            private = base64.b64decode(
                self.private_key + "=" * (-len(self.private_key) % 4), altchars=b"-_", validate=True,
            )
            derived_public = ec.derive_private_key(
                int.from_bytes(private, "big"), ec.SECP256R1(),
            ).public_key().public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint,
            )
            subject = urlparse(self.subject)
            valid_subject = (
                subject.scheme == "mailto" and "@" in subject.path
            ) or (
                subject.scheme == "https" and bool(subject.hostname)
            )
            configured = (
                len(public) == 65 and public[0] == 4 and len(private) == 32
                and public == derived_public and valid_subject
                and 0 < self.ttl <= 2_419_200 and self.timeout_seconds > 0
                and importlib.util.find_spec("pywebpush") is not None
            )
        except (TypeError, ValueError, OverflowError):
            configured = False
        return {"configured": configured, "public_key": self.public_key if configured else ""}

    def send(self, subscription: dict, payload: dict) -> None:
        if not self.capabilities()["configured"]:
            raise PushDeliveryError("web push is not configured")
        info = {
            "endpoint": subscription["endpoint"],
            "keys": {"p256dh": subscription["p256dh"], "auth": subscription["auth"]},
        }
        try:
            from pywebpush import WebPushException, webpush
            webpush(
                subscription_info=info,
                data=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                vapid_private_key=self.private_key,
                vapid_claims={"sub": self.subject},
                ttl=self.ttl,
                timeout=self.timeout_seconds,
            )
        except ImportError as error:
            raise PushDeliveryError("web push adapter is not installed") from error
        except WebPushException as error:
            status = getattr(getattr(error, "response", None), "status_code", None)
            raise PushDeliveryError(
                "push service rejected delivery" if status else "push service is unreachable",
                expired=status in {404, 410},
            ) from error


__all__ = ["ObjectDbNotificationRepository", "PushDeliveryError", "PyWebPushProvider", "schema_contributions"]

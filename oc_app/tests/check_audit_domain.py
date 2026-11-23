"""Receipts are owner-written, append-only, business-shared, and security-separated.

Nobody can append a receipt from outside: there is no ``audit`` MCP root and
no ``POST /v1/receipts``. The owner of a change records it through the
internal ``ReceiptWriter`` port.
"""
from __future__ import annotations

from storage.activation import OBJECT_DB_SCOPE, temporary_activated_root

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.modules.audit.api import AuditAPI, ReceiptWriter
from oc_app.modules.audit.domain import ReceiptRejected


def check() -> None:
    assert not hasattr(AuditAPI, "append") and not hasattr(OneCreatorChannels, "_audit_work_lease")
    assert [(route.method, route.path) for route in HUMAN_ROUTES if route.channel == "audit_api"] == [
        ("GET", "/v1/receipts"),
    ]
    with temporary_activated_root((OBJECT_DB_SCOPE,), source_digest="audit-domain-test"):
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime().initialize()
        founder_channels = OneCreatorChannels(principal="founder", founder=True)
        writer: ReceiptWriter = founder_channels.audit_api
        founder = founder_channels.caller().ref
        payload = {"receipt_id": "cockpit:test-1", "type": "change", "timestamp": "2026-08-23T00:00:00Z",
                   "actor": "cockpit", "target_refs": ["project://test"], "outcome": "applied",
                   "evidence_refs": ["repo://one-creator/README.md"]}
        created = writer.record(founder, payload)
        assert created["ok"] and not created["deduped"] and created["ref"] == "records://cockpit:test-1"
        assert writer.record(founder, payload)["deduped"]
        assert founder_channels.audit_api.list_receipts()["records"] == [payload | {"schema_version": 1}]
        other_channels = OneCreatorChannels(principal="other")
        assert other_channels.audit_api.list_receipts()["records"] == [payload | {"schema_version": 1}]
        try:
            other_channels.audit_api.record(other_channels.caller().ref, payload)
        except ReceiptRejected:
            pass
        else:
            raise AssertionError("another owner reused a receipt id")
        try:
            writer.record("founder", {**payload, "receipt_id": "cockpit:no-principal"})
        except PermissionError:
            pass
        else:
            raise AssertionError("a receipt owner that is not a principal ref was accepted")
        security = {
            **payload,
            "receipt_id": "account:test-1",
            "target_refs": ["cockpit://account/member-a"],
            "evidence_refs": ["oc-app://account-lifecycle/member-suspended/1"],
        }
        writer.record(founder, security)
        assert founder_channels.audit_api.list_receipts()["records"] == [payload | {"schema_version": 1}]
        assert founder_channels.audit_api.list_security_receipts()["records"] == [security | {"schema_version": 1}]
        try:
            other_channels.audit_api.list_security_receipts()
        except Exception as error:
            assert "permission_required:account.manage" in str(error)
        else:
            raise AssertionError("member read Account security receipts")
        writer.record(founder, {**payload, "evidence_refs": ["https://example.test/a"],
                                "receipt_id": "cockpit:https-evidence"})
        resident = {
            **payload,
            "receipt_id": "resident:create-1",
            "target_refs": ["resident-automation://hermes/daily%2Freconciliation"],
            "evidence_refs": ["oc-app://resident"],
        }
        writer.record(founder, resident)


def main() -> int:
    check()
    print("oc_app Audit: owner-written, append-only, shared business and protected security receipts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

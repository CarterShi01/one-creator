"""Receipts are append-only, business-shared, and security-separated."""
from __future__ import annotations

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts
from storage.activation import OBJECT_DB_SCOPE, temporary_activated_root

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.audit import AuditRole


async def check() -> None:
    with temporary_activated_root((OBJECT_DB_SCOPE,), source_digest="audit-domain-test"):
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime().initialize()
        founder_channels = OneCreatorChannels(principal="founder", founder=True)
        founder = SystemAPI(compile_parts(name="audit-domain", roots=(AuditRole,),
                            channels=founder_channels).disclosure)
        payload = {"receipt_id": "cockpit:test-1", "type": "change", "timestamp": "2026-08-23T00:00:00Z",
                   "actor": "cockpit", "target_refs": ["project://test"], "outcome": "applied",
                   "evidence_refs": ["repo://one-creator/README.md"]}
        created = await founder.invoke("audit/append", payload)
        assert created["ok"] and not created["deduped"] and created["ref"] == "records://cockpit:test-1"
        assert (await founder.invoke("audit/append", payload))["deduped"]
        assert founder_channels.audit_api.list_receipts()["records"] == [payload | {"schema_version": 1}]
        other_channels = OneCreatorChannels(principal="other")
        other = SystemAPI(compile_parts(name="audit-domain-other", roots=(AuditRole,),
                          channels=other_channels).disclosure)
        assert other_channels.audit_api.list_receipts()["records"] == [payload | {"schema_version": 1}]
        try:
            await other.invoke("audit/append", payload)
        except Exception:
            pass
        else:
            raise AssertionError("another owner reused a receipt id")
        security = {
            **payload,
            "receipt_id": "account:test-1",
            "target_refs": ["cockpit://account/member-a"],
            "evidence_refs": ["oc-app://account-lifecycle/member-suspended/1"],
        }
        await founder.invoke("audit/append", security)
        assert founder_channels.audit_api.list_receipts()["records"] == [payload | {"schema_version": 1}]
        assert founder_channels.audit_api.list_security_receipts()["records"] == [security | {"schema_version": 1}]
        try:
            other_channels.audit_api.list_security_receipts()
        except Exception as error:
            assert "permission_required:account.manage" in str(error)
        else:
            raise AssertionError("member read Account security receipts")
        try:
            await founder.invoke("audit/append", {**payload, "evidence_refs": ["https://example.test/a"],
                                                   "receipt_id": "cockpit:bad"})
        except Exception:
            raise AssertionError("valid receipt unexpectedly rejected")
        resident = {
            **payload,
            "receipt_id": "resident:create-1",
            "target_refs": ["resident-automation://hermes/daily%2Freconciliation"],
            "evidence_refs": ["oc-app://resident"],
        }
        await founder.invoke("audit/append", resident)


def main() -> int:
    asyncio.run(check())
    print("oc_app Audit: append-only, shared business and protected security receipts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

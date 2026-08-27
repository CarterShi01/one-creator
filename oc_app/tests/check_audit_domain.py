"""Receipt policy keeps its append-only and owner-scoped contract."""
from __future__ import annotations

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts
from storage.activation import OBJECT_DB_SCOPE, temporary_activated_root

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.audit import AuditRole


async def check() -> None:
    with temporary_activated_root((OBJECT_DB_SCOPE,), source_digest="audit-domain-test"):
        founder_channels = OneCreatorChannels(principal="founder", founder=True)
        founder = SystemAPI(compile_parts(name="audit-domain", roots=(AuditRole,),
                            channels=founder_channels).disclosure)
        payload = {"receipt_id": "cockpit:test-1", "type": "change", "timestamp": "2026-08-23T00:00:00Z",
                   "actor": "cockpit", "target_refs": ["goal://test"], "outcome": "applied",
                   "evidence_refs": ["repo://one-creator/README.md"]}
        created = await founder.invoke("audit/append", payload)
        assert created["ok"] and not created["deduped"] and created["ref"] == "records://cockpit:test-1"
        assert (await founder.invoke("audit/append", payload))["deduped"]
        assert founder_channels.audit_api.list_receipts()["records"] == [payload | {"schema_version": 1}]
        other_channels = OneCreatorChannels(principal="other")
        other = SystemAPI(compile_parts(name="audit-domain-other", roots=(AuditRole,),
                          channels=other_channels).disclosure)
        assert other_channels.audit_api.list_receipts()["records"] == []
        try:
            await other.invoke("audit/append", payload)
        except Exception:
            pass
        else:
            raise AssertionError("another owner reused a receipt id")
        try:
            await founder.invoke("audit/append", {**payload, "evidence_refs": ["https://example.test/a"],
                                                   "receipt_id": "cockpit:bad"})
        except Exception:
            raise AssertionError("valid receipt unexpectedly rejected")


def main() -> int:
    asyncio.run(check())
    print("oc_app Audit: idempotent owner-scoped receipt policy passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

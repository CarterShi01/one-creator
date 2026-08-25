"""Distribution-to-Audit public API adapter."""

from oc_app.modules.audit.api import AuditAPI


class MetadataAuditSink:
    def __init__(self, audit: AuditAPI) -> None:
        self.audit = audit

    def append(self, receipt: dict) -> dict:
        value = dict(receipt)
        owner_ref = str(value.pop("owner_ref"))
        return self.audit.append_owned(owner_ref, value)


__all__ = ["MetadataAuditSink"]

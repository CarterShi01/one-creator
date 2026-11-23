"""Resident evidence delivery; no networking until explicitly configured."""
from __future__ import annotations
import asyncio
import os
import uuid
from pathlib import Path
from .reported import EvidenceOutbox
from .mcp_client import MCPClient


class Reporter:
    def __init__(self, state: Path, instance: str):
        self.outbox = EvidenceOutbox(state / "provider-evidence.sqlite3", "hermes-mock", instance)
        self.provider_id = os.environ.get("HERMES_REPORTED_PROVIDER_ID", "")
        self.url = os.environ.get("OC_MCP_URL", "")
        self.token = os.environ.get("OC_TOKEN", "")
        self.status = "unconfigured" if not all((self.provider_id, self.url, self.token)) else "pending"

    def record(self, kind, subject, facts, *, event_key=None):
        return self.outbox.put(event_key or uuid.uuid4().hex, kind, subject, facts, snapshot=event_key is None)

    async def drain(self):
        while True:
            if not all((self.provider_id, self.url, self.token)):
                self.status = "unconfigured"
            else:
                try:
                    client = MCPClient(self.url, self.token, selection="automation/reports")
                    refs = await asyncio.to_thread(client.report_refs)
                    for _ in range(100):
                        if not await asyncio.to_thread(self.outbox.deliver_one, client, refs, self.provider_id):
                            break
                    self.status = "pending" if self.outbox.pending(1) else "acknowledged"
                except Exception:
                    self.status = "blocked"
            await asyncio.sleep(10)

    def snapshot(self):
        return {"status": self.status, "pending_page_count": len(self.outbox.pending()),
                "protocol": "oc.resident-reports/1"}
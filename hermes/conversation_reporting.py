"""Metadata-only conversation observer for the mock-private native API."""
import asyncio
import json
import os
from pathlib import Path
import urllib.request
from hermes.reporting import Reporter


def record_inventory(reporter, value):
    if not isinstance(value, dict):
        raise ValueError("invalid native session inventory")
    rows = value.get("sessions", value.get("data", []))
    if not isinstance(rows, list):
        raise ValueError("invalid native session rows")
    for row in rows[:1000]:
        if not isinstance(row, dict):
            raise ValueError("invalid native session row")
        ident = str(row.get("id") or row.get("session_id") or "")
        if ident:
            reporter.record("definition", ident, {"definition_id": ident,
                "enabled": True, "state": "configured"})


async def main():
    reporter = Reporter(Path("/state"), "conversation")
    delivery = asyncio.create_task(reporter.drain())
    previous = None
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        while True:
            facts = {"state": "unavailable", "protocol": "mock-private-http"}
            try:
                request = urllib.request.Request("http://hermes-agent:8643/v1/capabilities", headers={
                    "Authorization": "Bearer " + os.environ["HERMES_CONVERSATION_API_KEY"]})
                with opener.open(request, timeout=5) as response:
                    body = response.read(262145)
                    if len(body) > 262144 or not isinstance(json.loads(body), dict):
                        raise ValueError("invalid private capability response")
                # Reachable private API does NOT mean ordinary OC MCP is ready.
                facts = {"state": "reachable", "protocol": "mock-private-http"}
                inventory = urllib.request.Request("http://hermes-agent:8643/api/sessions", headers={
                    "Authorization": "Bearer " + os.environ["HERMES_CONVERSATION_API_KEY"]})
                with opener.open(inventory, timeout=5) as response:
                    raw = response.read(2_000_001)
                    if len(raw) > 2_000_000:
                        raise ValueError("native inventory exceeds limit")
                    value = json.loads(raw)
                # Only IDs leave this private inventory: no title, instruction,
                # latest_message, system prompt, messages endpoint or output.
                record_inventory(reporter, value)
            except Exception:
                pass
            if facts != previous:
                reporter.record("connection", "conversation-api", facts)
                previous = facts
            await asyncio.sleep(15)
    finally:
        delivery.cancel()
        await asyncio.gather(delivery, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
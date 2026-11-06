"""Independent public-protocol test client; no provider runtime dependencies."""
import hashlib
import json
import urllib.request

class MCPError(RuntimeError):
    pass

class MCPClient:
    def __init__(self, url, token, *, selection="resident"):
        self.url, self.token, self.selection = url, token, selection
        self._session_id = None
        self._initialized = False
        self._counter = 0

    def _rpc(self, method, params, *, notification=False):
        self._counter += 1
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            body["id"] = self._counter
        headers = {"Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + self.token, "Contexture-Select": self.selection}
        if method != "initialize":
            headers["MCP-Protocol-Version"] = "2025-03-26"
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        try:
            request = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=headers)
            with opener.open(request, timeout=30) as response:
                if notification:
                    return {}
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise MCPError("response too large")
                if "text/event-stream" in response.headers.get("Content-Type", ""):
                    messages = [json.loads(line[5:]) for line in raw.decode().splitlines()
                                if line.startswith("data:")]
                    payload = next(row for row in messages if row.get("id") == body["id"])
                else:
                    payload = json.loads(raw)
        except Exception as error:
            raise MCPError(type(error).__name__) from None
        result = payload.get("result")
        if payload.get("error") or not isinstance(result, dict) or result.get("isError"):
            raise MCPError("request rejected")
        return result

    def call(self, name, arguments):
        if not self._initialized:
            self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "external-fixture", "version": "1"}})
            self._rpc("notifications/initialized", {}, notification=True)
            self._initialized = True
        return self._rpc("tools/call", {"name": name, "arguments": arguments})

    def invoke(self, ref, arguments):
        return self.call("contexture_invoke", {"ref": ref, "arguments": arguments})

    @staticmethod
    def content(result):
        value = result.get("structuredContent")
        if value is None:
            value = json.loads(next(row["text"] for row in result["content"] if row["type"] == "text"))
        if not isinstance(value, dict) or value.get("ok") is False:
            raise MCPError("invalid result")
        return value

    def report_refs(self):
        root = self.content(self.call("contexture_discover", {}))
        queue = [(r["ref"], ()) for r in root["roles"] if r["name"] == "resident"]
        expected = {("providers", "report-observation"): "capability",
            ("automations", "definitions", "report"): "definition",
            ("automations", "runs", "report"): "run",
            ("connections", "report-observation"): "connection"}
        found = {}
        while queue:
            ref, path = queue.pop(0)
            node = self.content(self.call("contexture_open", {"ref": ref}))
            for tool in node.get("tools", []):
                kind = expected.get((*path, tool["name"]))
                if kind:
                    found[kind] = tool["ref"]
            for role in node.get("roles", []):
                child = (*path, role["name"])
                if any(key[:len(child)] == child for key in expected):
                    queue.append((role["ref"], child))
        if set(found) != set(expected.values()):
            raise MCPError("missing report contracts")
        return found

def report(row, provider_id):
    """Explicit four-contract fixtures, not a native evidence translator."""
    from oc_app.modules.resident.domain import automation_ref, connection_ref, provider_ref, run_ref
    provider = provider_ref(provider_id)
    kind, facts = row["kind"], row["facts"]
    common = dict(provider_ref=provider, observed_at=row["observed_at"],
        evidence_digest=row["digest"], idempotency_key=row["event_id"])
    number = row["sequence"]
    if kind == "capability":
        args = dict(common, generation=number, state=facts.get("state", "ready"), offers=["native.cron"])
        target, stored_kind = provider, "provider"
        payload = dict(schema="oc.resident-provider-observation/1", ref=target,
            **{k: args[k] for k in ("provider_ref", "state", "offers", "evidence_digest", "observed_at")})
    elif kind == "definition":
        target, stored_kind = automation_ref(provider_id, row["subject"]), kind
        definition = dict(name=row["subject"], state="enabled", instruction="",
            trigger={"type": "event", "event_ref": "fixture"}, context_refs=[], output_policy={"mode": "private"})
        args = dict(common, automation_ref=target, generation=number, definition=definition)
        payload = dict(schema="oc.resident-automation/1", ref=target, provider_ref=provider,
            **definition, enabled=True, instruction_available=False, revision=str(number),
            control_mode="agent-reported", supported_actions=["read"],
            evidence_digest=row["digest"], observed_at=row["observed_at"])
    elif kind == "run":
        automation = automation_ref(provider_id, facts["definition_id"])
        target, stored_kind = run_ref(provider_id, facts["definition_id"], row["subject"]), kind
        args = dict(common, automation_ref=automation, run_ref=target, sequence=number,
            state=facts["state"], summary="", result_refs=[], usage={})
        payload = dict(schema="oc.resident-automation-run/1", ref=target,
            **{k: args[k] for k in ("automation_ref", "provider_ref", "state", "summary", "result_refs", "usage", "evidence_digest", "observed_at")},
            output_available=False, supported_actions=["read"])
    else:
        target, stored_kind = connection_ref(provider_id, row["subject"]), kind
        declaration = dict(name=row["subject"], kind="connector", direction="internal", description="")
        args = dict(common, connection_ref=target, generation=number, state="connected", detail_code="", declaration=declaration)
        payload = dict(schema="oc.resident-connection/1", ref=target, provider_ref=provider,
            **declaration, **{k: args[k] for k in ("state", "detail_code", "evidence_digest", "observed_at")},
            control_mode="agent-reported", supported_actions=["read"])
    digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    return args, stored_kind, target, digest
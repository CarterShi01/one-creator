"""External MCP lifecycle, isolation, retry and drift contracts."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

from contexture import Channels

from oc_app.bootstrap.runtime import OcApplicationRuntime
from oc_app.bootstrap.services import ApplicationServices
from oc_app.capabilities.team.external_mcp.binding import McpBinding
from oc_app.capabilities.team.external_mcp.catalog import declared_bindings
from oc_app.capabilities.team.external_mcp.curated import CURATED_BINDINGS
from oc_app.capabilities.team.profiles.human_agent_co_intent import HumanAgentCoIntent
from oc_app.capabilities.team.profiles.windows_vps_operation import WindowsVpsOperation
from oc_app.capabilities.team.tools import allow_lists
from oc_app.capabilities.team.tools import github as github_tools
from oc_app.platform.connectors.agent_gateway import (
    AgentGatewayChannel,
    ExternalToolError,
)


class _Model:
    def __init__(self, value):
        self.value = value

    def model_dump(self, **_options):
        return self.value


class _Session:
    def __init__(self, contract, *, failure=None, result=None):
        self.contract = contract
        self.failure = failure
        self.result = result if result is not None else {"ok": True}
        self.calls = 0

    async def initialize(self):
        return SimpleNamespace(
            protocol_version="gateway-protocol",
            server_info=_Model({"name": "agentgateway", "version": "test"}),
        )

    async def list_tools(self):
        return SimpleNamespace(tools=[_Model(row) for row in self.contract["tools"]])

    async def call_tool(self, name, arguments):
        self.calls += 1
        if self.failure is not None:
            failure, self.failure = self.failure, None
            raise failure
        return {"tool": name, "arguments": arguments, "result": self.result}


def _factory(sessions_by_route):
    @asynccontextmanager
    async def factory(url, _client):
        value = sessions_by_route[url.rsplit("/bindings/", 1)[-1]]
        if isinstance(value, BaseException):
            raise value
        session = value.pop(0) if isinstance(value, list) else value
        yield session
    return factory


def _check_declaration_ownership() -> None:
    """Bindings stay in the capability integration layer, not the Team Module."""

    assert McpBinding.__module__ == "oc_app.capabilities.team.external_mcp.binding"
    bindings = declared_bindings()
    assert set(WindowsVpsOperation.mcp_bindings).isdisjoint(CURATED_BINDINGS)
    assert set(CURATED_BINDINGS).issubset(bindings)
    assert set(HumanAgentCoIntent.mcp_bindings).issubset(bindings)
    lark = next(binding for binding in bindings if binding.binding_id == "lark")
    assert lark.role_ref == "team/info-interaction-officer"
    assert lark.route == "/bindings/lark"
    assert len(lark.load_contract()["tools"]) == 24
    assert set(WindowsVpsOperation.mcp_bindings).issubset(bindings)

    cointent = HumanAgentCoIntent()
    assert {tool.name for tool in cointent.tools} == {
        "contexture_discover",
        "contexture_open",
        "contexture_invoke_read_only",
        "contexture_invoke",
    }
    binding = HumanAgentCoIntent.mcp_bindings[0]
    assert binding.role_ref == "team/HumanAgentCoIntent"
    assert binding.exposure == "native-all"
    assert {tool["name"] for tool in binding.load_contract()["tools"]} == {
        tool.name for tool in cointent.tools
    }

    contract_root = Path(__file__).parents[1] / "capabilities/team/external_mcp/contracts"
    for binding in bindings:
        binding.contract_path.relative_to(contract_root)
        assert binding.contract_path.is_file()


async def _check_channel() -> None:
    bindings = {row.binding_id: row for row in declared_bindings()}
    context7 = bindings["context7"]
    playwright = bindings["playwright"]

    ready = _Session(context7.load_contract())
    isolated = AgentGatewayChannel(
        base_url="http://gateway", bindings=(context7, playwright),
        retry_floor=0.001, retry_ceiling=0.002,
        session_factory=_factory({"context7": ready, "playwright": OSError("leaf offline")}),
    )
    await isolated.open()
    assert isolated.registry.get("context7").state == "ready"
    assert (isolated.registry.get("context7").contract_digest
            == isolated.registry.get("context7").observed_digest)
    assert isolated.registry.get("playwright").state == "unavailable"
    result = await isolated.call(
        "context7", "resolve-library-id", {"query": "x", "libraryName": "x"},
        read_only=True,
    )
    assert result["tool"] == "resolve-library-id"
    await isolated.close()
    assert not isolated._workers

    class _CallResult:
        def __init__(self, value=None):
            self.value = value or {"content": [{"type": "text", "text": "normalized"}]}

        def model_dump(self, **_options):
            return self.value

    class _CallResultSession(_Session):
        def __init__(self, contract, value=None):
            super().__init__(contract)
            self.value = value

        async def call_tool(self, name, arguments):
            self.calls += 1
            return _CallResult(self.value)

    normalized_session = _CallResultSession(context7.load_contract())
    normalized = AgentGatewayChannel(
        base_url="http://gateway", bindings=(context7,),
        retry_floor=0.001, retry_ceiling=0.002,
        session_factory=_factory({"context7": normalized_session}),
    )
    await normalized.open()
    normalized_result = await normalized.call(
        "context7", "resolve-library-id", {"query": "x", "libraryName": "x"},
        read_only=True,
    )
    assert normalized_result["content"][0]["text"] == "normalized"
    await normalized.close()

    protocol_rejection_session = _CallResultSession(context7.load_contract(), {
        "content": [{"type": "text", "text": "request rejected"}],
        "isError": True,
    })
    protocol_rejection = AgentGatewayChannel(
        base_url="http://gateway", bindings=(context7,),
        retry_floor=0.001, retry_ceiling=0.002,
        session_factory=_factory({"context7": protocol_rejection_session}),
    )
    await protocol_rejection.open()
    try:
        await protocol_rejection.call(
            "context7", "resolve-library-id", {"query": "x", "libraryName": "x"},
            read_only=True,
        )
    except ExternalToolError as failure:
        assert failure.code == "upstream_error" and "request rejected" in failure.detail
        assert protocol_rejection_session.calls == 1
    else:
        raise AssertionError("an MCP isError result was accepted as success")
    await protocol_rejection.close()

    lark = bindings["lark"]
    lark_rejection_session = _CallResultSession(lark.load_contract(), {
        "content": [{
            "type": "text",
            "text": '{"errorMessage":"Current user_access_token is invalid or expired","instruction":""}',
        }],
        "isError": False,
        "resultType": "tool",
    })
    lark_rejection = AgentGatewayChannel(
        base_url="http://gateway", bindings=(lark,),
        retry_floor=0.001, retry_ceiling=0.002,
        session_factory=_factory({"lark": lark_rejection_session}),
    )
    await lark_rejection.open()
    try:
        await lark_rejection.call(
            "lark", "calendar_v4_calendar_primary", {"useUAT": True}, read_only=False,
        )
    except ExternalToolError as failure:
        assert failure.code == "upstream_error" and "invalid or expired" in failure.detail
        assert lark_rejection_session.calls == 1
    else:
        raise AssertionError("a Lark API rejection was accepted as success")
    await lark_rejection.close()

    first = _Session(context7.load_contract(), failure=ConnectionError("Bearer secret-value"))
    second = _Session(context7.load_contract())
    retrying = AgentGatewayChannel(
        base_url="http://gateway", bindings=(context7,),
        retry_floor=0.001, retry_ceiling=0.002,
        session_factory=_factory({"context7": [first, second]}),
    )
    await retrying.open()
    result = await asyncio.wait_for(retrying.call(
        "context7", "resolve-library-id", {"query": "x", "libraryName": "x"},
        read_only=True,
    ), timeout=1)
    assert result["tool"] == "resolve-library-id" and first.calls == second.calls == 1
    assert "secret-value" not in (retrying.registry.get("context7").error or "")
    await retrying.close()

    write = _Session(context7.load_contract(), failure=ConnectionError("disconnected"))
    outcome = AgentGatewayChannel(
        base_url="http://gateway", bindings=(context7,),
        retry_floor=1, retry_ceiling=1,
        session_factory=_factory({"context7": write}),
    )
    await outcome.open()
    try:
        await outcome.call(
            "context7", "resolve-library-id", {"query": "x", "libraryName": "x"},
            read_only=False,
        )
    except ExternalToolError as failure:
        assert failure.code == "outcome_unknown" and write.calls == 1
    else:
        raise AssertionError("write with unknown outcome was accepted or replayed")
    await outcome.close()

    changed = context7.load_contract()
    changed = {**changed, "tools": [dict(row) for row in changed["tools"]]}
    changed["tools"][0]["description"] += " changed"
    drift = AgentGatewayChannel(
        base_url="http://gateway", bindings=(context7,),
        retry_floor=1, retry_ceiling=1,
        session_factory=_factory({"context7": _Session(changed)}),
    )
    await drift.open()
    assert drift.registry.get("context7").state == "contract-drift"
    try:
        await drift.ensure_ready("context7")
    except ExternalToolError as failure:
        assert failure.code == "contract_drift"
    else:
        raise AssertionError("drifted binding became callable")
    await drift.close()

    first_drift_call = _Session(
        context7.load_contract(), failure=ConnectionError("reconnect before drift"),
    )
    retry_then_drift = AgentGatewayChannel(
        base_url="http://gateway", bindings=(context7,),
        retry_floor=0.001, retry_ceiling=0.002,
        session_factory=_factory({"context7": [first_drift_call, _Session(changed)]}),
    )
    await retry_then_drift.open()
    try:
        await asyncio.wait_for(retry_then_drift.call(
            "context7", "resolve-library-id", {"query": "x", "libraryName": "x"},
            read_only=True,
        ), timeout=1)
    except ExternalToolError as failure:
        assert failure.code == "contract_drift"
    else:
        raise AssertionError("a pending retry survived terminal contract drift")
    await retry_then_drift.close()


async def _check_runtime_composition() -> None:
    assert not issubclass(ApplicationServices, Channels)
    events = []

    class Gateway:
        @asynccontextmanager
        async def lifespan(self):
            events.append("open")
            yield self
            events.append("close")

    class PlanRefresher:
        @asynccontextmanager
        async def lifespan(self):
            events.append("plan-open")
            yield self
            events.append("plan-close")

    services = object()
    runtime = OcApplicationRuntime(
        services=services, gateway=Gateway(), plan_lease_refresher=PlanRefresher(),
    )
    async with runtime.lifespan() as opened:
        assert opened.services is services
        assert events == ["open", "plan-open"]
    assert events == ["open", "plan-open", "plan-close", "close"]


async def _check_github_curated_adapter() -> None:
    """The stable OC tools must target the frozen current GitHub wire contract."""

    binding = next(row for row in declared_bindings() if row.binding_id == "github-mcp")
    contract_names = {row["name"] for row in binding.load_contract()["tools"]}
    granted_names = {
        name
        for per_connector in allow_lists().values()
        for name in per_connector.get("github-mcp", ())
    }
    assert granted_names <= contract_names

    calls = []

    class Gateway:
        async def call(self, binding_id, operation, arguments, *, read_only=False):
            calls.append((binding_id, operation, arguments, read_only))
            return {"ok": True}

    original = github_tools.agent_gateway
    github_tools.agent_gateway = lambda _tool: Gateway()
    try:
        await github_tools.ReadPullRequest().invoke("one-creator/oc", 7)
        assert calls.pop() == (
            "github-mcp", "pull_request_read",
            {"owner": "one-creator", "repo": "oc", "method": "get", "pullNumber": 7},
            True,
        )

        await github_tools.ListWorkflowJobs().invoke("one-creator/oc", 42)
        assert calls.pop()[1:3] == (
            "actions_list",
            {"owner": "one-creator", "repo": "oc", "method": "list_workflow_jobs", "resource_id": "42"},
        )

        await github_tools.OpenIssue().invoke(
            "one-creator/oc", "Regression", labels="bug, urgent",
        )
        assert calls.pop()[1:3] == (
            "issue_write",
            {"owner": "one-creator", "repo": "oc", "method": "create", "title": "Regression", "labels": ["bug", "urgent"]},
        )

        await github_tools.SearchCode().invoke("AgentGatewayChannel", "one-creator/oc")
        assert calls.pop()[2] == {"query": "AgentGatewayChannel repo:one-creator/oc"}

        await github_tools.ListIssues().invoke("one-creator/oc", "closed", "bug")
        assert calls.pop()[2] == {
            "owner": "one-creator", "repo": "oc", "state": "CLOSED", "labels": ["bug"],
        }

        try:
            await github_tools.ReadIssue().invoke("missing-owner", 1)
        except ValueError as failure:
            assert "owner/name" in str(failure)
        else:
            raise AssertionError("invalid repository identity reached the gateway")
    finally:
        github_tools.agent_gateway = original


def main() -> int:
    _check_declaration_ownership()
    asyncio.run(_check_channel())
    asyncio.run(_check_runtime_composition())
    asyncio.run(_check_github_curated_adapter())
    print("external tools: sessions, retry, drift, runtime and GitHub adapter pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

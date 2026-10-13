"""One OC-side lifecycle manager for every centralized external MCP route."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
import random
import re
from typing import Any, AsyncIterator, Callable, Iterable

from contexture import Channels
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .contracts import GatewayBinding, tool_contract_digest
from .errors import ExternalToolError
from .status import BindingStatus, ExternalToolStatusRegistry, now


_SECRET = re.compile(r"(?i)(authorization|bearer|token|cookie)([=: ]+)[^ ,;]+")


def _safe_error(failure: BaseException) -> str:
    message = str(failure).replace("\n", " ").strip()
    message = _SECRET.sub(r"\1\2[redacted]", message)
    return (message or type(failure).__name__)[:500]


def _wire_result(value: Any) -> Any:
    """Return a transport-neutral result for Contexture's JSON tool surface."""

    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return dump(mode="json", by_alias=True, exclude_none=True)
    return value


def _tool_failure(binding_id: str, value: Any) -> str | None:
    """Recognize deterministic MCP/leaf rejections without reconnecting.

    MCP tool failures are returned as CallToolResult values rather than raised by
    the client SDK.  The pinned Lark leaf also reports API rejections as a JSON
    ``errorMessage`` while leaving the protocol ``isError`` flag false.
    """

    if not isinstance(value, dict):
        return None
    content = value.get("content")
    texts = [
        str(item.get("text", ""))
        for item in content
        if isinstance(item, dict) and item.get("type") == "text"
    ] if isinstance(content, list) else []
    if value.get("isError"):
        return _safe_error(RuntimeError(" ".join(texts) or "upstream tool rejected the call"))
    if binding_id != "lark" or len(texts) != 1:
        return None
    try:
        payload = json.loads(texts[0])
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("errorMessage"), str):
        return None
    message = payload["errorMessage"].strip()
    return _safe_error(RuntimeError(message)) if message else None


@dataclass(slots=True)
class _Invocation:
    tool: str
    arguments: dict[str, Any]
    read_only: bool
    future: asyncio.Future[Any]
    attempt: int = 0


@asynccontextmanager
async def _mcp_session(url: str, client: httpx2.AsyncClient) -> AsyncIterator[ClientSession]:
    async with streamable_http_client(url, http_client=client) as (read, write):
        async with ClientSession(read, write) as session:
            yield session


class AgentGatewayChannel(Channels):
    """Maintain one independent MCP worker/session per declared binding.

    A worker owns and closes its own AnyIO-backed MCP context in the same task.
    Calls are serialized per stateful MCP session, while different bindings run
    independently.  This avoids a global lock and preserves UI/browser ordering.
    """

    def __init__(self, *, base_url: str, bindings: Iterable[GatewayBinding],
                 token: str = "", retry_floor: float = 1.0,
                 retry_ceiling: float = 30.0,
                 startup_timeout: float = 5.0,
                 registry: ExternalToolStatusRegistry | None = None,
                 session_factory: Callable[[str, httpx2.AsyncClient], Any] = _mcp_session) -> None:
        self.base_url = base_url.rstrip("/")
        self.bindings = {binding.binding_id: binding for binding in bindings}
        self.registry = registry or ExternalToolStatusRegistry(self.bindings.values())
        self._token = token
        self._retry_floor = retry_floor
        self._retry_ceiling = retry_ceiling
        self._startup_timeout = startup_timeout
        self._session_factory = session_factory
        self._client: httpx2.AsyncClient | None = None
        self._queues: dict[str, asyncio.Queue[_Invocation]] = {}
        self._workers: dict[str, asyncio.Task[None]] = {}
        self._initial: dict[str, asyncio.Event] = {}
        self._closing = False

    async def open(self) -> None:
        self._closing = False
        headers = {"Authorization": "Bearer " + self._token} if self._token else {}
        self._client = httpx2.AsyncClient(headers=headers, timeout=60)
        if not self.base_url:
            at = now()
            for binding_id in self.bindings:
                self.registry.update(
                    binding_id, state="unavailable", last_failure=at,
                    error="OC_GATEWAY_URL is not configured",
                )
            return
        for binding_id in self.bindings:
            queue: asyncio.Queue[_Invocation] = asyncio.Queue()
            event = asyncio.Event()
            self._queues[binding_id] = queue
            self._initial[binding_id] = event
            self._workers[binding_id] = asyncio.create_task(
                self._worker(binding_id, queue, event),
                name=f"oc-agentgateway-{binding_id}",
            )
        if self._initial:
            try:
                async with asyncio.timeout(self._startup_timeout):
                    await asyncio.gather(*(event.wait() for event in self._initial.values()))
            except TimeoutError:
                # Workers retain ownership of their connections and continue
                # warming. Core OC startup is never held hostage by a slow
                # external endpoint.
                return

    async def close(self) -> None:
        self._closing = True
        workers = tuple(self._workers.values())
        for worker in workers:
            worker.cancel()
        if workers:
            await asyncio.gather(*workers, return_exceptions=True)
        failure = ExternalToolError("gateway_unavailable", "gateway", "OC runtime is closing")
        for queue in self._queues.values():
            while not queue.empty():
                command = queue.get_nowait()
                if not command.future.done():
                    command.future.set_exception(failure)
        self._workers.clear()
        self._queues.clear()
        self._initial.clear()
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def statuses(self) -> tuple[BindingStatus, ...]:
        return self.registry.rows()

    async def ensure_ready(self, binding_id: str) -> BindingStatus:
        if binding_id not in self.bindings:
            raise ExternalToolError("binding_unknown", binding_id, "binding is not declared")
        status = self.registry.get(binding_id)
        if status.state == "ready":
            return status
        if status.state == "contract-drift":
            raise ExternalToolError("contract_drift", binding_id, status.error or "contract changed")
        raise ExternalToolError(
            "gateway_unavailable" if not self.base_url else "target_unavailable",
            binding_id,
            status.error or f"binding state is {status.state}",
        )

    async def call(self, binding_id: str, tool: str,
                   arguments: dict[str, Any], *, read_only: bool = False) -> Any:
        await self.ensure_ready(binding_id)
        binding = self.bindings[binding_id]
        contract = binding.load_contract()
        declared = {str(item["name"]): item for item in contract["tools"]}
        if tool not in declared:
            raise ExternalToolError("tool_not_found", binding_id, f"tool {tool!r} is not contracted")
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Any] = loop.create_future()
        await self._queues[binding_id].put(_Invocation(
            tool=tool, arguments=dict(arguments), read_only=read_only, future=future,
        ))
        return await future

    @staticmethod
    def _reject_pending(queue: asyncio.Queue[_Invocation],
                        retry_command: _Invocation | None,
                        failure: ExternalToolError) -> None:
        """Finish calls accepted before a terminal contract-drift observation."""

        pending = [retry_command] if retry_command is not None else []
        while not queue.empty():
            pending.append(queue.get_nowait())
        for command in pending:
            if command is not None and not command.future.done():
                command.future.set_exception(failure)

    async def _worker(self, binding_id: str, queue: asyncio.Queue[_Invocation],
                      initial: asyncio.Event) -> None:
        binding = self.bindings[binding_id]
        delay = self._retry_floor
        retry_command: _Invocation | None = None
        while not self._closing:
            self.registry.update(binding_id, state="warming", error=None, next_retry=None)
            try:
                assert self._client is not None
                async with self._session_factory(
                    self.base_url + binding.route, self._client,
                ) as session:
                    initialized = await session.initialize()
                    listed = await session.list_tools()
                    observed = {
                        "protocolVersion": initialized.protocol_version,
                        "serverInfo": initialized.server_info.model_dump(
                            mode="json", by_alias=True, exclude_none=True),
                        "tools": [item.model_dump(
                            mode="json", by_alias=True, exclude_none=True,
                        ) for item in listed.tools],
                    }
                    observed_digest = tool_contract_digest(observed)
                    expected = tool_contract_digest(binding.load_contract())
                    if observed_digest != expected:
                        at = now()
                        failure = ExternalToolError(
                            "contract_drift", binding_id,
                            "runtime tools/list does not match the frozen contract",
                        )
                        self.registry.update(
                            binding_id, state="contract-drift",
                            observed_tool_count=len(listed.tools),
                            observed_digest=observed_digest,
                            last_initialized=at, last_failure=at,
                            error="runtime tools/list does not match the frozen contract",
                        )
                        self._reject_pending(queue, retry_command, failure)
                        retry_command = None
                        initial.set()
                        await asyncio.sleep(self._retry_ceiling)
                        continue
                    at = now()
                    self.registry.update(
                        binding_id, state="ready", observed_tool_count=len(listed.tools),
                        observed_digest=observed_digest, last_initialized=at,
                        last_success=at, error=None, next_retry=None,
                    )
                    initial.set()
                    delay = self._retry_floor
                    while not self._closing:
                        command = retry_command or await queue.get()
                        retry_command = None
                        if command.future.cancelled():
                            continue
                        try:
                            result = await session.call_tool(command.tool, command.arguments)
                            self.registry.update(binding_id, state="ready", last_success=now(), error=None)
                            wire_result = _wire_result(result)
                            rejection = _tool_failure(binding_id, wire_result)
                            if not command.future.done():
                                if rejection is None:
                                    command.future.set_result(wire_result)
                                else:
                                    command.future.set_exception(ExternalToolError(
                                        "upstream_error", binding_id, rejection,
                                    ))
                        except asyncio.CancelledError:
                            raise
                        except BaseException as failure:
                            at = now()
                            self.registry.update(
                                binding_id, state="degraded", last_failure=at,
                                error=_safe_error(failure),
                            )
                            if command.read_only and command.attempt == 0:
                                command.attempt += 1
                                retry_command = command
                            elif not command.future.done():
                                code = "upstream_error" if command.read_only else "outcome_unknown"
                                command.future.set_exception(ExternalToolError(
                                    code, binding_id, _safe_error(failure),
                                ))
                            break
            except asyncio.CancelledError:
                break
            except BaseException as failure:
                at = now()
                retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
                self.registry.update(
                    binding_id, state="unavailable", last_failure=at,
                    error=_safe_error(failure), next_retry=retry_at.isoformat(),
                )
                initial.set()
            if not self._closing:
                await asyncio.sleep(delay + random.random() * min(delay * 0.2, 1.0))
                delay = min(self._retry_ceiling, max(self._retry_floor, delay * 2))


def configured_channel(*, bindings: Iterable[GatewayBinding],
                       registry: ExternalToolStatusRegistry | None = None) -> AgentGatewayChannel:
    return AgentGatewayChannel(
        base_url=os.environ.get("OC_GATEWAY_URL", "").strip(),
        token=os.environ.get("OC_GATEWAY_TOKEN", "").strip(),
        bindings=bindings,
        registry=registry,
    )


__all__ = ["AgentGatewayChannel", "configured_channel"]

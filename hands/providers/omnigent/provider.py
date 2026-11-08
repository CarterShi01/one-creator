"""Omnigent public HTTP API anti-corruption adapter.

The adapter never persists transcript/items, filesystem, terminal, credentials,
or absolute workspace data.  A caller may explicitly request a bounded,
sanitized live progress projection; Omnigent remains the authority for every
item and elicitation.
"""

from __future__ import annotations

import json
import math
import os
import re
import socket
import stat
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from ...control.domain import (
    RuntimeAgentView,
    RuntimeCapabilities,
    RuntimeCreateIntent,
    RuntimeHarnessView,
    RuntimeHostView,
    RuntimeProviderInvalidResponse,
    RuntimeProviderNotFound,
    RuntimeProviderRejected,
    RuntimeProviderUnauthorized,
    RuntimeProviderUnavailable,
    RuntimeSessionQuery,
    RuntimeSessionItemView,
    RuntimeSessionUsageView,
    RuntimeSessionView,
    RuntimeElicitationChoiceView,
    RuntimeElicitationQuestionView,
    RuntimeElicitationView,
)

_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_INVENTORY = 200
_OPAQUE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$")
_HARNESS_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:._~-]{0,127}$")
Transport = Callable[[str, str, dict[str, str], float], tuple[int, bytes]]
ControlTransport = Callable[[str, str, dict[str, str], float, bytes | None], tuple[int, bytes]]
_MACHINE_TOKEN_LOCK = threading.Lock()
_MACHINE_TOKEN_CACHE: dict[tuple[str, str], tuple[str, float]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _clean_url(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("Omnigent Server URL must be absolute http(s)")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("Omnigent Server URL must not contain credentials, query, or fragment")
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


def _default_transport(method: str, url: str, headers: dict[str, str], timeout: float) -> tuple[int, bytes]:
    request = Request(url, method=method, headers=headers)
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - URL is validated config
        body = response.read(_MAX_RESPONSE_BYTES + 1)
        return int(response.status), body


def _default_control_transport(method: str, url: str, headers: dict[str, str], timeout: float,
                               body: bytes | None) -> tuple[int, bytes]:
    request = Request(url, method=method, headers=headers, data=body)
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - validated config URL
        payload = response.read(_MAX_RESPONSE_BYTES + 1)
        return int(response.status), payload


def _text(value: object, *, maximum: int = 256) -> str | None:
    if value is None:
        return None
    result = str(value).strip()
    return result[:maximum] or None


def _opaque_ref(value: object) -> str | None:
    """Accept a complete upstream identity or reject it; never truncate ids."""
    if not isinstance(value, str):
        return None
    result = value.strip()
    return result if _OPAQUE_REF.fullmatch(result) else None


def _harness_ref(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    result = value.strip()
    return result if _HARNESS_REF.fullmatch(result) else None


def _integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _boolean(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _usage_integer(value: object, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuntimeProviderInvalidResponse(
            f"Omnigent Session usage {field} is invalid"
        )
    return value


def _usage_cost(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeProviderInvalidResponse("Omnigent Session usage cost is invalid")
    result = float(value)
    if result < 0 or not math.isfinite(result):
        raise RuntimeProviderInvalidResponse("Omnigent Session usage cost is invalid")
    return result


_HARNESS_READINESS = {"binary-missing", "needs-auth", "version-too-low"}


def _harness_readiness(value: object) -> dict[str, bool | str] | None:
    if not isinstance(value, dict):
        return None
    result: dict[str, bool | str] = {}
    for raw_key, raw_state in list(value.items())[:_MAX_INVENTORY]:
        key = _harness_ref(raw_key)
        if key is None:
            continue
        if isinstance(raw_state, bool):
            result[key] = raw_state
        elif isinstance(raw_state, str) and raw_state in _HARNESS_READINESS:
            result[key] = raw_state
    return dict(sorted(result.items()))


def _harness_ids(value: object) -> tuple[str, ...]:
    readiness = _harness_readiness(value)
    if readiness is not None:
        # Only a literal true is runnable. False and structured reasons are
        # useful diagnostics but must never become scheduler capacity.
        return tuple(key for key, state in readiness.items() if state is True)
    if not isinstance(value, list):
        return ()
    result: list[str] = []
    for item in value[:_MAX_INVENTORY]:
        raw = item.get("id") if isinstance(item, dict) else item
        text = _harness_ref(raw)
        if text is None:
            continue
        if text not in result:
            result.append(text)
    return tuple(result)


class DisabledHandsProvider:
    name = "disabled"

    def capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            provider=self.name, availability="disabled", observed_at=_now(),
            detail="OC_HANDS_PROVIDER is disabled",
        )

    def list_hosts(self) -> list[RuntimeHostView]:
        return []

    def list_agents(self) -> list[RuntimeAgentView]:
        return []

    def get_host(self, ref: str) -> RuntimeHostView:
        raise RuntimeProviderNotFound(f"runtime provider is disabled: {ref}")

    def list_harnesses(self, host_ref: str | None = None) -> list[RuntimeHarnessView]:
        return []

    def list_sessions(self, query: RuntimeSessionQuery) -> tuple[list[RuntimeSessionView], str | None]:
        return [], None

    def get_session(self, ref: str) -> RuntimeSessionView:
        raise RuntimeProviderNotFound(f"runtime provider is disabled: {ref}")

    def set_session_archived(self, ref: str, archived: bool) -> RuntimeSessionView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def set_session_collaboration_mode(self, ref: str, mode: str) -> RuntimeSessionView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def get_session_usage(self, ref: str) -> RuntimeSessionUsageView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def get_session_items(self, ref: str, *, after: str | None = None,
                          limit: int = 20) -> tuple[list[RuntimeSessionItemView], str | None]:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def get_pending_elicitations(self, ref: str) -> list[RuntimeElicitationView]:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def send_session_message(self, ref: str, message: str, *, delivery_key: str,
                             interrupt: bool = False) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def resolve_elicitation(self, ref: str, elicitation_ref: str, *, action: str,
                            content: dict | None = None) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def interrupt_session(self, ref: str) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def stop_session(self, ref: str) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def find_session_by_intent(self, intent_digest: str) -> RuntimeSessionView | None:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def create_session(self, intent: RuntimeCreateIntent,
                       intent_digest: str) -> RuntimeSessionView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def ensure_initial_message(self, session_ref: str, message: str,
                               delivery_key: str) -> bool:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

class OmnigentHandsProvider:
    """Bounded read adapter for Omnigent's documented v1 endpoints."""

    name = "omnigent"

    def __init__(self, base_url: str, token: str | Callable[[], str | None] | None = None,
                 *, timeout: float = 5.0, transport: Transport | None = None,
                 control_transport: ControlTransport | None = None,
                 clock: Callable[[], str] = _now) -> None:
        self.base_url = _clean_url(base_url)
        self._token = token
        self.timeout = max(0.1, min(float(timeout), 30.0))
        self._transport = transport or _default_transport
        self._control_transport = control_transport or _default_control_transport
        self._clock = clock

    def _bearer(self) -> str | None:
        value = self._token() if callable(self._token) else self._token
        if value is None:
            return None
        token = str(value).strip()
        if not token or len(token) > 16_384:
            raise RuntimeProviderUnavailable(
                "Omnigent runtime credential has an invalid value"
            )
        return token

    def _request(self, path: str, params: dict[str, object] | None = None, *,
                 method: str = "GET", body: dict | None = None) -> Any:
        query = urlencode({key: value for key, value in (params or {}).items() if value is not None})
        url = f"{self.base_url}{path}" + (f"?{query}" if query else "")
        headers = {"Accept": "application/json", "User-Agent": "one-creator-runtime/1"}
        token = self._bearer()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        encoded = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            headers["X-Omnigent-Client"] = "oc-app"
            encoded = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        raw = self._request_bytes(
            method, url, headers, encoded,
            use_inventory_transport=method == "GET" and body is None,
        )
        try:
            return json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RuntimeProviderInvalidResponse("Omnigent returned invalid JSON") from error

    def _request_bytes(self, method: str, url: str, headers: dict[str, str],
                       body: bytes | None, *, use_inventory_transport: bool = False) -> bytes:
        try:
            if use_inventory_transport:
                status, raw = self._transport(method, url, headers, self.timeout)
            else:
                status, raw = self._control_transport(method, url, headers, self.timeout, body)
        except HTTPError as error:
            status = error.code
            raw = b""
        except (URLError, TimeoutError, socket.timeout, OSError) as error:
            raise RuntimeProviderUnavailable(
                f"Omnigent Server is unreachable ({type(error).__name__})"
            ) from error
        if status in {401, 403}:
            raise RuntimeProviderUnauthorized("Omnigent rejected the runtime credential")
        if status == 404:
            raise RuntimeProviderNotFound("Omnigent runtime object was not found")
        if status in {400, 409, 422}:
            raise RuntimeProviderRejected(f"Omnigent rejected the runtime operation (HTTP {status})")
        if status < 200 or status >= 300:
            raise RuntimeProviderUnavailable(f"Omnigent returned HTTP {status}")
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise RuntimeProviderInvalidResponse("Omnigent response exceeded the inventory limit")
        return bytes(raw)

    def capabilities(self) -> RuntimeCapabilities:
        observed_at = self._clock()
        # A delegated Runtime workload only needs the sessions surface.
        # `/api/version` is not part of that least-privilege allow-list;
        # the exact build is pinned by the provider-local source.lock.yaml instead.
        payload = self._request("/health")
        if not isinstance(payload, dict) or payload.get("status") != "ok":
            raise RuntimeProviderInvalidResponse("Omnigent health response is not ok")
        return RuntimeCapabilities(
            provider=self.name,
            availability="available",
            observed_at=observed_at,
            inventory=("agents", "hosts", "harnesses", "sessions", "session"),
            # Upstream also has fork, but OC does not advertise it as a safe
            # managed control until the fork path has the same durable
            # idempotency/orphan-adoption fence as create.
            control=(
                "create", "message", "elicitation", "interrupt", "stop", "archive",
                "collaboration_mode",
            ),
            stream=("sse-session", "websocket-host", "websocket-terminal"),
            upstream_version=None,
            detail="OC creates registered-Agent Sessions; Omnigent owns their lifecycle",
        )

    def list_agents(self) -> list[RuntimeAgentView]:
        observed_at = self._clock()
        payload = self._request("/v1/agents")
        rows = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or len(rows) > _MAX_INVENTORY:
            raise RuntimeProviderInvalidResponse("Omnigent Agent inventory has an invalid shape")
        result: list[RuntimeAgentView] = []
        for raw in rows:
            item = raw if isinstance(raw, dict) else {}
            ref = _opaque_ref(item.get("id"))
            if not ref:
                raise RuntimeProviderInvalidResponse("Omnigent Agent is missing its id")
            result.append(RuntimeAgentView(
                provider=self.name, ref=ref,
                name=_text(item.get("name"), maximum=200),
                harness=_harness_ref(item.get("harness") or item.get("executor_kind")),
                observed_at=observed_at,
            ))
        return result

    def _host(self, raw: object, observed_at: str) -> RuntimeHostView:
        item = raw if isinstance(raw, dict) else {}
        ref = _opaque_ref(item.get("host_id") or item.get("id"))
        if not ref:
            raise RuntimeProviderInvalidResponse("Omnigent host is missing its id")
        status = _text(item.get("status"), maximum=64) or "unknown"
        online = _boolean(item.get("online"))
        if online is None and status != "unknown":
            online = status.lower() == "online"
        raw_harnesses = item.get("configured_harnesses")
        return RuntimeHostView(
            provider=self.name,
            ref=ref,
            name=_text(item.get("name"), maximum=200),
            status=status,
            online=online,
            sandbox_provider=_text(item.get("sandbox_provider"), maximum=128),
            configured_harnesses=_harness_ids(raw_harnesses),
            observed_at=observed_at,
            harness_readiness=_harness_readiness(raw_harnesses),
        )

    def list_hosts(self) -> list[RuntimeHostView]:
        observed_at = self._clock()
        payload = self._request("/v1/hosts")
        rows = payload.get("hosts") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise RuntimeProviderInvalidResponse("Omnigent host inventory has an invalid shape")
        if len(rows) > _MAX_INVENTORY:
            raise RuntimeProviderInvalidResponse("Omnigent host inventory exceeds the OC bound")
        return [self._host(item, observed_at) for item in rows]

    def get_host(self, ref: str) -> RuntimeHostView:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime host ref is invalid")
        host = self._host(self._request(f"/v1/hosts/{quote(ref, safe='')}"), self._clock())
        if host.ref != ref:
            raise RuntimeProviderInvalidResponse("Omnigent Host response id did not match")
        return host

    def list_harnesses(self, host_ref: str | None = None) -> list[RuntimeHarnessView]:
        observed_at = self._clock()
        payload = self._request("/v1/harnesses")
        rows = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise RuntimeProviderInvalidResponse("Omnigent harness inventory has an invalid shape")
        if len(rows) > _MAX_INVENTORY:
            raise RuntimeProviderInvalidResponse("Omnigent harness inventory exceeds the OC bound")
        allowed: set[str] | None = None
        if host_ref:
            allowed = set(self.get_host(host_ref).configured_harnesses)
        result: list[RuntimeHarnessView] = []
        for raw in rows:
            item = raw if isinstance(raw, dict) else {}
            ref = _harness_ref(item.get("id"))
            if not ref:
                raise RuntimeProviderInvalidResponse("Omnigent harness is missing its id")
            if allowed is not None and ref not in allowed:
                continue
            capabilities = item.get("capabilities") if isinstance(item.get("capabilities"), dict) else {}
            result.append(RuntimeHarnessView(
                provider=self.name,
                ref=ref,
                label=_text(item.get("label"), maximum=200),
                host_ref=host_ref,
                integration_mode=_text(capabilities.get("integration_mode"), maximum=64),
                elicitation=_text(capabilities.get("elicitation"), maximum=64),
                resume=_text(capabilities.get("resume"), maximum=64),
                auth=_text(capabilities.get("auth"), maximum=64),
                interrupt=_boolean(capabilities.get("interrupt")),
                subagents=_boolean(capabilities.get("subagents")),
                observed_at=observed_at,
            ))
        return result

    def _session(self, raw: object, observed_at: str) -> RuntimeSessionView:
        item = raw if isinstance(raw, dict) else {}
        ref = _opaque_ref(item.get("id"))
        if not ref:
            raise RuntimeProviderInvalidResponse("Omnigent session is missing its id")
        raw_pending = item.get("pending_elicitations")
        pending_refs: list[str] = []
        if isinstance(raw_pending, list):
            for raw_elicitation in raw_pending[:256]:
                if not isinstance(raw_elicitation, dict):
                    continue
                elicitation_ref = _opaque_ref(
                    raw_elicitation.get("elicitation_id") or raw_elicitation.get("id")
                )
                if elicitation_ref and elicitation_ref not in pending_refs:
                    pending_refs.append(elicitation_ref)
        pending = item.get("pending_elicitations_count")
        if pending is None and isinstance(raw_pending, list):
            pending = len(raw_pending)
        labels = item.get("labels") if isinstance(item.get("labels"), dict) else {}
        collaboration_mode = _text(
            item.get("collaboration_mode")
            or labels.get("omnigent.codex_native.collaboration_mode"),
            maximum=32,
        )
        return RuntimeSessionView(
            provider=self.name,
            ref=ref,
            title=_text(item.get("title"), maximum=200),
            status=_text(item.get("status"), maximum=64) or "unknown",
            agent_ref=_opaque_ref(item.get("agent_id")),
            agent_name=_text(item.get("agent_name"), maximum=200),
            harness=_harness_ref(item.get("harness")),
            host_ref=_opaque_ref(item.get("host_id")),
            runner_ref=_opaque_ref(item.get("runner_id")),
            runner_online=_boolean(item.get("runner_online")),
            host_online=_boolean(item.get("host_online")),
            archived=_boolean(item.get("archived")) is True,
            parent_ref=_opaque_ref(item.get("parent_session_id")),
            root_ref=_opaque_ref(item.get("root_conversation_id")),
            provider_project_ref=_opaque_ref(item.get("project_id")),
            workspace_fingerprint=RuntimeSessionView.fingerprint_workspace(
                item.get("workspace")
            ),
            pending_elicitations=min(10_000, max(0, _integer(pending) or 0)),
            pending_elicitation_refs=tuple(pending_refs),
            collaboration_mode=collaboration_mode,
            created_at=_integer(item.get("created_at")),
            updated_at=_integer(item.get("updated_at")),
            observed_at=observed_at,
        )

    def list_sessions(self, query: RuntimeSessionQuery) -> tuple[list[RuntimeSessionView], str | None]:
        observed_at = self._clock()
        payload = self._request("/v1/sessions", {
            "limit": query.limit,
            "after": query.cursor,
            "include_archived": str(query.include_archived).lower(),
            "kind": query.kind,
            "project": query.provider_project_ref,
            "sort_by": "updated_at",
            "order": "desc",
        })
        rows = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or len(rows) > query.limit:
            raise RuntimeProviderInvalidResponse("Omnigent session inventory has an invalid page")
        has_more = payload.get("has_more")
        if not isinstance(has_more, bool):
            raise RuntimeProviderInvalidResponse("Omnigent session inventory has invalid pagination")
        next_cursor = _text(payload.get("last_id"), maximum=256) if has_more else None
        if has_more and not next_cursor:
            raise RuntimeProviderInvalidResponse("Omnigent session inventory cursor is missing")
        sessions = [self._session(item, observed_at) for item in rows]
        if len({item.ref for item in sessions}) != len(sessions):
            raise RuntimeProviderInvalidResponse("Omnigent session inventory contains duplicate ids")
        return sessions, next_cursor

    def get_session(self, ref: str) -> RuntimeSessionView:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        # include_items=false is a security and bounded-read invariant, not an optimization.
        payload = self._request(f"/v1/sessions/{quote(ref, safe='')}", {
            "include_items": "false", "include_liveness": "true", "refresh_state": "false",
        })
        session = self._session(payload, self._clock())
        if session.ref != ref:
            raise RuntimeProviderInvalidResponse("Omnigent Session response id did not match")
        return session

    def set_session_archived(self, ref: str, archived: bool) -> RuntimeSessionView:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        payload = self._request(
            f"/v1/sessions/{quote(ref, safe='')}", method="PATCH",
            body={"archived": bool(archived)},
        )
        session = self._session(payload, self._clock())
        if session.ref != ref or session.archived is not bool(archived):
            raise RuntimeProviderInvalidResponse(
                "Omnigent Session archive acknowledgement did not match"
            )
        return session

    def set_session_collaboration_mode(self, ref: str, mode: str) -> RuntimeSessionView:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        selected = str(mode or "").strip().lower()
        if selected not in {"default", "plan"}:
            raise ValueError("runtime collaboration mode must be default or plan")
        payload = self._request(
            f"/v1/sessions/{quote(ref, safe='')}", method="PATCH",
            body={"collaboration_mode": selected},
        )
        session = self._session(payload, self._clock())
        if session.ref != ref or session.collaboration_mode != selected:
            raise RuntimeProviderInvalidResponse(
                "Omnigent Session collaboration-mode acknowledgement did not match"
            )
        return session

    def get_session_usage(self, ref: str) -> RuntimeSessionUsageView:
        """Read cumulative sanitized usage without copying Session content."""
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        payload = self._request(f"/v1/sessions/{quote(ref, safe='')}", {
            "include_items": "false", "include_liveness": "false", "refresh_state": "false",
        })
        if not isinstance(payload, dict) or _opaque_ref(payload.get("id")) != ref:
            raise RuntimeProviderInvalidResponse("Omnigent Session usage id did not match")
        raw_models = payload.get("usage_by_model")
        if raw_models is not None and not isinstance(raw_models, dict):
            raise RuntimeProviderInvalidResponse("Omnigent Session model usage is invalid")
        models = raw_models or {}
        if len(models) > _MAX_INVENTORY:
            raise RuntimeProviderInvalidResponse("Omnigent Session model usage exceeds the OC bound")
        metrics = {
            "input_tokens": [], "output_tokens": [], "total_tokens": [],
            "cache_read_input_tokens": [], "cache_creation_input_tokens": [],
        }
        for model, raw_bucket in models.items():
            if not isinstance(model, str) or not model.strip() or len(model) > 256:
                raise RuntimeProviderInvalidResponse("Omnigent Session usage model id is invalid")
            if not isinstance(raw_bucket, dict):
                raise RuntimeProviderInvalidResponse("Omnigent Session model usage bucket is invalid")
            for field in metrics:
                value = _usage_integer(raw_bucket.get(field), field)
                if value is not None:
                    metrics[field].append(value)
            _usage_cost(raw_bucket.get("total_cost_usd"))

        def total(field: str) -> int | None:
            values = metrics[field]
            return sum(values) if values else None

        return RuntimeSessionUsageView(
            provider=self.name, session_ref=ref,
            input_tokens=total("input_tokens"),
            output_tokens=total("output_tokens"),
            total_tokens=total("total_tokens"),
            cache_read_input_tokens=total("cache_read_input_tokens"),
            cache_creation_input_tokens=total("cache_creation_input_tokens"),
            total_cost_usd=_usage_cost(payload.get("total_cost_usd")),
            reported_models=len(models), observed_at=self._clock(),
        )

    @staticmethod
    def _item_text(raw: dict) -> str | None:
        """Extract one safe, bounded text summary without serializing item JSON."""
        data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
        candidates: list[object] = [data.get("text"), data.get("message"), data.get("content")]
        content = data.get("content")
        if isinstance(content, list):
            candidates.extend(
                item.get("text") for item in content[:32] if isinstance(item, dict)
            )
        chunks: list[str] = []
        for candidate in candidates:
            if not isinstance(candidate, str):
                continue
            text = candidate.strip()
            if text and text not in chunks:
                chunks.append(text)
        if not chunks:
            return None
        return "\n".join(chunks)[:4096]

    def get_session_items(self, ref: str, *, after: str | None = None,
                          limit: int = 20) -> tuple[list[RuntimeSessionItemView], str | None]:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        if after is not None and not _OPAQUE_REF.fullmatch(after):
            raise ValueError("runtime item cursor is invalid")
        bounded = max(1, min(int(limit), 20))
        payload = self._request(
            f"/v1/sessions/{quote(ref, safe='')}/items",
            {"limit": bounded, "after": after, "order": "desc"},
        )
        rows = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or len(rows) > bounded:
            raise RuntimeProviderInvalidResponse("Omnigent Session item page is invalid")
        observed_at = self._clock()
        items: list[RuntimeSessionItemView] = []
        for raw in rows:
            if not isinstance(raw, dict):
                raise RuntimeProviderInvalidResponse("Omnigent Session item is invalid")
            data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
            item_type = _text(raw.get("type") or data.get("type"), maximum=96) or "unknown"
            role = _text(data.get("role"), maximum=32)
            items.append(RuntimeSessionItemView(
                provider=self.name, session_ref=ref,
                ref=_opaque_ref(raw.get("id") or raw.get("item_id")),
                type=item_type, role=role, text=self._item_text(raw),
                created_at=_integer(raw.get("created_at") or data.get("created_at")),
                observed_at=observed_at,
            ))
        has_more = payload.get("has_more")
        if has_more is not False and has_more is not True:
            raise RuntimeProviderInvalidResponse("Omnigent Session item pagination is invalid")
        cursor = _opaque_ref(payload.get("last_id")) if has_more else None
        if has_more and cursor is None:
            raise RuntimeProviderInvalidResponse("Omnigent Session item cursor is missing")
        return items, cursor

    def get_pending_elicitations(self, ref: str) -> list[RuntimeElicitationView]:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        payload = self._request(f"/v1/sessions/{quote(ref, safe='')}", {
            "include_items": "false", "include_liveness": "true", "refresh_state": "false",
        })
        if not isinstance(payload, dict) or _opaque_ref(payload.get("id")) != ref:
            raise RuntimeProviderInvalidResponse("Omnigent Session elicitation id did not match")
        pending = payload.get("pending_elicitations")
        if pending is None:
            return []
        if not isinstance(pending, list) or len(pending) > 64:
            raise RuntimeProviderInvalidResponse("Omnigent pending elicitation list is invalid")
        observed_at = self._clock()
        result: list[RuntimeElicitationView] = []
        for raw in pending:
            if not isinstance(raw, dict):
                raise RuntimeProviderInvalidResponse("Omnigent pending elicitation is invalid")
            elicitation_ref = _opaque_ref(raw.get("elicitation_id") or raw.get("id"))
            if elicitation_ref is None:
                raise RuntimeProviderInvalidResponse("Omnigent pending elicitation id is invalid")
            params = raw.get("params") if isinstance(raw.get("params"), dict) else {}
            structured = params.get("ask_user_question")
            raw_questions = (
                structured.get("questions")
                if isinstance(structured, dict) else None
            )
            questions: list[RuntimeElicitationQuestionView] = []
            if isinstance(raw_questions, list):
                for question in raw_questions[:16]:
                    if not isinstance(question, dict):
                        continue
                    question_id = _opaque_ref(question.get("id"))
                    question_text = _text(question.get("question"), maximum=4096)
                    if question_id is None or question_text is None:
                        continue
                    raw_options = question.get("options")
                    options: list[RuntimeElicitationChoiceView] = []
                    if isinstance(raw_options, list):
                        for option in raw_options[:32]:
                            source = option if isinstance(option, dict) else {"label": option}
                            label = _text(source.get("label"), maximum=512)
                            if label is not None:
                                options.append(RuntimeElicitationChoiceView(
                                    label=label,
                                    description=_text(source.get("description"), maximum=1024),
                                ))
                    questions.append(RuntimeElicitationQuestionView(
                        id=question_id,
                        question=question_text,
                        header=_text(question.get("header"), maximum=128),
                        choices=tuple(options),
                        multi_select=question.get("multiSelect") is True,
                        allows_other=question.get("isOther") is True,
                        secret=question.get("isSecret") is True,
                    ))
            first_question = questions[0] if questions else None
            raw_choices = params.get("choices") or params.get("options") or raw.get("choices")
            choices = tuple(
                value for value in (
                    _text(item, maximum=512) for item in raw_choices[:32]
                ) if value is not None
            ) if isinstance(raw_choices, list) else ()
            if first_question is not None:
                choices = tuple(option.label for option in first_question.choices)
            input_mode = _text(
                params.get("input_mode") or raw.get("input_mode"), maximum=64,
            )
            if input_mode is None and first_question is not None:
                input_mode = "multi_select" if first_question.multi_select else "single_select"
            result.append(RuntimeElicitationView(
                provider=self.name, session_ref=ref, ref=elicitation_ref,
                message=(
                    first_question.question if first_question is not None else
                    _text(params.get("message") or params.get("question") or raw.get("message"),
                          maximum=4096)
                ),
                choices=choices,
                input_mode=input_mode,
                observed_at=observed_at,
                questions=tuple(questions),
                # Tool approvals must show the bounded command/resource preview
                # supplied by Omnigent.  The generic message alone (for example,
                # "Copilot wants to use shell") is not enough for an operator to
                # make an informed accept/decline decision.
                content_preview=_text(params.get("content_preview"), maximum=8192),
            ))
        return result

    def _session_event(self, ref: str, body: dict) -> dict:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        response = self._request(
            f"/v1/sessions/{quote(ref, safe='')}/events", method="POST", body=body,
        )
        if not isinstance(response, dict):
            raise RuntimeProviderInvalidResponse("Omnigent Session control acknowledgement is invalid")
        return response

    def send_session_message(self, ref: str, message: str, *, delivery_key: str,
                             interrupt: bool = False) -> dict:
        if interrupt:
            self.interrupt_session(ref)
        state = self.ensure_message(ref, message, delivery_key)
        return {"delivery_state": state, "interrupted": bool(interrupt)}

    def resolve_elicitation(self, ref: str, elicitation_ref: str, *, action: str,
                            content: dict | None = None) -> dict:
        if not ref or not _OPAQUE_REF.fullmatch(ref):
            raise ValueError("runtime session ref is invalid")
        if not elicitation_ref or not _OPAQUE_REF.fullmatch(elicitation_ref):
            raise ValueError("runtime elicitation ref is invalid")
        if action not in {"accept", "decline", "cancel"}:
            raise ValueError("runtime elicitation action is invalid")
        body: dict[str, object] = {"action": action}
        if content is not None:
            encoded = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
            if len(encoded.encode()) > 16_384:
                raise ValueError("runtime elicitation content exceeds the bound")
            body["content"] = content
        response = self._request(
            f"/v1/sessions/{quote(ref, safe='')}/elicitations/"
            f"{quote(elicitation_ref, safe='')}/resolve",
            method="POST", body=body,
        )
        if not isinstance(response, dict):
            raise RuntimeProviderInvalidResponse("Omnigent elicitation acknowledgement is invalid")
        return response

    def interrupt_session(self, ref: str) -> dict:
        return self._session_event(ref, {"type": "interrupt"})

    def stop_session(self, ref: str) -> dict:
        return self._session_event(ref, {"type": "stop_session"})

    def find_session_by_intent(self, intent_digest: str) -> RuntimeSessionView | None:
        if len(intent_digest) != 64 or any(char not in "0123456789abcdef" for char in intent_digest):
            raise ValueError("runtime intent digest is invalid")
        cursor: str | None = None
        # Bounded orphan recovery. If the authority grows beyond this window,
        # fail unknown instead of pretending the intent is absent and creating
        # a duplicate Session.
        matches: dict[str, RuntimeSessionView] = {}
        for _ in range(20):
            payload = self._request("/v1/sessions", {
                "limit": 200, "after": cursor, "include_archived": "true",
                "kind": "any", "sort_by": "created_at", "order": "desc",
            })
            rows = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(rows, list) or len(rows) > 200:
                raise RuntimeProviderInvalidResponse("Omnigent intent lookup has an invalid page")
            observed_at = self._clock()
            for raw in rows:
                labels = raw.get("labels") if isinstance(raw, dict) else None
                if isinstance(labels, dict) and labels.get("oc.intent") == intent_digest:
                    session = self._session(raw, observed_at)
                    matches[session.ref] = session
            has_more = payload.get("has_more")
            if not isinstance(has_more, bool):
                raise RuntimeProviderInvalidResponse("Omnigent intent lookup has invalid pagination")
            if not has_more:
                if len(matches) > 1:
                    raise RuntimeProviderInvalidResponse(
                        "multiple Omnigent Sessions have the same OC intent"
                    )
                return next(iter(matches.values()), None)
            cursor = _text(payload.get("last_id"), maximum=256)
            if not cursor:
                raise RuntimeProviderInvalidResponse("Omnigent intent lookup cursor is missing")
        raise RuntimeProviderInvalidResponse(
            "Omnigent intent lookup exceeded 4000 Sessions; label-filter capability is required"
        )

    def create_session(self, intent: RuntimeCreateIntent,
                       intent_digest: str) -> RuntimeSessionView:
        if len(intent_digest) != 64 or any(char not in "0123456789abcdef" for char in intent_digest):
            raise ValueError("runtime intent digest is invalid")
        body: dict[str, object] = {
            "agent_id": intent.provider_agent_ref,
            # Session creation binds identity only. Omnigent's canonical web
            # client posts a message afterwards; seeding ``initial_items``
            # persists history but does not dispatch a Hand turn.
            "initial_items": [],
            "labels": {
                "oc.managed": "1", "oc.intent": intent_digest, **intent.labels,
            },
        }
        optional = {
            "title": intent.title,
            "host_id": intent.provider_host_ref,
            "workspace": intent.workspace,
            "model_override": intent.model_override,
            "reasoning_effort": intent.reasoning_effort,
        }
        body.update({key: value for key, value in optional.items() if value is not None})
        if intent.provider_host_ref is not None:
            body["host_type"] = "external"
        payload = self._request("/v1/sessions", method="POST", body=body)
        return self._session(payload, self._clock())

    def _delivery_rows(self, session_ref: str) -> list[dict]:
        """Read one bounded, newest-first transcript for delivery reconciliation."""

        if not session_ref or not _OPAQUE_REF.fullmatch(session_ref):
            raise ValueError("runtime session ref is invalid")
        payload = self._request(
            f"/v1/sessions/{quote(session_ref, safe='')}/items",
            {"limit": 1000, "order": "desc"},
        )
        rows = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or len(rows) > 1000 or any(
            not isinstance(row, dict) for row in rows
        ):
            raise RuntimeProviderInvalidResponse(
                "Omnigent delivery lookup has an invalid page"
            )
        if payload.get("has_more") is not False:
            raise RuntimeProviderInvalidResponse(
                "Omnigent delivery lookup is not bounded to the full Session"
            )
        return rows

    @staticmethod
    def _state_after(rows: list[dict], delivery_index: int) -> str:
        """Classify the newest terminal edge after one user message."""

        for item in rows[:delivery_index]:
            data = item.get("data") if isinstance(item.get("data"), dict) else item
            if item.get("type") == "message" and data.get("role") == "assistant":
                return "responded"
            if item.get("type") == "error":
                return "failed"
        return "pending"

    @staticmethod
    def _user_message_text(item: dict) -> str | None:
        """Recover the exact text of a transcript user message inside the adapter."""

        data = item.get("data") if isinstance(item.get("data"), dict) else item
        if item.get("type") != "message" or data.get("role") != "user":
            return None
        content = data.get("content")
        if isinstance(content, str):
            return content
        if not isinstance(content, list):
            return None
        chunks = [
            block.get("text") for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        ]
        return "".join(chunks) if chunks else None

    def message_states(self, session_ref: str, delivery_keys: tuple[str, ...]) -> dict[str, str]:
        """Read marked messages' response states with one bounded item query.

        The bounded item read stays inside the provider adapter.  Callers learn
        only whether the marker is absent, is still awaiting an assistant
        response, or already received one; Session content never crosses the
        provider boundary.  This is lifecycle evidence, not usage telemetry.
        """
        keys = tuple(dict.fromkeys(str(key) for key in delivery_keys))
        if not keys or len(keys) > 32 or any(
            len(key) != 64 or any(char not in "0123456789abcdef" for char in key)
            for key in keys
        ):
            raise ValueError("runtime delivery keys are invalid")
        # Omnigent's native-session contract gives web-originated messages a
        # store-level idempotency key through ``data.stable_id``. Keep that
        # correlation out of prompt text: hidden HTML delivery markers are
        # shown to the model and can trip upstream prompt-safety checks even
        # when the operator instruction itself is harmless.
        rows = self._delivery_rows(session_ref)
        states: dict[str, str] = {}
        for key in keys:
            stable_id = key[:32]
            delivery_index = next((
                index for index, row in enumerate(rows)
                if isinstance(row, dict)
                and (row.get("id") == stable_id or row.get("item_id") == stable_id)
            ), None)
            if delivery_index is None:
                states[key] = "absent"
                continue
            # The request explicitly asks for descending order, so rows before
            # the marked user message are newer.  Only an assistant message is
            # treated as a completed response; terminal/resource noise does
            # not make a queued turn look answered.
            # Items are newest-first.  A provider terminal error after the
            # marked user turn is authoritative when no newer assistant
            # response exists.  Treating that turn as perpetually pending
            # leaves a resumed automation Flow polling until its one-hour
            # observation timeout after a harness-side timeout.
            states[key] = self._state_after(rows, delivery_index)
        return states

    def latest_turn_state(self, session_ref: str) -> str:
        """Classify the latest transcript turn when a native marker was lost.

        Native terminal Sessions mirror their transcript asynchronously. If
        the POST caller disconnects after dispatch but before the mirror, the
        upstream in-memory stable-id bridge can be lost even though the turn
        is durable. Automatic Task Sessions are isolated to one Attempt, so
        the newest user/assistant boundary is safe fallback lifecycle evidence.
        """

        rows = self._delivery_rows(session_ref)
        user_index = next((
            index for index, item in enumerate(rows)
            if self._user_message_text(item) is not None
        ), None)
        return "absent" if user_index is None else self._state_after(rows, user_index)

    def message_state(self, session_ref: str, delivery_key: str) -> str:
        """Read one marked message's response state without posting it."""

        return self.message_states(session_ref, (delivery_key,))[delivery_key]

    def ensure_message(self, session_ref: str, message: str,
                       delivery_key: str, *, reconcile_unmarked: bool = False) -> str:
        """Reconcile one marked message and its upstream response state."""

        rows = self._delivery_rows(session_ref)
        stable_id = delivery_key[:32]
        delivery_index = next((
            index for index, row in enumerate(rows)
            if row.get("id") == stable_id or row.get("item_id") == stable_id
        ), None)
        state = (
            "absent" if delivery_index is None
            else self._state_after(rows, delivery_index)
        )
        if state != "absent":
            return state
        body_text = str(message or "")
        if not body_text or len(body_text) > 131_072:
            raise ValueError("runtime initial message is invalid")
        if reconcile_unmarked:
            content_index = next((
                index for index, row in enumerate(rows)
                if self._user_message_text(row) == body_text
            ), None)
            if content_index is not None:
                return self._state_after(rows, content_index)
        self._request(
            f"/v1/sessions/{quote(session_ref, safe='')}/events",
            method="POST",
            body={"type": "message", "data": {"role": "user", "content": [
                {"type": "input_text", "text": body_text}
            ], "stable_id": stable_id}},
        )
        return "posted"

    def ensure_initial_message(self, session_ref: str, message: str,
                               delivery_key: str) -> bool:
        """Deliver OC's first turn once, recovering either side of a crash."""

        return self.ensure_message(
            session_ref, message, delivery_key, reconcile_unmarked=True,
        ) == "posted"


def _secure_credential_file(raw_path: str, *, label: str) -> Path:
    """Resolve and validate one owner-only credential file."""

    try:
        selected = Path(raw_path).expanduser().resolve()
        metadata = selected.stat()
    except OSError as error:
        raise RuntimeProviderUnavailable(f"Omnigent {label} file is unreadable") from error
    if not stat.S_ISREG(metadata.st_mode):
        raise RuntimeProviderUnavailable(f"Omnigent {label} file must be a regular file")
    if metadata.st_mode & 0o077:
        raise RuntimeProviderUnavailable(f"Omnigent {label} file must be mode 600")
    if hasattr(os, "geteuid") and metadata.st_uid != os.geteuid():
        raise RuntimeProviderUnavailable(
            f"Omnigent {label} file must be owned by the OC App user"
        )
    return selected


def _token_from_environment(base_url: str | None = None) -> str | None:
    path = os.environ.get("OC_OMNIGENT_API_TOKEN_FILE", "").strip()
    environment = os.environ.get("OC_OMNIGENT_API_TOKEN", "").strip()
    auth_file = os.environ.get("OC_OMNIGENT_AUTH_FILE", "").strip()
    machine_client_id = os.environ.get("OC_OMNIGENT_MACHINE_CLIENT_ID", "").strip()
    machine_client_secret = os.environ.get("OC_OMNIGENT_MACHINE_CLIENT_SECRET", "").strip()
    if bool(machine_client_id) != bool(machine_client_secret):
        raise RuntimeProviderUnavailable(
            "Omnigent machine client id and secret must be configured together"
        )
    machine = bool(machine_client_id)
    if sum(bool(value) for value in (path, environment, auth_file, machine)) > 1:
        raise RuntimeProviderUnavailable(
            "configure only one Omnigent OC App credential source"
        )
    if machine:
        if base_url is None:
            raise RuntimeProviderUnavailable("Omnigent machine client requires a Server URL")
        return _machine_client_token(base_url, machine_client_id, machine_client_secret)
    if auth_file:
        if base_url is None:
            raise RuntimeProviderUnavailable("Omnigent auth file requires a Server URL")
        selected = _secure_credential_file(auth_file, label="auth")
        if selected.name != "auth_tokens.json":
            raise RuntimeProviderUnavailable(
                "Omnigent auth file must use the official auth_tokens.json name"
            )
        try:
            from omnigent import cli_auth
        except ImportError as error:
            raise RuntimeProviderUnavailable(
                "official Omnigent auth refresh support is unavailable"
            ) from error
        # Upstream exposes a fixed default path, while OC's deployment contract
        # passes an explicit file. Pin that resolver once per request after the
        # file has passed owner/mode validation; all read/lock/refresh/write
        # behavior remains the official Omnigent implementation.
        cli_auth._token_file_path = lambda: selected
        token = cli_auth.load_token(
            base_url, min_remaining_seconds=cli_auth.REFRESH_MIN_REMAINING_SECONDS
        )
        if token is None:
            token = cli_auth.refresh_stored_token(base_url)
        # Refresh atomically replaces the file. Re-check its ownership and
        # mode before returning any bearer to the HTTP adapter.
        _secure_credential_file(auth_file, label="auth")
        if not token or len(token) > 16_384:
            raise RuntimeProviderUnavailable(
                "Omnigent auth file has no usable credential"
            )
        return token
    if path:
        try:
            selected = _secure_credential_file(path, label="token")
            with selected.open(encoding="utf-8") as stream:
                value = stream.read(16_385)
        except OSError as error:
            raise RuntimeProviderUnavailable("Omnigent token file is unreadable") from error
        token = value.strip()
        if not token or len(token) > 16_384:
            raise RuntimeProviderUnavailable("Omnigent token file has an invalid value")
        return token
    if len(environment) > 16_384:
        raise RuntimeProviderUnavailable(
            "Omnigent environment credential has an invalid value"
        )
    return environment or None


def _machine_client_token(base_url: str, client_id: str, client_secret: str) -> str:
    """Mint and cache one short-lived, path-scoped Omnigent workload token."""
    normalized = _clean_url(base_url)
    key = (normalized, client_id)
    now = time.time()
    with _MACHINE_TOKEN_LOCK:
        cached = _MACHINE_TOKEN_CACHE.get(key)
        if cached is not None and cached[1] - now >= 60:
            return cached[0]
        body = urlencode({
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }).encode("utf-8")
        request = Request(
            f"{normalized}/oauth/token",
            method="POST",
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "one-creator-runtime/1",
            },
        )
        try:
            with urlopen(request, timeout=5.0) as response:  # noqa: S310 - validated config URL
                raw = response.read(65_537)
                status = int(response.status)
        except (HTTPError, URLError, TimeoutError, socket.timeout, OSError) as error:
            raise RuntimeProviderUnavailable(
                f"Omnigent machine credential exchange failed ({type(error).__name__})"
            ) from error
        if status != 200 or len(raw) > 65_536:
            raise RuntimeProviderUnavailable("Omnigent machine credential exchange was rejected")
        try:
            document = json.loads(raw)
            token = document["access_token"]
            expires_in = int(document["expires_in"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise RuntimeProviderUnavailable(
                "Omnigent machine credential response is invalid"
            ) from error
        if (
            not isinstance(token, str)
            or not token
            or len(token) > 16_384
            or not 60 <= expires_in <= 3600
        ):
            raise RuntimeProviderUnavailable("Omnigent machine credential response is invalid")
        _MACHINE_TOKEN_CACHE[key] = (token, now + expires_in)
        return token


def configured_hands_provider():
    kind = os.environ.get("OC_HANDS_PROVIDER", "disabled").strip().lower()
    if kind in {"", "disabled"}:
        return DisabledHandsProvider()
    if kind != "omnigent":
        raise RuntimeError(f"unsupported OC_HANDS_PROVIDER: {kind}")
    base_url = (
        os.environ.get("OC_OMNIGENT_INTERNAL_URL")
        or os.environ.get("OC_OMNIGENT_PUBLIC_URL")
        or "http://127.0.0.1:6767"
    )
    timeout = float(os.environ.get("OC_OMNIGENT_API_TIMEOUT_SECONDS", "5"))
    return OmnigentHandsProvider(
        base_url, lambda: _token_from_environment(base_url), timeout=timeout
    )


__all__ = ["DisabledHandsProvider", "OmnigentHandsProvider", "configured_hands_provider"]

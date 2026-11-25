"""Authorized, ephemeral invalidation events over the existing human API."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Callable, Mapping
from typing import Any

from contexture.web import WebRequest
from sse_starlette import EventSourceResponse

from oc_app.platform.http import send_json, web_request
from oc_app.platform.http.authentication import HUMAN_SESSION_KINDS, request_credential
from oc_app.platform.http.internal import Handler, internal_request
from oc_app.platform.resource_changes import (
    ChangePublisher, ChangeSourceUnavailable, ResourceChange, StreamResyncRequired,
)
_LOG = logging.getLogger("oc.resource-stream")
_SPACE_AREAS = frozenset({"projects", "team", "work", "agents"})
_PROJECT_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$")


def _space_change_location(identity: str) -> tuple[str | None, str | None, str]:
    """Parse the public Space change identity without reaching into its domain.

    Change identities are a wire contract between the publisher and this HTTP
    adapter.  They deliberately carry only the area, optional Project slug and
    normalized path needed for visibility checks.
    """
    text = str(identity or "").replace("\\", "/").strip("/")
    parts = [part for part in text.split("/") if part]
    if any(part in {".", ".."} or any(ord(char) < 32 for char in part) for part in parts):
        raise ValueError("invalid Space change identity")
    path = "/".join(parts)
    if not path:
        return None, None, ""
    area, _, rest = path.partition("/")
    if area not in _SPACE_AREAS:
        raise ValueError("unknown Space change area")
    if area != "projects" or not rest:
        return area, None, path
    slug, _, inner = rest.partition("/")
    if _PROJECT_SLUG.fullmatch(slug) is None or any(
        part.startswith(".") for part in inner.split("/") if part
    ):
        raise ValueError("invalid Project Space change identity")
    return area, slug, path


class ChangeStreamHttpApplication:
    def __init__(self, authenticate: Any, publisher: ChangePublisher, *,
                 heartbeat_seconds: float = 15, bypass_token: str | None = None,
                 access_resolver: Callable[[str, Any], Any] | None = None):
        if heartbeat_seconds <= 0:
            raise ValueError("A positive stream heartbeat is required")
        self.authenticate = authenticate
        self.publisher = publisher
        self.heartbeat_seconds = heartbeat_seconds
        self.bypass_token = bypass_token
        #: Live Authorization (``(principal_id, principal) -> AccessContext``),
        #: the same resolver ``/v1/account/self`` projects ``/v1/me`` from.
        #: When present, an open stream re-checks only the facts that can end
        #: it instead of composing the whole ``/v1/me`` projection each time.
        self.access_resolver = access_resolver
        self.handle: Handler | None = None

    async def _identity(self, request: WebRequest):
        token, _ = request_credential(request)
        if token is None and self.bypass_token:
            token = self.bypass_token
            request = WebRequest(method=request.method, path=request.path,
                                 headers={**request.headers, "authorization": f"Bearer {token}"},
                                 query=request.query)
        principal = await self.authenticate(request)
        if principal is None or not principal.subject:
            return None, token
        kind = str(principal.claims.get("credential_kind") or "")
        bypass = self.bypass_token is not None and token == self.bypass_token
        if kind not in HUMAN_SESSION_KINDS and not bypass:
            return None, token
        return principal, token

    async def _read(self, token: str | None, path: str, query: dict[str, str] | None = None):
        if self.handle is None:
            raise RuntimeError("The resource stream must use the served HTTP boundary")
        return await internal_request(self.handle, "GET", path, bearer=token, query=query)

    async def _active(self, request: WebRequest, subject: str):
        principal, token = await self._identity(request)
        if principal is None or principal.subject != subject:
            return None, token, None
        status, value = await self._read(token, "/v1/me")
        if status >= 500:
            raise RuntimeError("Account authorization projection unavailable")
        if status != 200 or not isinstance(value, dict) or value.get("authed") is not True:
            return None, token, None
        account = value.get("principal")
        if not isinstance(account, dict) or account.get("id") != subject.removeprefix("principal://"):
            return None, token, None
        revision = (account.get("permission_revision"), account.get("access_revision"))
        return principal, token, revision

    async def _current(self, request: WebRequest, subject: str):
        """Re-check an open stream: same verdict as ``_active``, narrower reads.

        The credential is verified again (signature, expiry, sign-out, account
        status and session epoch) and live Authorization yields the revisions
        ``/v1/me`` would report, normalized the same way. Without a resolver,
        or for the development bypass token, the full projection is read.
        """
        if self.access_resolver is None:
            return await self._active(request, subject)
        principal, token = await self._identity(request)
        if self.bypass_token is not None and token == self.bypass_token:
            return await self._active(request, subject)
        if principal is None or principal.subject != subject:
            return None, token, None
        try:
            access = await asyncio.to_thread(self.access_resolver, principal.subject, principal)
        except (PermissionError, ValueError):
            # /v1/account/self refuses these, so /v1/me reports authed=false.
            return None, token, None
        except RuntimeError as error:
            raise RuntimeError("Account authorization projection unavailable") from error
        if (str(getattr(access, "principal_id", "")).removeprefix("principal://")
                != subject.removeprefix("principal://")):
            return None, token, None
        revision = (int(access.permission_revision or 1), int(access.membership_revision or 0))
        return principal, token, revision

    async def _visible(self, change: ResourceChange, token: str | None, subject: str) -> bool:
        identity = change.resource_id
        if change.resource == "account" and identity == f"principal://{subject.removeprefix('principal://')}":
            return True
        if change.resource == "automation":
            # The seat, the definition and decisions belong to exactly one person.
            return identity == f"principal://{subject.removeprefix('principal://')}"
        if isinstance(change.scope, Mapping) and isinstance(change.scope.get("read_path"), str):
            path = change.scope["read_path"]
            allowed = {
                "team": ("/v1/team/", "/v1/graph/"),
                "agent": ("/v1/agent/", "/v1/reconciliation/"),
                "account": ("/v1/account/",),
                "information": ("/v1/information/",),
                "resident": ("/v1/resident/",),
                "system": ("/v1/system/",),
                "work": ("/v1/work/",),
            }.get(change.resource, ())
            if not path.startswith(allowed):
                return False
            query = change.scope.get("query")
            if query is not None and (not isinstance(query, Mapping) or any(
                not isinstance(key, str) or not isinstance(value, str) for key, value in query.items()
            )):
                return False
            status, value = await self._read(token, path, dict(query) if query else None)
            if status >= 500:
                raise RuntimeError("Resource authorization projection unavailable")
            if status != 200:
                return False
            if change.scope.get("aggregate") is True:
                return True
            identifiers = {identity, identity.partition("://")[2]} - {""}

            def contains(value: object) -> bool:
                if isinstance(value, dict):
                    return any(
                        (key in {"id", "ref", "user_id", "principal_ref", "event_id", "slug",
                                 "task_id", "provider_ref",
                                 "automation_ref", "draft_id", "run_id"}
                         and isinstance(item, str) and item in identifiers)
                        or (isinstance(item, (list, dict)) and contains(item))
                        for key, item in value.items()
                    )
                return isinstance(value, list) and any(contains(item) for item in value)

            return contains(value)
        if change.resource == "message":
            message_id = identity.removeprefix("message://")
            status, _ = await self._read(token, f"/v1/messages/{message_id}")
        elif change.resource == "project":
            slug = identity.removeprefix("project://").removeprefix("project:").split("/", 1)[0]
            status, value = await self._read(token, "/v1/projects")
            return status == 200 and isinstance(value, dict) and any(
                row.get("slug") == slug for row in value.get("projects", ())
                if isinstance(row, dict)
            )
        elif change.resource == "work":
            if identity.startswith("principal://"):
                return identity == f"principal://{subject.removeprefix('principal://')}"
            if identity.startswith("project://"):
                status, _ = await self._read(token, "/v1/work/tasks",
                                             {"project": identity.removeprefix("project://")})
            else:
                status, _ = await self._read(token, "/v1/work/task",
                                             {"task_id": identity.removeprefix("work://task/")})
        elif change.resource == "space":
            try:
                area, slug, path = _space_change_location(identity)
            except ValueError:
                return False
            if area == "projects" and slug:
                return await self._visible(ResourceChange("project", f"project://{slug}", change.ordinal), token, subject)
            status, _ = await self._read(token, "/v1/space/tree",
                                         {"path": "work" if area is None else path})
        elif change.resource == "account" and identity == f"principal://{subject.removeprefix('principal://')}":
            return True
        else:
            return False
        if status >= 500:
            raise RuntimeError("Resource authorization projection unavailable")
        return status == 200

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        if scope.get("path") != "/v1/changes":
            return False
        if str(scope.get("method") or "GET").upper() != "GET":
            await send_json(send, 405, {"error": "method_not_allowed"})
            return True
        request = web_request(scope)
        principal, token = await self._identity(request)
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        try:
            current, token, revision = await self._active(request, principal.subject)
        except RuntimeError as error:
            _LOG.error("resource_stream_start_failed error_type=%s", type(error).__name__)
            await send_json(send, 503, {"error": "source_unavailable"})
            return True
        if current is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        if not self.publisher.available:
            await send_json(send, 503, {"error": "source_unavailable"})
            return True
        await EventSourceResponse(
            self._events(request, principal.subject, revision),
            headers={"Cache-Control": "no-cache, no-store"},
            ping=self.heartbeat_seconds,
            send_timeout=15,
        )(scope, receive, send)
        return True

    async def _events(self, request: WebRequest, subject: str, revision: tuple | None = None):
        def frame(event: str, data: dict, sequence: int | None = None):
            result = {"event": event, "data": json.dumps(data, ensure_ascii=False, separators=(",", ":"))}
            if sequence is not None:
                result["id"] = str(sequence)
            return result

        event_task = None
        try:
            subscription = self.publisher.subscribe()
        except ChangeSourceUnavailable:
            yield frame("reset", {"reason": "source_unavailable"})
            return
        async with subscription:
            try:
                # Sequence is per authorized stream; gaps must not disclose private writes.
                sequence = 0
                yield frame("ready", {"sequence": sequence})
                event_task = asyncio.create_task(anext(subscription))
                while True:
                    done, _ = await asyncio.wait({event_task}, timeout=self.heartbeat_seconds)
                    current, token, current_revision = await self._current(request, subject)
                    if current is None:
                        yield frame("reset", {"reason": "authorization_changed"})
                        return
                    if revision is not None and current_revision != revision:
                        sequence += 1
                        yield frame("change", {"resource": "account", "id": f"principal://{subject.removeprefix('principal://')}", "sequence": sequence}, sequence)
                        return
                    revision = current_revision
                    if not done:
                        continue
                    try:
                        change = event_task.result()
                    except StopAsyncIteration:
                        return
                    except StreamResyncRequired as error:
                        yield frame("reset", {"reason": error.reason})
                        return
                    if await self._visible(change, token, subject):
                        sequence += 1
                        yield frame("change", {"resource": change.resource, "id": change.resource_id, "sequence": sequence}, sequence)
                    event_task = asyncio.create_task(anext(subscription))
            except asyncio.CancelledError:
                raise
            except Exception as error:
                _LOG.error("resource_stream_failed error_type=%s", type(error).__name__)
                yield frame("reset", {"reason": "source_unavailable"})
            finally:
                if event_task is not None:
                    event_task.cancel()
                    await asyncio.gather(event_task, return_exceptions=True)

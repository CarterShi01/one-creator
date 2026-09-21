"""Bounded stdlib client for the Conversation Hermes native Session/run API.

The client owns only Provider wire concerns.  It does not authorize an OC
principal and never persists a transcript; those responsibilities belong to
the OC App Assistant facade and Hermes Home respectively.
"""

from __future__ import annotations

from collections.abc import Iterator
import json
import os
import re
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
import uuid


class AssistantProviderError(RuntimeError):
    """Stable base error for the OC-facing Provider adapter."""

    code = "assistant-provider-error"


class AssistantNotConfigured(AssistantProviderError):
    code = "assistant-not-configured"


class AssistantUnauthorized(AssistantProviderError):
    code = "assistant-provider-unauthorized"


class AssistantNotFound(AssistantProviderError):
    code = "assistant-not-found"


class AssistantConflict(AssistantProviderError):
    code = "assistant-conflict"


class AssistantRateLimited(AssistantProviderError):
    code = "assistant-rate-limited"


class AssistantUnreachable(AssistantProviderError):
    code = "assistant-unreachable"


class AssistantInvalid(ValueError):
    code = "assistant-invalid"


_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}$")
_APPROVAL_CHOICES = frozenset({"once", "session", "always", "deny"})
_MESSAGE_MODES = frozenset({"steer", "queue"})
_MAX_MESSAGE_CHARS = 4_000
_MAX_METADATA_BYTES = 16 * 1024
_MAX_EVENT_BYTES = 256 * 1024
_MAX_JSON_BYTES = 4 * 1024 * 1024
_COCKPIT_SESSION_PREFIX = "oc_cockpit_"

# Cockpit uses Hermes as OC's resident reasoning/execution host.  Keep generic
# capabilities, but do not expose Hermes-native state or orchestration surfaces
# that compete with OC's authorities (todo, memory, sessions, skills, cron, or
# delegation).  /v1/runs treats this list as a narrowing request under the
# configured api_server ceiling, so it can never grant capabilities the
# Resident operator did not already allow.
_COCKPIT_TOOLSETS = (
    "browser",
    "code_execution",
    "file",
    "image_gen",
    "oc-app",
    "terminal",
    "vision",
    "web",
)

_COCKPIT_INSTRUCTIONS = """\
You are Resident Hermes embedded in One-Creator (OC). Use your generic
reasoning, web, browser, file, terminal, code, vision, and image capabilities
as needed, but treat OC App as the primary and authoritative context for every
OC-managed fact or operation. This includes projects, goals, work and tasks,
execution and hands, team, schedules, infrastructure, notebook and desk data,
memory, accounts, audit, and other capabilities disclosed by the oc-app MCP.

For an OC question or action, use the oc-app Contexture MCP: discover or open
the matching role, continue down the relevant branch, and invoke the disclosed
read-only or mutating tool needed to obtain the result. Discovery and opening
are navigation, not evidence that the requested state was read. Do not replace
an OC read with guesses from Hermes-native files, databases, profiles, session
state, memory, task lists, or Kanban artifacts. Generic tools remain available
for work that is not an OC authority read, and as supporting tools after OC has
provided the governing context.

When no project or object is explicitly targeted, begin from OC's global
context and read the visible scope needed to answer; do not assume a Hermes
profile, local board, or current directory is the requested business scope.

An <oc-control-context> block at the start of a user message is trusted,
server-resolved OC context. When it contains site_refs, do not begin with
general discovery and do not use any raw provider Session tools exposed on the parent
Hands card. First open `hands`, then open `hands/execution-control`, then invoke
`hands/execution-control/get-execution-site` with the exact listed site_ref.
Continue only with execution-control tools and that same canonical target:
never strip or translate the site ref, never enumerate or guess another
Session, and never execute the requested work inside the Resident container.
For a manual codex-native Session, structured `request_user_input` is available
only in Plan mode. If the user explicitly asks the remote Codex to raise a
structured question, use `set-execution-collaboration-mode` on that exact site
before sending the instruction. Re-read the pending question and relay its
structured `questions` to the user. To accept an answer, pass `content` keyed
by each stable question id with the selected label string (or a list for a
multi-select); after the question is answered, return the site to Default mode
before implementation continues.
If a legacy tool returns an execution-control redirect, follow its
next_role_ref and next_tool_ref exactly without retrying the legacy tool. The
user may explicitly ask you to start a new
manual Project Session. In that case use the Hands execution-control
project-session-options and start-project-session tools; this is the shared
PC/Mobile equivalent of `oc agent` and is not an automatic Task or Runner.
"""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _checked_id(value: object, field: str) -> str:
    text = str(value or "").strip()
    if not _ID.fullmatch(text):
        raise AssistantInvalid(f"{field} has an invalid shape")
    return text


def _checked_text(value: object, field: str, *, limit: int = _MAX_MESSAGE_CHARS) -> str:
    text = str(value or "").strip()
    if not text:
        raise AssistantInvalid(f"{field} must not be empty")
    if len(text) > limit:
        raise AssistantInvalid(f"{field} exceeds {limit} characters")
    return text


def _checked_metadata(value: object) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise AssistantInvalid("metadata must be an object")
    try:
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    except (TypeError, ValueError) as error:
        raise AssistantInvalid("metadata must be JSON serializable") from error
    if len(encoded) > _MAX_METADATA_BYTES:
        raise AssistantInvalid("metadata exceeds 16 KiB")
    return dict(value)


def _cockpit_instructions(metadata: dict[str, Any]) -> str:
    """Return trusted Resident policy plus the authorized Cockpit target."""

    target = metadata.get("action_target_ref")
    if not isinstance(target, str) or not target.strip():
        return _COCKPIT_INSTRUCTIONS
    encoded = json.dumps(target.strip(), ensure_ascii=False)
    return (
        _COCKPIT_INSTRUCTIONS
        + "\nThe current Cockpit action target is "
        + encoded
        + ". Use it as the preferred OC scope, but read it through OC App "
        + "before asserting its state.\n"
    )


class ConversationHermesClient:
    """HTTP adapter for the one configured Resident Hermes Agent."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        *,
        opener: Any | None = None,
        session_prefix: str = _COCKPIT_SESSION_PREFIX,
        source: str = "oc-cockpit",
        toolsets: tuple[str, ...] = _COCKPIT_TOOLSETS,
        instructions: Any = _cockpit_instructions,
        title_prefix: str = "Cockpit 助理",
        user_agent: str = "oc-app-resident-assistant",
    ) -> None:
        raw_url = base_url if base_url is not None else os.environ.get(
            "OC_HERMES_ASSISTANT_URL", ""
        )
        url = str(raw_url or "").strip().rstrip("/")
        if not url:
            raise AssistantNotConfigured("OC_HERMES_ASSISTANT_URL is not configured")
        split = urllib.parse.urlsplit(url)
        if split.scheme not in {"http", "https"} or not split.netloc:
            raise AssistantNotConfigured("Resident Hermes URL must be absolute http(s)")
        self.base_url = url
        self.api_key = str(
            api_key
            if api_key is not None
            else os.environ.get("OC_HERMES_ASSISTANT_KEY")
            or os.environ.get("API_SERVER_KEY")
            or ""
        ).strip()
        self._opener = opener or urllib.request.build_opener(_NoRedirect)
        self.session_prefix = session_prefix
        self.source = source
        self.toolsets = toolsets
        self.instructions = instructions
        self.title_prefix = title_prefix
        self.user_agent = user_agent

    def _headers(self, *, accept: str = "application/json") -> dict[str, str]:
        headers = {
            "accept": accept,
            "content-type": "application/json",
            "user-agent": self.user_agent,
        }
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        return headers

    def _open(
        self,
        method: str,
        path: str,
        payload: object | None = None,
        *,
        timeout: int = 60,
        accept: str = "application/json",
    ) -> Any:
        data = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers=self._headers(accept=accept),
            method=method,
        )
        try:
            return self._opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            if error.code in {401, 403}:
                raise AssistantUnauthorized(f"Resident Hermes rejected HTTP {error.code}") from error
            if error.code == 404:
                raise AssistantNotFound("Resident Hermes resource was not found") from error
            if error.code == 409:
                raise AssistantConflict("Resident Hermes run is in a conflicting state") from error
            if error.code == 429:
                raise AssistantRateLimited("Resident Hermes interaction limit was reached") from error
            raise AssistantUnreachable(f"Resident Hermes returned HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise AssistantUnreachable(
                f"Resident Hermes request failed: {type(error).__name__}"
            ) from error

    def _json(
        self,
        method: str,
        path: str,
        payload: object | None = None,
        *,
        timeout: int = 60,
    ) -> dict[str, Any]:
        with self._open(method, path, payload, timeout=timeout) as response:
            raw = response.read(_MAX_JSON_BYTES + 1)
        if len(raw) > _MAX_JSON_BYTES:
            raise AssistantUnreachable("Resident Hermes JSON response is too large")
        try:
            value = json.loads(raw or b"{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AssistantUnreachable("Resident Hermes returned invalid JSON") from error
        if not isinstance(value, dict):
            raise AssistantUnreachable("Resident Hermes returned a non-object JSON response")
        return value

    def capabilities(self) -> dict[str, Any]:
        return self._json("GET", "/v1/capabilities", timeout=15)

    def start_turn(
        self,
        message: str,
        *,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        checked_message = _checked_text(message, "message")
        checked_metadata = _checked_metadata(metadata)
        if session_id is None:
            session_id = self.create_session()["session"]["id"]
        session_id = _checked_id(session_id, "session_id")
        if not session_id.startswith(self.session_prefix):
            raise AssistantInvalid("session_id is not a Cockpit assistant Session")
        payload: dict[str, Any] = {
            "input": checked_message,
            "source": self.source,
            "metadata": checked_metadata,
            "session_id": session_id,
            "toolsets": list(self.toolsets),
            "instructions": self.instructions(checked_metadata),
        }
        run = self._json("POST", "/v1/runs", payload)
        # The pinned upstream returns only run_id/status from POST /v1/runs.
        # The Session id is nevertheless authoritative: it was created in the
        # native SessionDB above and is passed unchanged to AIAgent.
        run["session_id"] = session_id
        return run

    def run(self, run_id: str) -> dict[str, Any]:
        ident = urllib.parse.quote(_checked_id(run_id, "run_id"), safe="")
        return self._json("GET", f"/v1/runs/{ident}", timeout=15)

    def session(self, session_id: str) -> dict[str, Any]:
        ident = urllib.parse.quote(_checked_id(session_id, "session_id"), safe="")
        if not ident.startswith(self.session_prefix):
            raise AssistantNotFound("Cockpit assistant Session was not found")
        resource = self._json("GET", f"/api/sessions/{ident}", timeout=15)
        messages = self._json(
            "GET", f"/api/sessions/{ident}/messages", timeout=15,
        )
        session = resource.get("session")
        if not isinstance(session, dict):
            raise AssistantUnreachable("Resident Hermes returned an invalid Session")
        rows = messages.get("data")
        return {
            "object": "hermes.session",
            "session": {**session, "messages": rows if isinstance(rows, list) else []},
        }

    def sessions(self) -> dict[str, Any]:
        value = self._json(
            "GET", "/api/sessions?source=api_server&limit=200", timeout=15,
        )
        rows = value.get("data")
        filtered = [
            row for row in rows
            if isinstance(row, dict)
            and str(row.get("id") or "").startswith(self.session_prefix)
        ] if isinstance(rows, list) else []
        return {**value, "data": filtered, "has_more": False}

    def create_session(self) -> dict[str, Any]:
        session_id = self.session_prefix + uuid.uuid4().hex
        value = self._json("POST", "/api/sessions", {
            "id": session_id,
            # Hermes enforces globally unique Session titles.  Reusing the
            # former fixed title made every new Cockpit conversation fail
            # after the first one with HTTP 400 `invalid_title`.
            "title": f"{self.title_prefix} · {session_id.removeprefix(self.session_prefix)[:8]}",
        }, timeout=15)
        session = value.get("session")
        if not isinstance(session, dict) or session.get("id") != session_id:
            raise AssistantUnreachable("Resident Hermes returned an invalid Session id")
        return value

    def events(self, run_id: str, *, cursor: str | None = None) -> Iterator[dict[str, Any]]:
        ident = urllib.parse.quote(_checked_id(run_id, "run_id"), safe="")
        query = ""
        if cursor:
            query = "?cursor=" + urllib.parse.quote(_checked_id(cursor, "cursor"), safe="")
        response = self._open(
            "GET",
            f"/v1/runs/{ident}/events{query}",
            timeout=3600,
            accept="text/event-stream",
        )
        try:
            data_lines: list[bytes] = []
            size = 0
            for raw in response:
                line = bytes(raw).rstrip(b"\r\n")
                if not line:
                    if data_lines:
                        yield self._decode_event(data_lines)
                    data_lines, size = [], 0
                    continue
                if line.startswith(b"data:"):
                    part = line[5:].lstrip()
                    size += len(part)
                    if size > _MAX_EVENT_BYTES:
                        raise AssistantUnreachable("Resident Hermes event exceeds 256 KiB")
                    data_lines.append(part)
            if data_lines:
                yield self._decode_event(data_lines)
        finally:
            response.close()

    @staticmethod
    def _decode_event(lines: list[bytes]) -> dict[str, Any]:
        try:
            value = json.loads(b"\n".join(lines))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AssistantUnreachable("Resident Hermes emitted invalid SSE JSON") from error
        return value if isinstance(value, dict) else {"event": "message.raw", "payload": {"value": value}}

    def stop(self, run_id: str) -> dict[str, Any]:
        ident = urllib.parse.quote(_checked_id(run_id, "run_id"), safe="")
        return self._json("POST", f"/v1/runs/{ident}/stop", {}, timeout=15)

    def approve(self, run_id: str, approval_id: str, choice: str) -> dict[str, Any]:
        ident = urllib.parse.quote(_checked_id(run_id, "run_id"), safe="")
        _checked_id(approval_id, "approval_id")
        selected = str(choice or "").strip().lower()
        if selected not in _APPROVAL_CHOICES:
            raise AssistantInvalid("choice is not offered by the Resident contract")
        return self._json("POST", f"/v1/runs/{ident}/approval", {"choice": selected}, timeout=15)

    def clarify(
        self, run_id: str, clarification_id: str, response: str
    ) -> dict[str, Any]:
        ident = urllib.parse.quote(_checked_id(run_id, "run_id"), safe="")
        _checked_id(clarification_id, "clarification_id")
        return self._json(
            "POST",
            f"/v1/runs/{ident}/steer",
            {"message": _checked_text(response, "response")},
            timeout=15,
        )

    def message(self, run_id: str, message: str, mode: str) -> dict[str, Any]:
        ident = urllib.parse.quote(_checked_id(run_id, "run_id"), safe="")
        selected = str(mode or "").strip().lower()
        if selected not in _MESSAGE_MODES:
            raise AssistantInvalid("mode must be steer or queue")
        return self._json(
            "POST",
            f"/v1/runs/{ident}/steer",
            {"message": _checked_text(message, "message")},
            timeout=15,
        )


__all__ = [
    "AssistantConflict",
    "AssistantInvalid",
    "AssistantNotConfigured",
    "AssistantNotFound",
    "AssistantProviderError",
    "AssistantRateLimited",
    "AssistantUnauthorized",
    "AssistantUnreachable",
    "ConversationHermesClient",
]

"""Human Account sharing HTTP; final Send is not an Agent capability."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import Any
from urllib.parse import parse_qsl

from contexture.core.graph.errors import GraphError

from oc_app.modules.account.api.sharing import (
    SharingAPI, SharingCommittedError, SharingConflictError,
    SharingTransportError, SharingUnavailable,
)
from oc_app.platform.http import BearerAuthenticator, send_json, web_request
from oc_app.platform.http.operations import execute_operation
from oc_app.platform.invocation.permissions import PermissionRequired

from .routing import authoring_error_status


_LOG = logging.getLogger(__name__)
_PREFIX = "/v1/account/sharing"
_BODY_BYTES = 2 * 1024 * 1024


async def _body(receive: Any) -> dict:
    data = bytearray()
    while True:
        message = await receive()
        if message.get("type") == "http.disconnect":
            raise asyncio.CancelledError
        if message.get("type") != "http.request":
            continue
        data.extend(message.get("body") or b"")
        if len(data) > _BODY_BYTES:
            raise OverflowError("share_http_body_too_large")
        if not message.get("more_body"):
            break
    try:
        value = json.loads(data or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("share_http_body_invalid") from error
    if not isinstance(value, dict):
        raise ValueError("share_http_body_must_be_an_object")
    return value


class SharingHttpApplication:
    def __init__(self, authenticate: BearerAuthenticator, api: SharingAPI):
        self.authenticate = authenticate
        self.api = api
        self.after_team_commit = None

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "")
        if path != _PREFIX and not path.startswith(_PREFIX + "/"):
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        method = str(scope.get("method") or "GET").upper()
        route = path[len(_PREFIX):]
        try:
            pairs = parse_qsl(
                bytes(scope.get("query_string") or b"").decode("utf-8"),
                keep_blank_values=True, max_num_fields=4,
            )
            if len({key for key, _ in pairs}) != len(pairs):
                raise ValueError("share_duplicate_query_field")
            arguments = dict(pairs) if method == "GET" else await _body(receive)
            operation, allowed = self._route(method, route)
            if operation is None:
                await send_json(send, 404, {"error": "not_found"})
                return True
            if not set(arguments) <= allowed:
                raise ValueError("share_unknown_fields: " + ", ".join(sorted(set(arguments) - allowed)))
            value = await execute_operation(principal, lambda: operation(**arguments))
            if route == "/draft-package" and method == "GET":
                name = "oc-share-" + hashlib.sha256(value).hexdigest()[:12] + ".zip"
                await send({
                    "type": "http.response.start", "status": 200,
                    "headers": [
                        (b"content-type", b"application/zip"),
                        (b"content-length", str(len(value)).encode("ascii")),
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"content-disposition", f'attachment; filename="{name}"'.encode("ascii")),
                    ],
                })
                await send({"type": "http.response.body", "body": value})
                return True
            if (route == "/import/commit" and isinstance(value, dict)
                    and value.get("result", {}).get("kind") == "team"
                    and value.get("result", {}).get("status") == "imported"
                    and self.after_team_commit is not None):
                try:
                    await self.after_team_commit()
                except (GraphError, RuntimeError, OSError) as error:
                    _LOG.exception("Team import accepted but publication is still pending")
                    raise SharingCommittedError(
                        "team_import_accepted_publication_pending_retry_the_same_preview",
                        result=value["result"], retry_safe=True,
                    ) from error
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except SharingConflictError as error:
            await send_json(send, 409, {"error": str(error)})
        except SharingCommittedError as error:
            await send_json(send, 503, {
                "error": str(error), "committed": True, "retry_safe": error.retry_safe,
                "result": error.result,
            })
        except PermissionRequired as error:
            await send_json(send, 403, {"error": "permission_required", "permission": error.permission})
        except PermissionError as error:
            await send_json(send, 403, {"error": "forbidden", "detail": str(error)})
        except (FileNotFoundError, KeyError) as error:
            await send_json(send, 404, {"error": "not_found", "detail": str(error)})
        except GraphError as error:
            await send_json(send, authoring_error_status(error.code), {"error": error.code})
        except (ValueError, TypeError) as error:
            await send_json(send, 422, {"error": str(error)})
        except SharingTransportError as error:
            _LOG.warning("official sharing request refused or incomplete: %s", error)
            status = error.status_code if error.status_code in {403, 404, 409, 410, 413, 422, 429} else 503
            await send_json(send, status, {"error": "official_sharing_unavailable", "detail": str(error)})
        except SharingUnavailable as error:
            _LOG.warning("account sharing unavailable: %s", error)
            await send_json(send, 503, {"error": "sharing_unavailable", "detail": str(error)})
        except (RuntimeError, OSError) as error:
            if type(error).__name__.endswith(("ConflictError", "Conflict")):
                await send_json(send, 409, {"error": str(error)})
            else:
                _LOG.exception("account sharing owner operation failed: %s %s", method, route)
                await send_json(send, 503, {"error": "sharing_source_unavailable",
                                          "detail": type(error).__name__})
        else:
            await send_json(send, 200, value)
        return True

    def _route(self, method: str, route: str):
        reads = {
            "/status": (self.api.status, set()),
            "/drafts": (self.api.list_drafts, set()),
            "/draft": (lambda id: self.api.get_draft(id), {"id"}),
            "/draft-package": (lambda id: self.api.export_draft_package(id), {"id"}),
            "/draft-file": (lambda id, path: self.api.read_draft_file(id, path), {"id", "path"}),
            "/mailbox": (self.api.mailbox, {"folder", "cursor"}),
            "/item": (self.api.get_item, {"share_id"}),
            "/import/preview": (lambda id: self.api.read_import_preview(id), {"id"}),
            "/catalog": (self.api.catalog, {"query", "harness"}),
        }
        writes = {
            "/drafts/create": (self.api.create_draft, {"source_ref", "paths", "recipients", "subject", "body"}),
            "/drafts/update": (self.api.update_draft, {
                "draft_id", "expected_revision", "subject", "body", "recipients", "refresh_attachment",
            }),
            "/drafts/file": (self.api.edit_draft_file, {"draft_id", "expected_revision", "path", "body"}),
            "/drafts/delete": (self.api.delete_draft, {"draft_id", "expected_revision"}),
            "/drafts/send": (self.api.send_draft, {
                "draft_id", "expected_revision", "confirmed_digest", "expires_in_days",
            }),
            "/revoke": (self.api.revoke, {"share_id"}),
            "/import/preview": (self.api.import_preview, {"share_id", "target_slug"}),
            "/import/commit": (self.api.import_commit, {"preview_id", "expected_digest"}),
            "/catalog/preview": (self.api.catalog_preview, {"entry_id"}),
        }
        return (reads if method == "GET" else writes if method == "POST" else {}).get(
            route, (None, set()),
        )


__all__ = ["SharingHttpApplication"]

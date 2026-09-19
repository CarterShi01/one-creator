"""Small synchronous OV 0.4.20 HTTP client (stdlib, no proxy/env/retry/redirect).

Each request owns its connection: sharing this cold client across scopes and
threads does not share mutable sockets. Bodies and upstream error text never
appear in exceptions. No SDK, provider filesystem or model imports.
"""

import base64
import http.client
import json
import time
from urllib.parse import urlencode, urlsplit

from .config import OpenVikingConfig, normalize_path
from .errors import (FileTooLarge, OpenVikingHTTPError, OpenVikingProtocolError,
                     OpenVikingTransportError)


class OpenVikingClient:
    def __init__(self, config: OpenVikingConfig):
        self.config = config.validate()

    def _uri(self, uri):
        root = self.config.root_uri
        if uri != root:
            if not isinstance(uri, str) or not uri.startswith(root + "/"):
                raise ValueError("URI is outside configured resource root")
            normalize_path(uri[len(root) + 1:])
        return uri

    def _http_error(self, status, data, method, route, payload):
        """Interpret only a complete bounded envelope from the configured endpoint."""
        try:
            envelope = json.loads(data)
        except (ValueError, UnicodeError, RecursionError):
            envelope = None
        error = envelope.get("error") if isinstance(envelope, dict) and envelope.get("status") == "error" else None
        error = error if isinstance(error, dict) else {}
        details = error.get("details")
        details = details if isinstance(details, dict) else {}
        root = (payload or {}).get("root_uri")
        operations = (payload or {}).get("operations")
        single = False
        if (isinstance(root, str) and isinstance(operations, list) and len(operations) == 1
            and payload.get("wait") is False):
            op = operations[0]
            uri = op.get("uri") if isinstance(op, dict) else None
            if (isinstance(uri, str) and uri.rpartition("/")[0] == root
                and set(op) == {"uri", "mode", "content_base64"}
                and op.get("mode") in ("create", "upsert")):
                try:
                    single = self._uri(root) == root and self._uri(uri) == uri
                except ValueError:
                    pass
        return OpenVikingHTTPError(
            status, method=method, route=route, single_operation=single,
            code=error.get("code"), conflict_type=details.get("conflict_type"),
            retryable=details.get("retryable"),
            resource_matches=isinstance(root, str) and details.get("resource") == root)

    def _request(self, method, route, *, query=None, payload=None, raw=False, _deadline=None):
        url = urlsplit(self.config.endpoint)
        transport = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        def remaining():
            if _deadline is None:
                return self.config.timeout
            budget = min(self.config.timeout, _deadline - time.monotonic())
            if budget <= 0:
                raise TimeoutError
            return budget

        connection = transport(url.hostname, url.port, timeout=self.config.timeout)
        headers = {"X-API-Key": self.config.api_key, "Accept-Encoding": "identity",
                   "Accept": "application/octet-stream" if raw else "application/json"}
        body = None
        if payload is not None:
            body = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("ascii")
            headers["Content-Type"] = "application/json"
        target = route + ("?" + urlencode(query) if query else "")
        cap = self.config.max_file_bytes if raw else 2 * 1024 * 1024
        response = None
        try:
            connection.timeout = remaining()
            connection.request(method, target, body=body, headers=headers)
            # getresponse may detach connection.sock for Connection: close.
            response_socket = connection.sock
            if response_socket is not None:
                response_socket.settimeout(remaining())
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                # Including 3xx: never follow Location or send credentials there.
                # An unreadable/oversized envelope is never evidence for retry.
                error_data = b""
                try:
                    if response.getheader("Content-Encoding", "identity").lower() == "identity":
                        declared = response.getheader("Content-Length")
                        if declared is None or 0 <= int(declared) <= 32 * 1024:
                            chunks = bytearray()
                            while len(chunks) <= 32 * 1024:
                                if response_socket is not None:
                                    response_socket.settimeout(remaining())
                                else:
                                    remaining()
                                chunk = response.read1(32 * 1024 + 1 - len(chunks))
                                if not chunk:
                                    break
                                chunks.extend(chunk)
                                if response.isclosed():
                                    break
                            if len(chunks) <= 32 * 1024 and (declared is None or len(chunks) == int(declared)):
                                error_data = bytes(chunks)
                except (ValueError, OSError, http.client.HTTPException):
                    pass
                raise self._http_error(response.status, error_data, method, route, payload)
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise OpenVikingProtocolError("unexpected response content encoding")
            declared = response.getheader("Content-Length")
            if declared is not None:
                try:
                    length = int(declared)
                except ValueError:
                    raise OpenVikingProtocolError("invalid response length") from None
                if length < 0:
                    raise OpenVikingProtocolError("invalid response length")
                if length > cap:
                    if raw:
                        raise FileTooLarge("remote file exceeds provider byte limit")
                    raise OpenVikingProtocolError("metadata response exceeds bound")
            data = response.read(cap + 1)
            if len(data) > cap:
                if raw:
                    raise FileTooLarge("remote file exceeds provider byte limit")
                raise OpenVikingProtocolError("metadata response exceeds bound")
            if declared is not None and len(data) != length:
                raise OpenVikingProtocolError("incomplete response body")
        except (OSError, http.client.HTTPException):
            raise OpenVikingTransportError("OpenViking transport failed; no retry performed") from None
        finally:
            if response is not None:
                response.close()
            connection.close()
        if raw:
            return data
        try:
            envelope = json.loads(data)
        except (ValueError, UnicodeError, RecursionError):
            raise OpenVikingProtocolError("invalid OpenViking JSON response") from None
        if not isinstance(envelope, dict) or envelope.get("status") != "ok" or "result" not in envelope:
            raise OpenVikingProtocolError("unexpected OpenViking response envelope")
        return envelope["result"]

    def download(self, uri):
        return self._request("GET", "/api/v1/content/download", query={"uri": self._uri(uri)}, raw=True)

    def stat(self, uri):
        try:
            return self._request("GET", "/api/v1/fs/stat", query={"uri": self._uri(uri)})
        except OpenVikingHTTPError as exc:
            if exc.status == 404:
                raise FileNotFoundError("remote path not found") from None
            raise

    def ls(self, uri, *, limit=200, offset=0):
        if type(limit) is not int or not 1 <= limit <= 1000 or type(offset) is not int or offset < 0:
            raise ValueError("invalid listing bounds")
        return self._request("GET", "/api/v1/fs/ls", query={
            "uri": self._uri(uri), "simple": "false", "recursive": "false",
            "output": "original", "show_all_hidden": "true", "node_limit": limit,
            "offset": offset, "sort_by": "name", "sort_order": "asc"})

    def mkdir(self, uri):
        return self._request("POST", "/api/v1/fs/mkdir", payload={"uri": self._uri(uri)})

    def batch_write(self, uri, data, *, create_only=False, _deadline=None):
        if type(create_only) is not bool:
            raise ValueError("create_only must be a boolean")
        if not isinstance(data, bytes):
            raise TypeError("content must be bytes; text encoding belongs to the owner")
        if len(data) > self.config.max_file_bytes:
            raise FileTooLarge("OpenViking binary writes support at most 8 MiB")
        uri = self._uri(uri)
        # Never lock above the configured root; Store provisions this parent.
        root = self._uri(uri.rpartition("/")[0])
        return self._request("POST", "/api/v1/content/batch-write", payload={
            "root_uri": root,
            "operations": [{"uri": uri,
                            "content_base64": base64.b64encode(data).decode("ascii"),
                            "mode": "create" if create_only else "upsert"}],
            "wait": False}, _deadline=_deadline)

    def mv(self, source, target):
        return self._request("POST", "/api/v1/fs/mv", payload={
            "from_uri": self._uri(source), "to_uri": self._uri(target)})

    def rm(self, uri, *, recursive=False):
        if type(recursive) is not bool:
            raise ValueError("recursive must be a boolean")
        return self._request("DELETE", "/api/v1/fs", query={
            "uri": self._uri(uri), "recursive": "true" if recursive else "false", "wait": "false"})

    def find(self, uri, query, limit=20):
        """Native scoped retrieval only: no planner, content expansion or root search."""
        if not isinstance(query, str) or not query.strip() or len(query) > 2000 or any(ord(c) < 32 for c in query):
            raise ValueError("query must contain 1..2000 characters without control characters")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        uri = self._uri(uri)
        if uri == self.config.root_uri:
            raise ValueError("find requires an explicit non-root branch")
        relative = uri[len(self.config.root_uri) + 1:]
        if normalize_path(relative) != relative or any(p.startswith(".") for p in relative.split("/")):
            raise ValueError("find requires a canonical visible branch")
        return self._request("POST", "/api/v1/search/find", payload={
            "target_uri": uri, "query": query.strip(), "limit": limit,
            "level": 2, "read_content": False, "include_provenance": False})
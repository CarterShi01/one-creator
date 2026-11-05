"""Single private owner facade; no OC cookies, server imports or transcript store."""
import asyncio
import base64
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlsplit
from aiohttp import web, ClientSession, ClientTimeout


ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}\Z")


def create_app(*, origin, password, upstream, api_key, static=None, secure=True):
    parts = urlsplit(origin)
    if (parts.scheme not in {"https", "http"} or not parts.netloc or parts.path or
            parts.query or parts.fragment or parts.username or len(password) < 24 or not api_key):
        raise ValueError("explicit private origin, strong password and native key required")
    if not secure and (parts.hostname not in {"127.0.0.1", "localhost", "::1"}):
        raise ValueError("insecure mock facade only allowed on loopback")
    endpoint = urlsplit(upstream)
    if endpoint.scheme not in {"http", "https"} or not endpoint.hostname or endpoint.username or endpoint.query or endpoint.fragment:
        raise ValueError("invalid native endpoint")
    sessions = {}
    cookie = "__Host-hermes-mock" if secure else "hermes-mock-loopback"

    @web.middleware
    async def boundary(request, handler):
        if request.host != parts.netloc:
            raise web.HTTPForbidden()
        if request.headers.get("Origin") not in {None, origin}:
            raise web.HTTPForbidden()
        if request.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
            raise web.HTTPForbidden()
        if request.method not in {"GET", "HEAD"}:
            if request.headers.get("Origin") != origin:
                raise web.HTTPForbidden()
            if request.content_type != "application/json":
                raise web.HTTPUnsupportedMediaType()
        if request.path.startswith("/api/") and request.path != "/api/auth/login":
            if sessions.get(request.cookies.get(cookie, ""), 0) <= time.time():
                raise web.HTTPUnauthorized()
        response = await handler(request)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "Content-Security-Policy": "frame-ancestors 'none'"})
        return response

    app = web.Application(middlewares=[boundary], client_max_size=65536)

    async def login(request):
        body = await request.json()
        if not isinstance(body, dict) or not isinstance(body.get("password"), str):
            raise web.HTTPBadRequest()
        if not hmac.compare_digest(body["password"].encode(), password.encode()):
            raise web.HTTPUnauthorized()
        now = time.time()
        for key in list(sessions):
            if sessions[key] <= now:
                del sessions[key]
        if len(sessions) >= 32:
            raise web.HTTPTooManyRequests()
        ident = secrets.token_urlsafe(32)
        sessions[ident] = now + 3600
        response = web.json_response({"ok": True})
        response.set_cookie(cookie, ident, httponly=True, secure=secure, samesite="Strict", path="/", max_age=3600)
        return response

    async def logout(request):
        sessions.pop(request.cookies.get(cookie, ""), None)
        response = web.json_response({"ok": True})
        response.del_cookie(cookie, path="/")
        return response

    async def native(method, path, payload=None):
        # No proxy inheritance, redirects, browser headers, cookies or OC credential.
        async with ClientSession(timeout=ClientTimeout(total=30), trust_env=False) as client:
            async with client.request(method, upstream.rstrip("/") + path, json=payload,
                headers={"Authorization": "Bearer " + api_key}, allow_redirects=False) as response:
                raw = await response.content.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise web.HTTPBadGateway()
                if response.status >= 300:
                    raise web.HTTPBadGateway(reason="native operation rejected")
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise web.HTTPBadGateway()
                return value

    async def api(request):
        tail = request.match_info["tail"]
        pieces = tail.split("/")
        if any(not ID.fullmatch(item) for item in pieces):
            raise web.HTTPNotFound()
        if tail == "capabilities" and request.method == "GET":
            return web.json_response({"ok": True, "resident": True, "capabilities": await native("GET", "/v1/capabilities")})
        if tail == "sessions" and request.method == "GET":
            return web.json_response({"ok": True, "sessions": await native("GET", "/api/sessions")})
        if len(pieces) == 2 and pieces[0] == "sessions" and request.method == "GET":
            value = await native("GET", "/api/sessions/" + pieces[1])
            messages = await native("GET", "/api/sessions/" + pieces[1] + "/messages")
            return web.json_response({"ok": True, "session": {**value.get("session", value), "messages": messages.get("data", [])}})
        if tail == "turns" and request.method == "POST":
            body = await request.json()
            if not isinstance(body, dict) or set(body) - {"message", "session_id", "context_ref"}:
                raise web.HTTPBadRequest()
            message = body.get("message")
            ident = body.get("session_id") or "mock_" + secrets.token_hex(16)
            if not isinstance(message, str) or not message.strip() or len(message) > 4000 or not ID.fullmatch(ident):
                raise web.HTTPBadRequest()
            if body.get("context_ref"):
                # No server-side OC authorization or fact injection on the private facade.
                raise web.HTTPBadRequest(reason="OC context must be resolved through ordinary MCP")
            value = await native("POST", "/v1/runs", {"input": message, "session_id": ident},)
            return web.json_response({"ok": True, **value, "session_id": ident})
        if len(pieces) in {2, 3} and pieces[0] == "runs":
            ident = pieces[1]
            path = "/v1/runs/" + ident
            if len(pieces) == 2 and request.method == "GET":
                value = await native("GET", path)
                approval = value.get("approval") or {}
                return web.json_response({"ok": True, **{k: value.get(k) for k in ("run_id", "session_id", "status", "last_event_id", "terminal_state")},
                    "pending_approval_id": approval.get("request_id"), "active_controls": ["stop", "steer"]})
            if len(pieces) == 3 and pieces[2] == "events" and request.method == "GET":
                async with ClientSession(timeout=ClientTimeout(total=3600), trust_env=False) as client:
                    async with client.get(upstream.rstrip("/") + path + "/events",
                        headers={"Authorization": "Bearer " + api_key}, allow_redirects=False) as source:
                        if source.status != 200:
                            raise web.HTTPBadGateway()
                        response = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store"})
                        await response.prepare(request)
                        total = 0
                        async for chunk in source.content.iter_chunked(16384):
                            total += len(chunk)
                            if total > 8_000_000 or sessions.get(request.cookies.get(cookie, ""), 0) <= time.time():
                                break
                            await response.write(chunk)
                        return response
            if len(pieces) == 3 and request.method == "POST":
                action = pieces[2]
                body = await request.json()
                if not isinstance(body, dict):
                    raise web.HTTPBadRequest()
                if action == "stop":
                    payload, suffix = {}, "stop"
                elif action == "approval":
                    payload, suffix = {"request_id": body.get("approval_id"), "choice": body.get("choice")}, "approval"
                    if payload["choice"] not in {"once", "session", "always", "deny"} or not payload["request_id"]:
                        raise web.HTTPBadRequest()
                elif action in {"messages", "clarification"}:
                    text = body.get("message", body.get("response"))
                    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
                        raise web.HTTPBadRequest()
                    payload, suffix = {"message": text}, "steer"
                else:
                    raise web.HTTPNotFound()
                return web.json_response(await native("POST", path + "/" + suffix, payload))
        raise web.HTTPNotFound()

    async def index(request):
        if static is None:
            raise web.HTTPNotFound()
        admitted = sessions.get(request.cookies.get(cookie, ""), 0) > time.time()
        new_cookie = None
        if not admitted:
            header = request.headers.get("Authorization", "")
            try:
                user, supplied = base64.b64decode(header.removeprefix("Basic "), validate=True).decode().split(":", 1)
                admitted = header.startswith("Basic ") and user == "owner" and hmac.compare_digest(supplied.encode(), password.encode())
            except (ValueError, UnicodeError):
                admitted = False
            if not admitted:
                raise web.HTTPUnauthorized(headers={"WWW-Authenticate": 'Basic realm="Hermes private mock", charset="UTF-8"'})
            if len(sessions) >= 32:
                raise web.HTTPTooManyRequests()
            new_cookie = secrets.token_urlsafe(32)
            sessions[new_cookie] = time.time() + 3600
        base = Path(static).resolve()
        name = request.match_info.get("path") or "index.html"
        file = base / name
        if not file.resolve().is_relative_to(base) or file.is_symlink():
            raise web.HTTPNotFound()
        if not file.is_file() and "." not in name:
            file = base / "index.html"
        if not file.is_file():
            raise web.HTTPNotFound()
        response = web.FileResponse(file)
        if new_cookie:
            response.set_cookie(cookie, new_cookie, httponly=True, secure=secure, samesite="Strict", path="/", max_age=3600)
        return response

    app.router.add_post("/api/auth/login", login)
    app.router.add_post("/api/auth/logout", logout)
    app.router.add_route("*", "/api/assistant/{tail:.*}", api)
    app.router.add_route("GET", "/{path:.*}", index)
    return app


if __name__ == "__main__":
    origin = os.environ["HERMES_MOCK_ORIGIN"]
    web.run_app(create_app(origin=origin, password=os.environ["HERMES_MOCK_PASSWORD"],
        upstream="http://hermes-agent:8643", api_key=os.environ["HERMES_CONVERSATION_API_KEY"],
        static=os.environ.get("HERMES_MOCK_STATIC", "/ui"), secure=origin.startswith("https://")),
        host="0.0.0.0", port=8788, access_log=None)
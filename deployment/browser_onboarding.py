"""One-shot loopback form for Personal model-provider onboarding."""

from __future__ import annotations

import http.cookies
import secrets
import time
import urllib.parse
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from deployment.onboarding import OnboardingError, model_provider_from_values

_MAX_BODY_BYTES = 12 * 1024


class BrowserOnboardingUnavailable(OnboardingError):
    """No local browser accepted the loopback setup URL."""


def _page(*, action: str, nonce: str, csrf: str, error: bool = False) -> bytes:
    error_html = (
        '<p class="error" role="alert">Check all four values. Nothing was saved.</p>'
        if error else ""
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Connect your model · ContextOctopus</title>
  <style nonce="{nonce}">
    :root {{
      color-scheme: light;
      --canvas: #f4f7fa;
      --paper: #fbfcfd;
      --ink: #0b1117;
      --graphite: #5c6974;
      --rule: #d7dee5;
      --signal: #007b83;
      --depth: #4f46a5;
      --danger: #8f2026;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      min-height: 100dvh;
      margin: 0;
      color: var(--ink);
      background: var(--canvas);
      font-family: "Red Hat Text", Aptos, system-ui, sans-serif;
    }}
    main {{
      display: grid;
      width: min(1040px, calc(100% - 32px));
      min-height: 100dvh;
      margin: 0 auto;
      grid-template-columns: minmax(0, 1fr) 300px;
      align-items: center;
      gap: clamp(32px, 7vw, 96px);
      padding: 56px 0;
    }}
    .setup {{ padding: clamp(28px, 5vw, 64px); border-top: 3px solid var(--signal); background: var(--paper); box-shadow: 0 24px 80px rgb(11 17 23 / 9%); }}
    .eyebrow, .rail small {{ color: var(--signal); font: 700 11px/1.2 "Red Hat Mono", ui-monospace, monospace; letter-spacing: .12em; text-transform: uppercase; }}
    h1 {{ max-width: 620px; margin: 18px 0 12px; font-family: "Red Hat Display", Aptos Display, system-ui, sans-serif; font-size: clamp(38px, 6vw, 66px); font-weight: 540; letter-spacing: -.052em; line-height: .98; }}
    .intro {{ max-width: 590px; margin: 0 0 36px; color: var(--graphite); font-size: 15px; line-height: 1.65; }}
    form {{ display: grid; gap: 22px; }}
    label {{ display: grid; gap: 8px; font-weight: 680; }}
    label span {{ color: var(--graphite); font-size: 12px; font-weight: 450; line-height: 1.45; }}
    input {{ width: 100%; min-height: 48px; padding: 0 14px; border: 1px solid #b9c4ce; border-radius: 0; color: var(--ink); background: #fff; font: 500 15px/1.2 "Red Hat Text", Aptos, system-ui, sans-serif; }}
    input:focus-visible, button:focus-visible {{ outline: 3px solid rgb(0 123 131 / 24%); outline-offset: 2px; border-color: var(--signal); }}
    .pair {{ display: grid; grid-template-columns: minmax(0, 1fr) 150px; gap: 16px; }}
    button {{ min-height: 52px; margin-top: 6px; padding: 0 20px; border: 0; color: #fff; background: var(--ink); font: 720 15px/1 "Red Hat Text", Aptos, system-ui, sans-serif; cursor: pointer; }}
    button:hover {{ background: var(--signal); }}
    .error {{ margin: 0; padding: 12px 14px; border-left: 3px solid var(--danger); color: var(--danger); background: #fff2f1; font-size: 13px; }}
    .rail {{ align-self: stretch; display: grid; align-content: center; gap: 26px; padding-left: 26px; border-left: 1px solid var(--rule); }}
    .rail h2 {{ margin: 0; font-family: "Red Hat Display", Aptos Display, system-ui, sans-serif; font-size: 24px; letter-spacing: -.025em; }}
    .custody {{ display: grid; gap: 0; margin: 0; }}
    .custody div {{ position: relative; display: grid; gap: 4px; min-height: 66px; padding-left: 30px; }}
    .custody div::before {{ position: absolute; top: 4px; left: 2px; width: 10px; height: 10px; border: 3px solid var(--canvas); border-radius: 50%; background: var(--signal); box-shadow: 0 0 0 1px var(--signal); content: ""; }}
    .custody div:not(:last-child)::after {{ position: absolute; top: 18px; bottom: 0; left: 8px; width: 1px; background: var(--rule); content: ""; }}
    .custody dt {{ font-weight: 720; }}
    .custody dd {{ margin: 0; color: var(--graphite); font-size: 12px; line-height: 1.5; }}
    .local {{ margin: 0; padding: 14px; border-left: 3px solid var(--depth); color: #343066; background: #f0effb; font-size: 12px; line-height: 1.55; }}
    @media (max-width: 760px) {{
      main {{ grid-template-columns: 1fr; align-content: start; padding: 24px 0 40px; }}
      .setup {{ padding: 30px 22px; }}
      .pair {{ grid-template-columns: 1fr; }}
      .rail {{ padding: 26px 0 0; border-top: 1px solid var(--rule); border-left: 0; }}
    }}
    @media (prefers-reduced-motion: no-preference) {{ button {{ transition: background-color 120ms ease; }} }}
  </style>
</head>
<body>
  <main>
    <section class="setup" aria-labelledby="title">
      <div class="eyebrow">Private setup · Model access</div>
      <h1 id="title">Connect the model your brain will use.</h1>
      <p class="intro">Add one OpenAI-compatible embedding endpoint. ContextOctopus uses it to organize your private Project, Work, and Expert context.</p>
      {error_html}
      <form method="post" action="{action}" autocomplete="off">
        <input type="hidden" name="csrf" value="{csrf}">
        <label>API endpoint
          <input name="endpoint" type="url" inputmode="url" placeholder="https://api.openai.com/v1" maxlength="2048" required autofocus>
          <span>Public endpoints must use HTTPS. Local endpoints can use loopback or a private address.</span>
        </label>
        <div class="pair">
          <label>Embedding model
            <input name="model" type="text" placeholder="text-embedding-3-small" maxlength="256" required>
          </label>
          <label>Dimension
            <input name="dimension" type="number" inputmode="numeric" min="1" max="65536" placeholder="1536" required>
          </label>
        </div>
        <label>API key
          <input name="api_key" type="password" maxlength="4096" required>
          <span>Stored only in this Instance. It is never sent to ContextOctopus Home.</span>
        </label>
        <button type="submit">Save model access</button>
      </form>
    </section>
    <aside class="rail" aria-label="Data custody">
      <small>Where the key goes</small>
      <h2>One short path. No cloud copy.</h2>
      <dl class="custody">
        <div><dt>This browser</dt><dd>You enter the key on a loopback-only page.</dd></div>
        <div><dt>This machine</dt><dd>The installer writes owner-only Instance configuration.</dd></div>
        <div><dt>Your provider</dt><dd>The private runtime calls the endpoint you selected.</dd></div>
      </dl>
      <p class="local">This page is served from 127.0.0.1 for this setup only. It closes as soon as the values validate.</p>
    </aside>
  </main>
</body>
</html>""".encode()


def _success_page(nonce: str) -> bytes:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Model connected · ContextOctopus</title>
<style nonce="{nonce}">body{{display:grid;min-height:100dvh;place-items:center;margin:0;padding:24px;color:#0b1117;background:#f4f7fa;font-family:Aptos,system-ui,sans-serif}}main{{width:min(560px,100%);padding:56px;border-top:3px solid #007b83;background:#fbfcfd;box-shadow:0 24px 80px rgb(11 17 23 / 9%)}}small{{color:#007b83;font:700 11px/1.2 ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase}}h1{{margin:18px 0 12px;font-size:42px;letter-spacing:-.04em;line-height:1}}p{{margin:0;color:#5c6974;line-height:1.65}}</style></head>
<body><main><small>Private setup</small><h1>Model access saved.</h1><p>Return to the terminal. Installation is continuing on this machine.</p></main></body></html>""".encode()


class _SetupServer(HTTPServer):
    result: dict[str, str] | None = None
    token: str
    csrf: str
    style_nonce: str
    setup_path: str


class _Handler(BaseHTTPRequestHandler):
    server: _SetupServer
    server_version = "ContextOctopus"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _headers(self, status: int, body: bytes, *, cookie: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
            f"style-src 'nonce-{self.server.style_nonce}'; form-action 'self'",
        )
        if cookie:
            self.send_header(
                "Set-Cookie",
                f"contextoctopus_setup={self.server.token}; Path=/; HttpOnly; SameSite=Strict",
            )
        self.end_headers()
        self.wfile.write(body)

    def _reject(self, status: int) -> None:
        self._headers(status, b"Request rejected.")

    def do_GET(self) -> None:
        if self.path == "/favicon.ico":
            self._headers(204, b"")
            return
        if self.path != self.server.setup_path:
            self._reject(404)
            return
        body = _page(
            action=self.server.setup_path,
            nonce=self.server.style_nonce,
            csrf=self.server.csrf,
        )
        self._headers(200, body, cookie=True)

    def do_POST(self) -> None:
        if self.path != self.server.setup_path:
            self._reject(404)
            return
        expected_origin = f"http://127.0.0.1:{self.server.server_port}"
        content_length = self.headers.get("Content-Length", "")
        content_type = self.headers.get_content_type()
        cookies = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        session = cookies.get("contextoctopus_setup")
        if (
            not content_length.isascii()
            or not content_length.isdecimal()
            or not 1 <= int(content_length) <= _MAX_BODY_BYTES
            or content_type != "application/x-www-form-urlencoded"
            or self.headers.get("Origin") != expected_origin
            or session is None
            or not secrets.compare_digest(session.value, self.server.token)
        ):
            self._reject(400)
            return
        raw = self.rfile.read(int(content_length))
        try:
            values = urllib.parse.parse_qs(
                raw.decode("utf-8"),
                keep_blank_values=True,
                strict_parsing=True,
                max_num_fields=5,
            )
        except (UnicodeDecodeError, ValueError):
            self._reject(400)
            return
        expected = {"csrf", "endpoint", "model", "dimension", "api_key"}
        if set(values) != expected or any(len(items) != 1 for items in values.values()) \
                or not secrets.compare_digest(values["csrf"][0], self.server.csrf):
            self._reject(400)
            return
        try:
            result = model_provider_from_values(
                endpoint=values["endpoint"][0],
                api_key=values["api_key"][0],
                model=values["model"][0],
                dimension=values["dimension"][0],
            )
        except OnboardingError:
            body = _page(
                action=self.server.setup_path,
                nonce=self.server.style_nonce,
                csrf=self.server.csrf,
                error=True,
            )
            self._headers(422, body, cookie=True)
            return
        self.server.result = result
        self._headers(200, _success_page(self.server.style_nonce), cookie=True)


def collect_model_provider_in_browser(
    *,
    open_browser: Callable[[str], bool] = webbrowser.open,
    timeout_seconds: int = 600,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, str]:
    """Collect four values on a one-shot loopback page without echoing the key."""
    if type(timeout_seconds) is not int or not 30 <= timeout_seconds <= 1800:
        raise OnboardingError("browser setup timeout must be between 30 and 1800 seconds")
    server = _SetupServer(("127.0.0.1", 0), _Handler)
    server.timeout = 0.25
    server.token = secrets.token_urlsafe(32)
    server.csrf = secrets.token_urlsafe(32)
    server.style_nonce = secrets.token_urlsafe(18)
    server.setup_path = "/setup/" + server.token
    url = f"http://127.0.0.1:{server.server_port}{server.setup_path}"
    try:
        try:
            opened = bool(open_browser(url))
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            raise BrowserOnboardingUnavailable("local browser is unavailable")
        deadline = clock() + timeout_seconds
        while server.result is None and clock() < deadline:
            server.handle_request()
        if server.result is None:
            raise OnboardingError("browser model setup timed out")
        return dict(server.result)
    finally:
        server.server_close()

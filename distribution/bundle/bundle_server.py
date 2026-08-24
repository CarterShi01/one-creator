#!/usr/bin/env python3
"""Distribution-owned, read-only bundle endpoint.

This is a standalone Distribution service, never an ``oc_app`` tool and never
a route mounted by the retired Brain process.  It only serves release artifacts
and a stamped bootstrap script; all business MCP traffic goes directly to the
Contexture OC App endpoint.

Routes:
  GET /oc                     → the oc client script
  GET /bundle/<hand>          → <hand>.tar.gz, pulled by oc join/sync
  GET /bundle/<hand>/manifest → <hand>.manifest.json, for version comparison

Usage: python3 distribution/bundle/bundle_server.py [--port 8950] [--bundles <dir>]
"""
import argparse
import http.server
import json
import os
import sys
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))
_DISTRIBUTION = os.path.dirname(_HERE)
_REPO = os.path.dirname(_DISTRIBUTION)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
from distribution.bundle.service import ReleaseCatalog, ReleaseCorrupt, ReleaseNotFound, render_launcher
_DEFAULT_BUNDLES = os.path.join(_DISTRIBUTION, ".gen", "releases")
_OC = os.path.join(_DISTRIBUTION, "cli", "oc")
BUNDLES = _DEFAULT_BUNDLES
_HANDS = {"cc": "claude-code", "codex": "codex", "hermes": "hermes"}
APP_MCP_URL = ""
PUBLIC_URL = ""

def _private_token() -> str: return os.environ.get("OC_DISTRIBUTION_API_TOKEN", "").strip()


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/octet-stream"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?", 1)[0].rstrip("/")
        if p == "/oc":
            base = PUBLIC_URL.rstrip("/") or f"http://{self.headers.get('Host', '')}".rstrip("/")
            # The seam stamps one application URL.  APP_MCP_URL is retained
            # only so old launch invocations can fail closed on conflicting
            # endpoints during the migration window.
            if APP_MCP_URL and APP_MCP_URL.rstrip("/") != base:
                source = open(_OC, "rb").read()
                source = source.replace(b"__OC_APP_BASE_URL__", APP_MCP_URL.rstrip("/").encode())
                source = source.replace(b"__OC_APP_MCP_URL__", APP_MCP_URL.rstrip("/").encode())
                return self._send(200, render_launcher(base_url=base, source=source), "text/x-shellscript")
            return self._send(200, render_launcher(base_url=base), "text/x-shellscript")
        if p.startswith("/bundle/"):
            rest = p[len("/bundle/"):]
            manifest = rest.endswith("/manifest")
            hand = rest[:-len("/manifest")] if manifest else rest
            catalog = ReleaseCatalog(Path(BUNDLES), Path(_REPO) / "runner" / ".gen" / "release")
            try:
                release = catalog.resolve(hand)
                body = release.manifest_bytes if manifest else release.artifact_bytes()
            except ReleaseNotFound:
                return self._send(404, "release not found (build_release.py 先跑?)\n".encode(), "text/plain")
            except ReleaseCorrupt:
                return self._send(500, b"release corrupt\n", "text/plain")
            return self._send(200, body, "application/json" if manifest else "application/gzip")
        self._send(404, b"routes: /oc  /bundle/<hand>  /bundle/<hand>/manifest\n", "text/plain")

    def log_message(self, *a):  # silent
        pass


def main():
    global APP_MCP_URL, BUNDLES, PUBLIC_URL
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("OC_DISTRIBUTION_PORT", "8950")))
    ap.add_argument("--bundles", default=_DEFAULT_BUNDLES)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--app-mcp-url", default=os.environ.get("OC_APP_MCP_URL", ""))
    ap.add_argument("--public-url", default=os.environ.get("OC_DISTRIBUTION_URL", ""))
    a = ap.parse_args()
    BUNDLES = a.bundles
    APP_MCP_URL = a.app_mcp_url
    PUBLIC_URL = a.public_url
    srv = http.server.HTTPServer((a.host, a.port), Handler)
    print(f"bundle 端点 http://{a.host}:{a.port}  (/oc /bundle/<hand>) ← {BUNDLES}")
    srv.serve_forever()


if __name__ == "__main__":
    main()

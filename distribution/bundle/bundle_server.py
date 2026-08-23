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

_HERE = os.path.dirname(os.path.abspath(__file__))
_DISTRIBUTION = os.path.dirname(_HERE)
_REPO = os.path.dirname(_DISTRIBUTION)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
from distribution import admission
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
        # Public gateways need only the hash ledger to verify a presented
        # token; it contains neither plaintext credentials nor owner labels.
        if p == "/admission":
            return self._json(200, admission.export_public())
        if p == "/oc":
            with open(_OC, "rb") as f:
                script = f.read().decode("utf-8")
            base = PUBLIC_URL.rstrip("/") or f"http://{self.headers.get('Host', '')}".rstrip("/")
            script = script.replace("__OC_DISTRIBUTION_URL__", base)
            script = script.replace("__OC_APP_MCP_URL__", APP_MCP_URL.rstrip("/"))
            return self._send(200, script.encode("utf-8"), "text/x-shellscript")
        if p.startswith("/bundle/"):
            rest = p[len("/bundle/"):]
            if rest.endswith("/manifest"):
                hand = rest[:-len("/manifest")]
                target = _HANDS.get(hand)
                if hand == "runner":
                    fp = os.path.join(_REPO, "runner", ".gen", "release", "runner.manifest.json")
                else:
                    fp = os.path.join(BUNDLES, f"{target}.manifest.json") if target else ""
                ctype = "application/json"
            else:
                hand = rest
                target = _HANDS.get(hand)
                if hand == "runner":
                    fp = os.path.join(_REPO, "runner", ".gen", "release", "runner.tar.gz")
                else:
                    fp = os.path.join(BUNDLES, f"{target}.tar.gz") if target else ""
                ctype = "application/gzip"
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    return self._send(200, f.read(), ctype)
            return self._send(404, "release not found (build_release.py 先跑?)\n".encode(), "text/plain")
        self._send(404, b"routes: /oc  /bundle/<hand>  /bundle/<hand>/manifest\n", "text/plain")

    def _private(self):
        return bool(_private_token()) and self.headers.get("Authorization") == "Bearer " + _private_token()

    def _json(self, code, value): self._send(code, json.dumps(value, ensure_ascii=False).encode(), "application/json")

    def do_POST(self):
        if not self._private(): return self._json(401, {"error": "unauthorized"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 4096: raise ValueError
            body = json.loads(self.rfile.read(length).decode())
            if not isinstance(body, dict): raise ValueError
        except Exception: return self._json(400, {"error": "invalid_body"})
        owner = self.headers.get("X-OC-Principal", "").strip()
        try:
            if self.path == "/v1/hands" and body.get("list") is True:
                return self._json(200, {"ok": True, "hands": admission.list_for_owner(owner)})
            if self.path == "/v1/hands": return self._json(201, admission.issue(str(body.get("label") or ""), owner=owner, engine=str(body.get("engine") or "cc")))
            if self.path == "/v1/admission": return self._json(200, admission.export_public())
            return self._json(404, {"error": "not_found"})
        except (ValueError, PermissionError) as error: return self._json(400, {"error": str(error)})

    def do_DELETE(self):
        if not self._private(): return self._json(401, {"error": "unauthorized"})
        owner = self.headers.get("X-OC-Principal", "").strip()
        label = self.path.removeprefix("/v1/hands/")
        if not label or self.path == label: return self._json(404, {"error": "not_found"})
        return self._json(200, {"ok": True}) if admission.revoke_for_owner(label, owner=owner) else self._json(404, {"error": "not_found"})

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

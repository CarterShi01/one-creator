#!/usr/bin/env python3
"""serve/bundle_server.py — bundle 分发端点(ADR 0055 §2)。

生产端点 = **brain-mcp 加一条只读 GET 路由**(创始人 2026-07-02 拍;patch 见 serve/README.md)。
本独立 server = ① 本地/CI 测试分发路;② brain-mcp 路由未部署时的兜底。tailnet 私域;bundle secret-free。

路由:
  GET /oc                     → oc 客户端脚本(`curl http://<脑>/oc | sh` 上手第一步)
  GET /bundle/<hand>          → <hand>.tar.gz(oc join/sync 拉取)
  GET /bundle/<hand>/manifest → <hand>.manifest.json(版本对比,sync 判 no-op)

用法:python3 serve/bundle_server.py [--port 8930] [--bundles <dir>]
"""
import argparse
import http.server
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_MZ = os.path.dirname(_HERE)
_DEFAULT_BUNDLES = os.path.join(os.path.dirname(_MZ), ".gen", "bundles")
_OC = os.path.join(_MZ, "client", "oc")
BUNDLES = _DEFAULT_BUNDLES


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
            with open(_OC, "rb") as f:
                return self._send(200, f.read(), "text/x-shellscript")
        if p.startswith("/bundle/"):
            rest = p[len("/bundle/"):]
            if rest.endswith("/manifest"):
                hand = rest[:-len("/manifest")]
                fp = os.path.join(BUNDLES, f"{hand}.manifest.json")
                ctype = "application/json"
            else:
                hand = rest
                fp = os.path.join(BUNDLES, f"{hand}.tar.gz")
                ctype = "application/gzip"
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    return self._send(200, f.read(), ctype)
            return self._send(404, "bundle not found (build_bundle.py 先跑?)\n".encode(), "text/plain")
        self._send(404, b"routes: /oc  /bundle/<hand>  /bundle/<hand>/manifest\n", "text/plain")

    def log_message(self, *a):  # 安静
        pass


def main():
    global BUNDLES
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("OC_BRAIN_PORT", "8930")))
    ap.add_argument("--bundles", default=_DEFAULT_BUNDLES)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    BUNDLES = a.bundles
    srv = http.server.HTTPServer((a.host, a.port), Handler)
    print(f"bundle 端点 http://{a.host}:{a.port}  (/oc /bundle/<hand>) ← {BUNDLES}")
    srv.serve_forever()


if __name__ == "__main__":
    main()

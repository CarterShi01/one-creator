#!/usr/bin/env python3
"""One-Creator — OAuth-Haiku shim (薄 glue,零依赖).

大脑/任意 Anthropic 客户端  →  本 shim  →  api.anthropic.com
shim 负责把订阅 OAuth token(claude setup-token 产出的 sk-ant-oat01-…)
注入为 `Authorization: Bearer` + `anthropic-beta: oauth-2025-04-20`,
让带 tools 的 Haiku 请求走 Claude Max 车道(已实测:Haiku 走 Max,Opus/Sonnet 被甩 overage)。

为什么要它:CLIProxyAPI(router)只能 --claude-login(被 Cloudflare 封),接不进 setup-token;
而大脑环境要保持干净(凭证不进大脑)。token 只活在本进程的 env 里。

env:
  CLAUDE_CODE_OAUTH_TOKEN   必填,sk-ant-oat01-… (来自 `claude setup-token`)
  PORT                      默认 8788
  FORCE_MODEL               可选,设了就把所有请求的 model 强制改成它
                            (如 claude-haiku-4-5-20251001 —— 防止误用 Opus/Sonnet 撞 overage);留空=透传
  SSL_CERT_FILE             仅 macOS framework Python 需要(指 /etc/ssl/cert.pem);Linux 不用设

用法:
  CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-… FORCE_MODEL=claude-haiku-4-5-20251001 python3 oauth-haiku-shim.py
然后把大脑的 Anthropic base_url 指向 http://127.0.0.1:8788
"""
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
PORT = int(os.environ.get("PORT", "8788"))
BIND = os.environ.get("BIND", "127.0.0.1")  # 裸进程默认本机;容器里设 0.0.0.0(别的容器才够得到)
FORCE_MODEL = os.environ.get("FORCE_MODEL", "").strip()
UPSTREAM = "https://api.anthropic.com/v1/messages"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):  # 简单健康检查
        self.send_response(200)
        self.send_header("content-type", "text/plain")
        self.send_header("connection", "close")
        self.end_headers()
        self.wfile.write(b"oauth-haiku-shim ok\n")

    def do_POST(self):
        if self.path.rstrip("/") != "/v1/messages":
            self.send_error(404, "only /v1/messages")
            return
        body = self.rfile.read(int(self.headers.get("content-length", 0) or 0))
        if FORCE_MODEL:
            try:
                d = json.loads(body)
                d["model"] = FORCE_MODEL
                body = json.dumps(d).encode()
            except Exception:
                pass
        req = urllib.request.Request(
            UPSTREAM, data=body, method="POST",
            headers={
                "authorization": f"Bearer {TOKEN}",        # ← shim 注入真 token,大脑无需知道
                "anthropic-version": "2023-06-01",
                "anthropic-beta": "oauth-2025-04-20",
                "content-type": "application/json",
                "accept": self.headers.get("accept", "application/json"),
            },
        )
        try:
            up = urllib.request.urlopen(req)
            status = up.status
        except urllib.error.HTTPError as e:
            up = e
            status = e.code
        except Exception as e:
            self.send_error(502, f"upstream error: {e}")
            return

        ct = up.headers.get("content-type", "application/json")
        self.send_response(status)
        for k, v in up.headers.items():
            if k.lower().startswith("anthropic-ratelimit"):  # 透传限流头,便于观测 Max 车道
                self.send_header(k, v)
        self.send_header("content-type", ct)
        self.send_header("connection", "close")  # HTTP/1.0 风格:写完即关,流式/非流式通吃
        self.end_headers()
        while True:                                # 分块转发,支持 SSE 流式
            chunk = up.read(2048)
            if not chunk:
                break
            self.wfile.write(chunk)
            self.wfile.flush()


if __name__ == "__main__":
    print(f"oauth-haiku-shim on {BIND}:{PORT}  (FORCE_MODEL={FORCE_MODEL or 'passthrough'})")
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()

#!/usr/bin/env python3
"""Private Cockpit read adapter for the native Notebook domain."""
from __future__ import annotations
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from .infrastructure import MarkdownGitNotebook
from .use_cases import read
def _token(): return os.environ.get("OC_NOTEBOOK_API_TOKEN","").strip()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*_): return
 def _send(self,c,b):
  x=json.dumps(b,ensure_ascii=False,separators=(",",":")).encode();self.send_response(c);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(x)));self.end_headers();self.wfile.write(x)
 def do_GET(self):
  if not _token() or self.headers.get("Authorization","")!="Bearer "+_token(): return self._send(401,{"error":"unauthorized"})
  p=urlparse(self.path)
  if p.path=="/health": return self._send(200,{"ok":True})
  if p.path!="/v1/notebook/read": return self._send(404,{"error":"not_found"})
  path=(parse_qs(p.query).get("path")or[""])[0]
  try: return self._send(200,read(MarkdownGitNotebook(),path,20_000))
  except Exception: return self._send(404,{"error":"not_found"})
def main():
 if not _token(): raise RuntimeError("OC_NOTEBOOK_API_TOKEN is required")
 ThreadingHTTPServer((os.environ.get("OC_NOTEBOOK_API_HOST","0.0.0.0"),int(os.environ.get("OC_NOTEBOOK_API_PORT","8945"))),Handler).serve_forever()
if __name__=="__main__":main()

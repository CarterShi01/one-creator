#!/usr/bin/env python3
"""Narrow Cockpit adapter for native Activity candidate dismissal."""
from __future__ import annotations
import json, os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .infrastructure import ObjectDbActivityRepository
from .use_cases import dismiss
def token(): return os.environ.get("OC_ACTIVITY_API_TOKEN","").strip()
class H(BaseHTTPRequestHandler):
 def log_message(self,*_):return
 def do_POST(self):
  if not token() or self.headers.get("Authorization","")!="Bearer "+token(): return self._send(401,{"error":"unauthorized"})
  if self.path!="/v1/activity/dismiss":return self._send(404,{"error":"not_found"})
  try:
   b=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0")or 0)).decode()or"{}"); v=dismiss(ObjectDbActivityRepository(),str(b["machine"]),b["entries"],at=lambda:datetime.now(timezone.utc).isoformat()); return self._send(200,{"ok":True,"dismissal":v.model_dump(mode="json")})
  except Exception:return self._send(400,{"error":"invalid_request"})
 def _send(self,c,b):
  x=json.dumps(b).encode();self.send_response(c);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(x)));self.end_headers();self.wfile.write(x)
def main():
 if not token():raise RuntimeError("OC_ACTIVITY_API_TOKEN is required")
 ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("OC_ACTIVITY_API_PORT","8947"))),H).serve_forever()
if __name__=="__main__":main()

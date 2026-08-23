#!/usr/bin/env python3
"""Private Cockpit adapter for one native ProjectIntent node read."""
from __future__ import annotations
import asyncio,json,os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts
from oc_app.channels import OneCreatorChannels
from .controllers import ProjectIntentRole
def _token():return os.environ.get("OC_PROJECT_INTENT_API_TOKEN","").strip()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*_):return
 def _send(self,c,b):
  x=json.dumps(b,ensure_ascii=False).encode();self.send_response(c);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(x)));self.end_headers();self.wfile.write(x)
 def do_POST(self):
  if not _token() or self.headers.get("Authorization","")!="Bearer "+_token():return self._send(401,{"error":"unauthorized"})
  if self.path!="/v1/project-intent/read":return self._send(404,{"error":"not_found"})
  try:
   b=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0")or 0)).decode()or"{}");p=self.headers.get("X-OC-Principal","").strip()
   if not p or not isinstance(b,dict):raise ValueError()
   api=SystemAPI(compile_parts(name="cockpit-intent",roots=(ProjectIntentRole,),channels=OneCreatorChannels(principal=p)).disclosure)
   return self._send(200,asyncio.run(api.invoke_read_only("project-intent/get-intent-node",{"node_ref":b.get("node_ref","")})))
  except Exception:return self._send(404,{"error":"not_found"})
def main():
 if not _token():raise RuntimeError("OC_PROJECT_INTENT_API_TOKEN is required")
 ThreadingHTTPServer((os.environ.get("OC_PROJECT_INTENT_API_HOST","0.0.0.0"),int(os.environ.get("OC_PROJECT_INTENT_API_PORT","8946"))),Handler).serve_forever()
if __name__=="__main__":main()

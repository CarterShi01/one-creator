#!/usr/bin/env python3
"""Narrow browser-session adapter for the native principal-scoped Desk."""
from __future__ import annotations
import base64, binascii, json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from oc_app.channels import OneCreatorChannels
from .use_cases import list_metadata, stat, read, write, mkdir, move, trash, restore

_OPS = {"list": list_metadata, "stat": stat, "read": read, "write": write, "mkdir": mkdir, "move": move, "trash": trash, "restore": restore}
_TEXT = ("application/json", "application/yaml", "application/x-ndjson")
def _token(): return os.environ.get("OC_DESK_API_TOKEN", "").strip()
def _error(error):
    name = type(error).__name__.lower()
    code = "not_found" if "notfound" in name else "conflict" if "conflict" in name else "quota_exceeded" if "quota" in name else "invalid_request" if isinstance(error, ValueError) else "unavailable"
    return {"ok": False, "error": {"code": code, "message": str(error)}}
def _read_payload(item):
    value = dict(item); data = value.pop("data")
    if str(value.get("mime_type") or "").startswith("text/") or value.get("mime_type") in _TEXT:
        try: value.update(content=data.decode("utf-8"), encoding="utf-8"); return value
        except UnicodeDecodeError: pass
    value.update(content=base64.b64encode(data).decode("ascii"), encoding="base64"); return value

class Handler(BaseHTTPRequestHandler):
    server_version = "oc-desk-api/1"
    def log_message(self, *_): return
    def _send(self, code, body):
        data=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode(); self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Cache-Control","no-store"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    def _body(self):
        n=int(self.headers.get("Content-Length","0") or 0)
        if n>8*1024*1024+4096: raise ValueError("body too large")
        x=json.loads(self.rfile.read(n).decode() or "{}");
        if not isinstance(x,dict): raise ValueError("body must be object")
        return x
    def do_GET(self):
        if urlparse(self.path).path=="/health": return self._send(200,{"ok":True})
        return self._send(404,{"error":"not_found"})
    def do_POST(self):
        if not _token() or self.headers.get("Authorization","")!="Bearer "+_token(): return self._send(401,{"error":"unauthorized"})
        principal=self.headers.get("X-OC-Principal","").strip(); operation=urlparse(self.path).path.removeprefix("/v1/desk/")
        if not principal: return self._send(403,{"error":"principal_required"})
        if operation not in _OPS: return self._send(404,{"error":"not_found"})
        try:
            args=self._body(); repo=OneCreatorChannels(principal=principal).desk_repository
            if operation=="write":
                content=args.pop("content",""); encoding=args.pop("encoding","utf-8")
                if encoding=="utf-8": args["data"]=str(content).encode()
                elif encoding=="base64": args["data"]=base64.b64decode(str(content),validate=True)
                else: raise ValueError("encoding must be utf-8 or base64")
            result=_OPS[operation](repo,**args)
            if operation=="list": body={"ok":True,**result}
            elif operation=="read": body={"ok":True,"file":_read_payload(result)}
            elif operation in {"stat","write","mkdir","move"}: body={"ok":True,"entry":result}
            else: body={"ok":True,**result}
            return self._send(200,body)
        except (ValueError,binascii.Error) as error: return self._send(400,_error(error))
        except Exception as error: return self._send(200,_error(error))
def main():
    if not _token(): raise RuntimeError("OC_DESK_API_TOKEN is required")
    ThreadingHTTPServer((os.environ.get("OC_DESK_API_HOST","0.0.0.0"),int(os.environ.get("OC_DESK_API_PORT","8944"))),Handler).serve_forever()
if __name__=="__main__": main()

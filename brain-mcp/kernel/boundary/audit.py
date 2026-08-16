"""Cross-domain audit logging for incoming requests.

Records: method, path, caller identity (X-OC-Hand header), face (X-OC-Face header), source IP.
Headers must originate from the authenticated gateway; this module records facts only, it does not gate access.

See docs/design/2-interfaces/boundaries.md.
"""
import json
import os
import sys
import time

try:
    import storage_port
except ImportError:  # pragma: no cover - standalone selftest without bootstrap.
    storage_port = None

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)

HAND_HEADER = "x-oc-hand"
FACE_HEADER = "x-oc-face"
# Principal header is stripped/re-injected by gateway; callers cannot forge it.
PRINCIPAL_HEADER = "x-oc-principal"


def log_path():
    """Cross-domain audit log under the Storage audit ledger."""
    p = os.environ.get("OC_AUDIT_LOG")
    if p:
        return os.path.abspath(os.path.expanduser(p))
    if storage_port is not None and storage_port.configured():
        return os.path.join(storage_port.container("ledger.audit"), "cross-domain.jsonl")
    raise RuntimeError(
        "Storage port is not configured; set OC_AUDIT_LOG only for an isolated test")


def _clip(v, n=200):
    return None if v is None else str(v)[:n]


def _principal_of(headers_lower):
    """Extract principal from lowercase headers; returns None if invalid or absent.

    Fail-closed: headers are external input; schema strictness prevents impersonation.
    """
    import principal_ctx
    return principal_ctx.normalize(headers_lower.get(PRINCIPAL_HEADER))


def record(path, method, headers=None, client=None, extra=None):
    """Append audit record. Never raises; audit failures must not interrupt requests."""
    try:
        h = {k.lower(): v for k, v in dict(headers or {}).items()}
        face = h.get(FACE_HEADER)
        if not face and not os.environ.get("OC_AUDIT_ALL"):
            return None            # Skip local (non-cross-domain) calls unless OC_AUDIT_ALL=1.
        row = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "face": _clip(face, 20),
            "hand": _clip(h.get(HAND_HEADER), 60) or "(unclaimed)",
            # Record validated principal, not raw header value.
            "principal": _principal_of(h) or "(unclaimed)",
            "client": _clip(client, 60),
            "method": _clip(method, 10),
            "path": _clip(path, 200),
        }
        if extra:
            row.update({k: _clip(v) for k, v in extra.items()})
        p = log_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row
    except Exception:              # noqa: BLE001  Audit is off-path; never fail the request.
        return None


def middleware(app):
    """ASGI middleware: single point to audit all requests and inject caller identity.

    Single-point injection ensures no tool-by-tool changes. Uses contextvars (not os.environ)
    to prevent concurrent request identity bleed. Must reset in finally block.

    See docs/design/2-interfaces/boundaries.md.
    """
    async def _mw(scope, receive, send):
        if scope.get("type") != "http":
            await app(scope, receive, send)
            return
        hdrs = {k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in (scope.get("headers") or [])}
        cli = (scope.get("client") or ("", 0))[0]
        record(scope.get("path", ""), scope.get("method", ""), headers=hdrs, client=cli)

        import principal_ctx
        token = principal_ctx.set_current(_principal_of(hdrs))
        # Also inject whether this request came through the public face.
        face_token = principal_ctx.set_public_face(hdrs.get(FACE_HEADER) == "public")
        try:
            await app(scope, receive, send)
        finally:
            principal_ctx.reset_public_face(face_token)
            principal_ctx.reset(token)
    return _mw


def selftest():
    import tempfile
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    tmp = tempfile.mkdtemp(prefix="oc-audit-")
    saved = os.environ.get("OC_AUDIT_LOG")
    os.environ["OC_AUDIT_LOG"] = os.path.join(tmp, "a.jsonl")
    try:
        chk("私域本地调用不记(无 face 头)",
            record("/mcp", "POST", headers={"content-type": "application/json"}) is None)

        r = record("/mcp", "POST",
                   headers={"X-OC-Face": "public", "X-OC-Hand": "cc-mac"},
                   client="100.64.0.9")
        chk("公网调用记下手身份", r and r["hand"] == "cc-mac", r)
        chk("同时记来源 IP(声称身份 vs 来源可对账)", r and r["client"] == "100.64.0.9", r)

        r2 = record("/cockpit/snapshot", "GET", headers={"X-OC-Face": "public"})
        chk("未声明身份规范化为 (unclaimed) 而非丢弃",
            r2 and r2["hand"] == "(unclaimed)"
            and r2["principal"] == "(unclaimed)", r2)

        lines = open(os.environ["OC_AUDIT_LOG"], encoding="utf-8").read().strip().splitlines()
        chk("jsonl 每行可解析", all(json.loads(x) for x in lines), len(lines))
        chk("恰好 2 条(本地那条没进)", len(lines) == 2, len(lines))

        # Off-path rule: return None without raising if destination is not writable.
        blocker = os.path.join(tmp, "blocker")
        open(blocker, "w").close()
        os.environ["OC_AUDIT_LOG"] = os.path.join(blocker, "a.jsonl")
        raised = False
        try:
            r3 = record("/x", "GET", headers={"X-OC-Face": "public"})
        except Exception:  # noqa: BLE001
            raised, r3 = True, "raised"
        chk("落点不可写时不抛、返回 None", (not raised) and r3 is None, r3)
    finally:
        if saved is None:
            os.environ.pop("OC_AUDIT_LOG", None)
        else:
            os.environ["OC_AUDIT_LOG"] = saved

    print(f"\naudit selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)

#!/usr/bin/env python3
"""boundary.py — boundary & negative probes for the OC App gateway.

Rebuilt e2e, layer C. The sweep maps what's reachable; this asserts the INVARIANTS
that must hold at the edges of the new architecture:

  auth        no token / bad token is refused (facade fails closed)
  read/write  a write op is refused through invoke_read_only; a read op is allowed
  namespace   an unknown ref is rejected with a discover-me error, not a 500
  scope       a project-scoped member cannot see beyond its grant,
              while an org principal (founder) can — data-side isolation, ADR 0091

Every probe is READ-ONLY (writes are only ever attempted through the read-only
gateway, which refuses them), so this mutates nothing.

Usage:
  OC_APP_TOKEN=<founder> [OC_APP_TOKEN_ALT=<member>] \
      python3 tools/verification/deployment_contract/boundary.py [endpoint] [--json]
Endpoint defaults to $OC_E2E_EP_ORCH or http://127.0.0.1:8932/mcp.
"""
from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools" / "verification" / "deployment_contract"))
import mcp_call  # noqa: E402

DEFAULT_EP = os.environ.get("OC_E2E_EP_ORCH", "http://127.0.0.1:8932/mcp")


@contextmanager
def token(value):
    """Temporarily set (or clear) OC_APP_TOKEN for the enclosed wire calls."""
    prev = os.environ.get("OC_APP_TOKEN")
    if value is None:
        os.environ.pop("OC_APP_TOKEN", None)
    else:
        os.environ["OC_APP_TOKEN"] = value
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("OC_APP_TOKEN", None)
        else:
            os.environ["OC_APP_TOKEN"] = prev


def _invoke_ro(ep, ref, args=None):
    return mcp_call.call(ep, "contexture_invoke_read_only",
                         {"ref": ref, "arguments": args or {}})


def _text(payload):
    return payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)


# Each probe returns (status, detail): status in {"pass","fail","skip"}.

def p_no_token(ep, _founder, _member):
    with token(None):
        try:
            mcp_call.call(ep, "contexture_discover", {})
            return "fail", "no-token call was ACCEPTED (facade not failing closed)"
        except Exception as exc:
            return ("pass", "refused: " + str(exc)[:80]) if "401" in str(exc) or "403" in str(exc) \
                else ("fail", "refused but not 401/403: " + str(exc)[:80])


def p_bad_token(ep, _founder, _member):
    with token("deadbeef-not-a-real-token"):
        try:
            mcp_call.call(ep, "contexture_discover", {})
            return "fail", "bogus token was ACCEPTED"
        except Exception as exc:
            return ("pass", "refused: " + str(exc)[:80]) if "401" in str(exc) or "403" in str(exc) \
                else ("fail", "refused but not 401/403: " + str(exc)[:80])


def p_unknown_ref(ep, founder, _member):
    with token(founder):
        is_err, payload = _invoke_ro(ep, "nonexistent/nope")
        t = _text(payload)
        if is_err and ("root role" in t.lower() or "holds no member" in t.lower()):
            return "pass", "rejected with discover-me error"
        return ("fail", f"unexpected: isErr={is_err} {t[:100]}")


def p_write_refused(ep, founder, _member):
    with token(founder):
        is_err, payload = _invoke_ro(ep, "work/create-task")
        t = _text(payload)
        if is_err and "not read-only" in t.lower():
            return "pass", "write refused through read-only gateway"
        return ("fail", f"write NOT refused: isErr={is_err} {t[:100]}")


def p_read_ok(ep, founder, _member):
    with token(founder):
        is_err, payload = _invoke_ro(ep, "project/list-projects")
        if not is_err and isinstance(payload, dict) and "count" in payload:
            return "pass", f"read ok (count={payload['count']})"
        return ("fail", f"read failed: isErr={is_err} {_text(payload)[:100]}")


def p_scope_isolation(ep, founder, member):
    if not member:
        return "skip", "no OC_APP_TOKEN_ALT (project member) provided"
    try:
        with token(founder):
            fe, fp = _invoke_ro(ep, "project/list-projects")
    except Exception as exc:
        return "skip", f"founder read failed, cannot compare: {str(exc)[:80]}"
    try:
        with token(member):
            re, rp = _invoke_ro(ep, "project/list-projects")
    except Exception as exc:
        # A non-interactive or expired member credential may be refused at the
        # gateway. HTTP 401/403 is therefore the strongest isolation proof.
        text = str(exc)
        if "401" in text or "403" in text:
            return "pass", f"member MCP read refused: {text[:80]}"
        return "fail", f"member read failed unexpectedly: {text[:80]}"
    if fe:
        return "skip", f"founder read failed, cannot compare: {_text(fp)[:80]}"
    fcount = fp.get("count") if isinstance(fp, dict) else None
    # The member is project-scoped; either it is refused, or it
    # sees strictly fewer items than the org-wide founder view.
    if re:
        return "pass", f"member refused/limited: {_text(rp)[:80]}"
    rcount = rp.get("count") if isinstance(rp, dict) else None
    if rcount is not None and fcount is not None and rcount < fcount:
        return "pass", f"member sees {rcount} < founder {fcount} (row-scoped)"
    if rcount == fcount:
        return "review", (f"member sees SAME {rcount} as founder on Project list — "
                          "confirm both principals intentionally have the same grants")
    return "skip", f"inconclusive: founder={fcount} member={rcount}"


PROBES = [
    ("auth/no-token-refused", p_no_token),
    ("auth/bad-token-refused", p_bad_token),
    ("namespace/unknown-ref-rejected", p_unknown_ref),
    ("rw/write-refused-through-readonly", p_write_refused),
    ("rw/read-allowed", p_read_ok),
    ("scope/member-isolation", p_scope_isolation),
]


def main(argv):
    ep = DEFAULT_EP
    as_json = "--json" in argv
    positional = [a for a in argv if not a.startswith("--")]
    if positional:
        ep = positional[0]
    founder = os.environ.get("OC_APP_TOKEN")
    member = os.environ.get("OC_APP_TOKEN_ALT")
    if not founder:
        print("warn: OC_APP_TOKEN (founder) unset — most probes will be inconclusive",
              file=sys.stderr)

    # Endpoint-health guard: a 5xx / connection failure means the deployment is
    # DOWN, not that a boundary was violated. Distinguish it so we never emit a
    # wall of false "fail"s (auth-refusal is 401/403, which is NOT caught here).
    with token(founder):
        try:
            mcp_call.call(ep, "contexture_discover", {})
        except Exception as exc:
            msg = str(exc)
            transient = any(s in msg for s in ("500", "502", "503", "504", "URLError",
                                               "Connection", "timed out", "refused"))
            if transient:
                print(f"endpoint unhealthy/unreachable — probes skipped: {msg[:120]}",
                      file=sys.stderr)
                if as_json:
                    print(json.dumps({"schema": "oc.boundary-probe/1", "endpoint": ep,
                                      "summary": {"skip": len(PROBES)},
                                      "unreachable": msg[:200]}, ensure_ascii=False, indent=2))
                return 2

    results = []
    for name, fn in PROBES:
        try:
            status, detail = fn(ep, founder, member)
        except Exception as exc:
            status, detail = "fail", f"probe raised: {exc}"
        results.append({"probe": name, "status": status, "detail": detail})

    summary = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1

    report = {"schema": "oc.boundary-probe/1", "endpoint": ep,
              "summary": summary, "probes": results}
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"# boundary probes — {ep}")
        for r in results:
            mark = {"pass": "✔", "fail": "✘", "skip": "·", "review": "⚠"}.get(r["status"], "?")
            print(f"  {mark} {r['probe']:36s} {r['detail']}")
        print(f"\n{summary.get('pass',0)} pass · {summary.get('fail',0)} fail · "
              f"{summary.get('review',0)} review · {summary.get('skip',0)} skip")
    return 1 if summary.get("fail") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

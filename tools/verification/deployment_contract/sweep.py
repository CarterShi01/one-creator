#!/usr/bin/env python3
"""sweep.py — capability-surface probe for the OC App Contexture gateway.

Rebuilt e2e, layer A. Instead of transcribing brain-mcp-era cases, this derives
the test target from the LIVE wire: walk every root role via contexture_discover
/ contexture_open, collect the whole tool surface, classify disclosed write and
required-argument contracts without calling them, then probe only empty-argument
read tools through `contexture_invoke_read_only`. This is a black-box map of what
the new architecture actually exposes AND where its read/write / ownership
boundaries sit.

Why read-only is safe: current Contexture tool descriptors disclose `read_only`
and their input schema. The sweep never calls a declared write, and it never
calls a read that requires a fixture. The remaining invocations use the
gateway's read-only door, so the sweep cannot mutate product state.

Classification per tool:
  read-ok    invoke_read_only returned business data      → readable capability
  write      refused as not-read-only                     → mutating op (boundary OK)
  needs-args isError about missing/invalid arguments      → readable but needs a fixture
  denied     isError about auth/scope/ownership           → access boundary
  error      any other isError                            → suspicious / to investigate
  unreachable transport/protocol failure                  → wire problem

Usage:
  OC_APP_TOKEN=<founder token> python3 tools/verification/deployment_contract/sweep.py [endpoint] [--json] [--out FILE]
Endpoint defaults to $OC_E2E_EP_ORCH or http://127.0.0.1:8932/mcp.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "tools" / "verification" / "deployment_contract"))
import mcp_call  # noqa: E402

DEFAULT_EP = os.environ.get("OC_E2E_EP_ORCH", "http://127.0.0.1:8932/mcp")

def _open(ep, ref):
    try:
        is_err, payload = mcp_call.call(ep, "contexture_open", {"ref": ref})
    except Exception as exc:  # transport
        return None, f"unreachable: {exc}"
    if is_err:
        return None, f"open-error: {str(payload)[:120]}"
    return payload, None


def collect_tools(ep):
    """BFS the role tree and retain stable logical paths beside opaque refs.

    Contexture refs are instance-bound capabilities.  They are deliberately not
    stable across runtime instances, so release drift must be compared through
    the disclosed role/tool names while calls continue to use the live ref.
    """
    is_err, disc = mcp_call.call(ep, "contexture_discover", {})
    if is_err:
        raise RuntimeError(f"discover failed: {disc}")
    roots = [
        (r["ref"], r.get("name") or r["ref"])
        for r in disc.get("roles", [])
    ]
    tools, roster, seen = [], {}, set()
    queue = list(roots)
    while queue:
        ref, path = queue.pop(0)
        if ref in seen:
            continue
        seen.add(ref)
        node, err = _open(ep, ref)
        if err:
            tools.append((ref, f"{path}/__open__", "__open__", None, {}, err))
            continue
        children = node.get("roles", []) or []
        if children:
            roster[path] = len(children)
        for t in node.get("tools", []) or []:
            name = t.get("name") or "__unnamed__"
            tools.append((
                t.get("ref"), f"{path}/{name}", name,
                t.get("read_only"), t.get("input_schema") or {}, None,
            ))
        # Team is intentionally fanned out into seat-specific projections. They
        # still are public tools (and the team management Tools own unique control operations),
        # so a release sweep must walk them instead of treating roster size as
        # a substitute for capability coverage.
        for c in children:
            cref = c.get("ref")
            if cref and cref not in seen:
                child_name = c.get("name") or cref
                queue.append((cref, f"{path}/{child_name}"))
        # Contexture process contracts are Role members disclosed through
        # dedicated edges rather than the ordinary child-role collection.
        # Follow them explicitly so the live wire baseline covers their tools.
        for process_key in ("pre_process", "post_process"):
            process = node.get(process_key)
            process_ref = (
                process.get("ref") if isinstance(process, dict)
                else process
            )
            if process_ref and process_ref not in seen:
                process_name = (
                    process.get("name") if isinstance(process, dict) else None
                ) or process_key.replace("_", "-")
                queue.append((process_ref, f"{path}/{process_name}"))
    # De-duplicate logical paths while retaining each path's live capability.
    uniq, out = set(), []
    for ref, path, name, read_only, input_schema, err in tools:
        key = path
        if key in uniq:
            continue
        uniq.add(key)
        out.append((ref, path, name, read_only, input_schema, err))
    return out, roster


AUTH_HINT = re.compile(r"not read-only", re.I)
ARG_HINT = re.compile(r"argument|required|missing|validation|schema|field|param|"
                      r"has not been declared|no focus|not set|not found|not initialized", re.I)
DENY_HINT = re.compile(r"scope|owner|forbidden|unauthor|principal|permission|denied", re.I)


def classify(ep, ref, read_only, input_schema):
    # The current wire explicitly discloses the door.  Do not deliberately send
    # a mutating capability through the read-only door just to rediscover the
    # same fact as a wrong_door error.
    if read_only is False:
        return "write", "declared read_only=false"

    # An empty-argument sweep cannot exercise a schema with required fields.
    # Classify that boundary from the published schema instead of turning the
    # expected binding-contract refusal into a release failure.
    required = (
        input_schema.get("required", [])
        if isinstance(input_schema, dict) else []
    )
    if required:
        return "needs-args", "required=" + ",".join(required)

    try:
        is_err, payload = mcp_call.call(ep, "contexture_invoke_read_only",
                                        {"ref": ref, "arguments": {}})
    except Exception as exc:
        return "unreachable", str(exc)[:140]
    if not is_err:
        n = payload.get("count") if isinstance(payload, dict) else None
        note = f"count={n}" if n is not None else (
            "keys=" + ",".join(list(payload)[:4]) if isinstance(payload, dict) else "ok")
        return "read-ok", note
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    if AUTH_HINT.search(text):
        return "write", "not read-only (invoke)"
    # Validation messages include the operation name. A legitimate name such as
    # `scope-roster` must not be mistaken for an authorization denial merely
    # because it also reports a missing required selector.
    if ARG_HINT.search(text):
        return "needs-args", text[:140]
    if DENY_HINT.search(text):
        return "denied", text[:140]
    return "error", text[:140]


def main(argv):
    ep = DEFAULT_EP
    as_json = "--json" in argv
    out = None
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
    positional = [a for a in argv if not a.startswith("--")
                  and a != (out or "\0")]
    if positional:
        ep = positional[0]
    if not os.environ.get("OC_APP_TOKEN"):
        print("warn: OC_APP_TOKEN unset — the facade fails closed, every call 401s",
              file=sys.stderr)

    tools, roster = collect_tools(ep)
    rows = []
    for ref, path, name, read_only, input_schema, err in tools:
        if err:
            rows.append({
                "path": path, "ref": ref, "name": name,
                "read_only": read_only, "class": "unreachable", "note": err,
            })
            continue
        cls, note = classify(ep, ref, read_only, input_schema)
        rows.append({
            "path": path, "ref": ref, "name": name,
            "read_only": read_only, "class": cls, "note": note,
        })

    # Capability-surface drift: compare live logical paths against a committed
    # baseline. First run establishes it; later runs flag added/removed tools —
    # the real "did the surface change unexpectedly" signal. (The .gen manifests
    # are a DIFFERENT projection — logical op names, not the gateway tool tree —
    # so they cannot be reconciled leaf-for-leaf; that comparison was noise.)
    wire_paths = sorted({r["path"] for r in rows if r["path"]})
    baseline_path = HERE / "wire-baseline.json"
    update_baseline = "--update-baseline" in sys.argv
    added, removed, baseline_state = [], [], "matched"
    if baseline_path.is_file() and not update_baseline:
        base = set(json.loads(baseline_path.read_text(encoding="utf-8")).get("tools", []))
        added = sorted(set(wire_paths) - base)
        removed = sorted(base - set(wire_paths))
        baseline_state = "drift" if (added or removed) else "matched"
    else:
        baseline_path.write_text(json.dumps(
            {"schema": "oc.wire-baseline/1", "tools": wire_paths},
            ensure_ascii=False, indent=2), encoding="utf-8")
        baseline_state = "established"

    summary = {}
    for r in rows:
        summary[r["class"]] = summary.get(r["class"], 0) + 1

    report = {
        "schema": "oc.capability-sweep/1",
        "endpoint": ep,
        "totals": {"tools": len(rows), "roster_containers": roster},
        "by_class": summary,
        "drift": {"baseline": baseline_state, "tools": len(wire_paths),
                  "added": added, "removed": removed},
        "tools": rows,
    }
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    sus = [r for r in rows if r["class"] in ("error", "unreachable")]
    exit_code = 1 if sus or baseline_state == "drift" else 0
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return exit_code

    # human summary
    print(f"# capability sweep — {ep}")
    print(f"tools probed: {len(rows)} | roster containers: "
          + ", ".join(f"{k}={v}" for k, v in roster.items()))
    print("\nby class:")
    for cls in ("read-ok", "write", "needs-args", "denied", "error", "unreachable"):
        if summary.get(cls):
            print(f"  {cls:11s} {summary[cls]}")
    print(f"\nsurface drift vs baseline: {baseline_state} ({len(wire_paths)} tools)")
    if added:
        print(f"  + added ({len(added)}): {', '.join(added[:20])}"
              + (" …" if len(added) > 20 else ""))
    if removed:
        print(f"  - removed ({len(removed)}): {', '.join(removed[:20])}"
              + (" …" if len(removed) > 20 else ""))
    # anything suspicious gets listed in full
    if sus:
        print(f"\nsuspicious ({len(sus)}):")
        for r in sus:
            print(f"  [{r['class']}] {r['path']} — {r['note']}")
    # Capability additions/removals are release-significant. A sweep that only
    # prints drift but exits zero silently blesses an unreviewed public surface.
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

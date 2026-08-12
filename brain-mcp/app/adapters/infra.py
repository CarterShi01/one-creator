"""brain-mcp · projection/adapters/infra — a read-only adapter over the capability registry.

Source of truth: `infra/core/` (declarations) plus the `.state/health.json` that
`infra/infra-ops/doctor.py` writes (metrics).

**Doesn't reinvent a read surface**: the infra line already builds the "five-bucket
capacity view" via `infra_view.build()`. This module just imports it as a library and
runs the result through a field whitelist. None of infra/'s own logic needs to change.

## Uses `build(live=False)` -- snapshots no longer trigger a live health check

This used to call `build()` (which defaults `live=True`), so every single
`/cockpit/snapshot` request would run a live check against every object declared in
Infra core -- including multiple `docker ps` calls and a `docker exec` into other
containers. That's the cost of an ops probe; it doesn't belong on a page-request path.
`adapters/health` follows the same discipline -- an earlier pass fixed it there but
missed this file.

**What happens when nothing has been written to disk yet -- handled exactly like
`adapters/health`: raise.** One alternative considered was "show the inventory as usual
but mark the health column unknown," but that would require either adding a new value to
the snapshot contract (both `egress.py` and the public-facing `contract/snapshot.ts` pin
it to `ok|red|skip`), or overloading `skip` -- whose meaning is "deliberately not
checked." That would turn "the health check never ran" into "the panel shows every object
as needing no check," which looks calm when it isn't. **A criterion that can lie is more
dangerous than no criterion at all.** So it raises instead: `sources.infra.ok=false`, and
the panel honestly reports that the data couldn't be fetched.

Relationship to `adapters/health`: these are two organizing dimensions over the same
Infra core model -- health projects the topology view (by layer, for doctor/recovery),
infra projects the capacity view (by category x domain, for the cockpit). Deliberately
not merged: each read surface projects its own axis; merging them would stuff the two
organizing schemes back into a single tree.

**Known read-only coupling**: `infra_view.build()` isn't outside the declared public
API -- it *is* the entry point the infra line declares for the cockpit. `selftest()` has
a contract test watching its return shape.
"""
import _repo
import egress as W


def _view():
    _repo.ensure_infra_ops()
    import infra_view as V
    if not hasattr(V, "build"):
        raise RuntimeError("infra_view.build 不存在:上游读面变了,infra 适配器需跟进")
    return V


def buckets():
    """Bucket capability atoms by category. Returns the whitelist-trimmed dict.

    `live=False`: only reads what doctor has written to disk, never probes on the
    request path (see the module docstring).
    """
    V = _view()
    view = V.build(live=False)
    return {
        cat: [W.infra_capability(a) for a in rows]
        for cat, rows in (view.get("buckets") or {}).items()
    }


def findings():
    """Structural problems -- kept separate from runtime red.

    A red from doctor means "the *service* is sick" (go restart it); these mean "the
    *declaration* is sick" (go fix the YAML). The fix lives in a completely different
    place, and lumping both into one alert stream leaves people unsure where to look. A
    structural problem also doesn't belong to any single object (`declared_in` pointing
    at a path that doesn't exist, a `transport:http` capability that doesn't resolve to
    any component, etc.), so it's surfaced at the top of the infra node rather than
    inside an atom.

    **Read-only against the declaration, no probing** -- same discipline as
    `buckets()`: this sits on an HTTP request path. `graph_findings()` happens to need
    no `jsonschema` and runs no probes either.
    """
    V = _view()
    if not hasattr(V, "findings"):
        raise RuntimeError("infra_view.findings 不存在:上游读面变了,infra 适配器需跟进")
    return [str(line)[:300] for line in (V.findings() or [])][:64]


def selftest():
    """Contract test covering the return shape, that live=False mode never probes, and the fallback path for when nothing has been written yet. If the upstream shape changes, this test goes red first."""
    import inspect
    import json
    import os
    import tempfile

    V = _view()
    import doctor as D

    # upstream must still support the live flag -- without it we're back to a full probe on every request
    assert "live" in inspect.signature(V.build).parameters, \
        "infra_view.build 不再接受 live 参数:快照会退回每请求实时探测,必须跟进"

    d = tempfile.mkdtemp()
    orig_state, orig_check = D.STATE_PATH, D.run_check
    called = []
    try:
        # (1) nothing written to disk yet -> raise (never let "the check never ran" render as "nothing needs checking")
        D.STATE_PATH = os.path.join(d, "nope.json")
        try:
            buckets()
            raise AssertionError("没有体检落盘时应当抛,而不是给一份全 skip 的清单")
        except FileNotFoundError:
            pass

        # (2) disk data exists -> the inventory can be produced, but nothing here may
        #    probe. Stub it in tests rather than just reading the code: the lesson
        #    learned once here was that the comment said the right thing while the
        #    implementation quietly did the wrong one. A criterion has to be
        #    machine-checked, or it might as well not exist.
        D.STATE_PATH = os.path.join(d, "health.json")
        with open(D.STATE_PATH, "w", encoding="utf-8") as f:
            json.dump({"at": 0, "results": {}}, f)
        D.run_check = lambda *a, **kw: (called.append(a), ("ok", "stub"))[1]
        view = V.build(live=False)
        b = buckets()
    finally:
        D.STATE_PATH, D.run_check = orig_state, orig_check

    assert not called, \
        f"读盘模式仍在探测(run_check 被调了 {len(called)} 次)—— 探测又回到请求路径了"
    assert isinstance(view, dict) and "buckets" in view, "infra_view.build 不再返回 buckets"
    assert isinstance(view["buckets"], dict), "buckets 不是 dict"

    flat = [a for rows in b.values() for a in rows]
    assert flat, "Infra core 一个对象都没读到"
    # constructive whitelist: extra fields can't leak through
    assert all(set(a) <= set(W.INFRA_KEYS) for a in flat), "白名单外的字段漏出来了"
    # both the descriptor and ops-metrics field groups must exist isomorphically
    assert all("category" in a and "health" in a for a in flat), "两组字段不同构"
    assert "machine" in b and "hand" in b and "agent" not in b, \
        "Infra 快照必须使用 Machine/Hand,不得复活 agent 能力桶"
    assert all(item.get("ref", "").startswith("machine://")
               for item in b["machine"]), "Machine ref 未穿过 egress"
    assert all(item.get("ref", "").startswith("hand://")
               and item.get("engine") and item.get("machine_ref", "").startswith("machine://")
               for item in b["hand"]), "Hand engine/machine_ref 未穿过 egress"
    # the value domain must stay within the snapshot contract (both egress.py and contract/snapshot.ts pin it to these three)
    assert all(a["health"] in ("ok", "red", "skip") for a in flat), "health 出现契约外的值"
    return True

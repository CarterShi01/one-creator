"""brain-mcp - projection/adapters/infra: a read-only adapter over the capability registry.

Source of truth: `infra/core/` for declarations, plus the `.state/health.json` that
`infra/infra-ops/doctor.py` writes for live metrics.

This module doesn't rebuild a read surface: the infra line already exposes a "five-bucket capacity
view" via `infra_view.build()`. This module just imports it as a library and clips the result through
a whitelist. Not a single line of `infra/` logic is duplicated here.

## Switched to `build(live=False)` -- snapshots no longer run a live health check

This used to call `build()` with `live` defaulting to True, which meant every single
`/cockpit/snapshot` request would run a fresh check against every object declared in Infra core
(including multiple `docker ps` calls and a `docker exec` that reaches into another container).
That's the cost of an ops probe, and it doesn't belong on the page-request path -- the same rule
already applies to `adapters/health`; an earlier pass fixed health but missed this adapter.

What happens when nothing has been written to disk yet -- exactly the same as `adapters/health`:
raise. The alternative once considered was "still return the list, just mark health as unknown," but
that either requires adding a new value to the snapshot contract (both `egress.py` and the
public-facing `contract/snapshot.ts` pin it to `ok|red|skip`), or it gets folded into `skip` --
except `skip` means "deliberately not checked." That would turn "the health check never ran" into
"the panel shows every object as needing no check," which looks calm when it's actually blind. A
check that can lie is more dangerous than no check at all. So it raises instead:
`sources.infra.ok=false`, and the panel honestly reports that it couldn't get the data.

Relationship to `adapters/health`: these are two organizing dimensions over the same Infra core
model -- health projects the topology view (by layer, for doctor/recovery), infra projects the
capacity view (by category x domain, for cockpit). They're deliberately kept separate: each read
surface projects its own axis, and merging them would collapse two organizing dimensions back into
a single tree.

Known read-only coupling: `infra_view.build()` isn't something outside the declared public API --
it's the entry point the infra line declares specifically for cockpit. `selftest()` has a contract
test watching its return shape.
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
    """Capability atoms bucketed by category. Returns a dict clipped through the whitelist.

    `live=False`: reads only what doctor already wrote to disk -- never probes on the request path
    (see the module docstring).
    """
    V = _view()
    view = V.build(live=False)
    return {
        cat: [W.infra_capability(a) for a in rows]
        for cat, rows in (view.get("buckets") or {}).items()
    }


def findings():
    """Structural problems -- kept separate from runtime red flags.

    doctor's red means a service is unhealthy (go restart it); these findings mean a declaration is
    broken (go fix the YAML). The fix lives in a completely different place, and mixing the two into
    one alert stream would leave people unsure where to look. A finding also doesn't necessarily
    belong to any single object (e.g. `declared_in` pointing at a path that doesn't exist, or a
    `transport:http` capability that can't be traced to a component), so these live at the top of
    the infra node rather than inside individual atoms.

    Read-only, no probing -- the same rule as `buckets()`: this is on the HTTP request path.
    `graph_findings()` happens to need neither `jsonschema` nor any probe.
    """
    V = _view()
    if not hasattr(V, "findings"):
        raise RuntimeError("infra_view.findings 不存在:上游读面变了,infra 适配器需跟进")
    return [str(line)[:300] for line in (V.findings() or [])][:64]


def selftest():
    """Contract test: pins the return shape, forbids probing in disk-read mode, and checks the
    no-data-on-disk fallback. If the upstream shape changes, this goes red first."""
    import inspect
    import json
    import os
    import tempfile

    V = _view()
    import doctor as D

    # The upstream must still support the live flag -- without it we fall back to probing on every request.
    assert "live" in inspect.signature(V.build).parameters, \
        "infra_view.build 不再接受 live 参数:快照会退回每请求实时探测,必须跟进"

    d = tempfile.mkdtemp()
    orig_state, orig_check = D.STATE_PATH, D.run_check
    called = []
    try:
        # 1. Nothing on disk yet -> raise (never let "the check hasn't run" render as "nothing needs checking").
        D.STATE_PATH = os.path.join(d, "nope.json")
        try:
            buckets()
            raise AssertionError("没有体检落盘时应当抛,而不是给一份全 skip 的清单")
        except FileNotFoundError:
            pass

        # 2. Data is on disk -> the listing works, and none of this may probe. Stubbed out rather
        #    than inspected by reading the code, because an earlier regression slipped through when a
        #    comment said the right thing while the implementation quietly did the wrong thing -- a
        #    check only counts if it runs automatically.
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
    # Constructive whitelist: extraneous fields simply can't appear in the output.
    assert all(set(a) <= set(W.INFRA_KEYS) for a in flat), "白名单外的字段漏出来了"
    # Descriptive fields and operational-metric fields must both be present on every atom, in the same shape.
    assert all("category" in a and "health" in a for a in flat), "两组字段不同构"
    assert "machine" in b and "hand" in b and "agent" not in b, \
        "Infra 快照必须使用 Machine/Hand,不得复活 agent 能力桶"
    assert all(item.get("ref", "").startswith("machine://")
               for item in b["machine"]), "Machine ref 未穿过 egress"
    assert all(item.get("ref", "").startswith("hand://")
               and item.get("engine") and item.get("machine_ref", "").startswith("machine://")
               for item in b["hand"]), "Hand engine/machine_ref 未穿过 egress"
    # The value domain must stay within the snapshot contract -- both egress and contract/snapshot.ts pin it to these three values.
    assert all(a["health"] in ("ok", "red", "skip") for a in flat), "health 出现契约外的值"
    return True

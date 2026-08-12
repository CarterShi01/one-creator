"""brain-mcp - projection/adapters/health: a read-only adapter for system
health checks.

Source of truth: infra's own declared objects, plus a separate doctor
module carrying the check logic itself.

## This module no longer runs health checks itself — it reads what the doctor already wrote to disk

It used to call the doctor's own check runner per component — meaning
every single snapshot request ran all 38 checks server-side, including
twelve container-listing calls and one call reaching into a different
container entirely. Two consequences followed:

1. expensive: that's the cost of an operational probe, and it shouldn't
   sit on a page-request path at all. Worse, the cache TTL was shorter
   than the panel's own polling interval, so the cache could never be
   hit even once — every single poll triggered a full rerun.
2. recursive: the check covering the cockpit data endpoint itself was
   written to run that route module bare, and that module's own entry
   point is a full selftest, which builds a snapshot, which comes back
   here, which runs the whole thing again. Measured in practice, this
   spiraled to over 1700 processes, several gigabytes of memory, and
   159% CPU.

Now: the doctor writes its results to a state file after running, and
this module only reads it. Run once, used in two places; and the
snapshot builder no longer calls the doctor at all — that cycle is
structurally impossible now, not merely blocked by a string-matching
assertion.

The cost worth stating plainly: a health result's freshness is only as
good as the doctor's last run. So every result carries its own checked-
at timestamp, and a stale one is reported honestly in the health source
rather than pretended to be live. An unreadable result is reported as
unreadable — the same stance taken by the snapshot builder itself:
stale data is more dangerous than an explicit error.

"""
import json
import os
import time

import _repo
import egress as W

# how stale counts as too stale. Not "past this, refuse to serve it" —
# rather "past this, the snapshot must say plainly that it's old."
# defaults to two hours, twice the declared refresh cron's own hourly
# interval, allowing one missed run before reporting staleness. Before
# tuning this value, confirm the actual declared cron frequency first —
# a threshold shorter than the cron interval would show stale
# permanently, as useless as having no threshold at all
STALE_S = float(os.environ.get("OC_HEALTH_STALE_S", "7200"))


def _state_path():
    return os.path.join(_repo.REPO, "infra", ".state", "health.json")


def _resources():
    """Must be the full resources call — machines plus hands plus components,
    43 total — never the narrower components-only call, 34 total.

    This module projects a topology view, meant for the doctor and for
    recovery purposes, and machines and hands are genuinely part of that
    topology — see a sibling adapter's own module docstring for how the
    two organizational dimensions split.

    This was once mistakenly narrowed to the components-only call. The
    consequence: five machines and four hands dropped out of both the
    components listing and the summary — the doctor still checked all
    43 of them, but a machine going red no longer moved the summary's
    own red count at all. They stayed visible on the infra channel's own
    43-item view, so it wasn't "invisible" exactly — it was "the at-a-
    glance red indicator no longer covers machines and hands."

    The root cause wasn't in this code: a handoff document had hardcoded
    "health components = 34" as its own acceptance criterion, a number
    derived by counting lines in a components file rather than checking
    what the runtime actually emitted, which was 43. The lesson: an
    acceptance criterion should never be a literal number — it should
    read "matches whatever the resources call actually returns."
    """
    return _repo.infra_api().resources()


def read_state(path=None):
    """Returns a (results, at) pair. No result at all returns (None, 0),
leaving the caller to decide how to express "nothing yet." """
    p = path or _state_path()
    if not os.path.isfile(p):
        return None, 0.0
    with open(p, encoding="utf-8") as f:
        doc = json.load(f) or {}
    return (doc.get("results") or {}), float(doc.get("at") or 0)


def components(path=None):
    """Reads the most recent health-check results, shaped using infra's own
    core metadata. Never runs a check itself.

    Raises when no result exists — the snapshot builder's own probe
    layer converts that into a health-source failure, so the panel shows
    "checks haven't run yet" rather than an empty list that would look
    like "everything is healthy."
    """
    results, at = read_state(path)
    if results is None:
        raise FileNotFoundError(
            "体检结果不存在 —— 先在宿主跑一次 `python3 infra/infra-ops/doctor.py`"
            "(它会写 infra/.state/health.json)")

    age = time.time() - at
    stale = age > STALE_S
    out = []
    for c in _resources():
        name = str(c.get("name"))
        r = results.get(name) or {}
        state = r.get("state") or "skip"
        detail = r.get("detail") or "本次体检未覆盖该组件"
        if stale:
            detail = f"[{age / 60:.0f} 分钟前] {detail}"
        out.append(W.health_component(name, c, state, detail))
    return out


def summary(comps):
    reds = [c for c in comps if c["state"] == "red"]
    return {
        "total": len(comps),
        "red": len(reds),
        "critical_red": len([c for c in reds if c["critical"]]),
    }


def selftest():
    """A contract test watching the on-disk file's own shape — that's what
    this module actually depends on now.

    This used to test the doctor's own check-runner signature, a
    leftover dependency from before the switch to reading a file
    instead. Nobody updated it when the switch happened, so it kept
    calling a function that no longer existed. And since nothing ever
    invoked this test through any entry point, its breakage went
    completely unnoticed — now wired into the snapshot's own selftest.
    A contract test that never runs is worse than having none at all —
    it gives false confidence.
    """
    import tempfile

    d = tempfile.mkdtemp()
    missing = os.path.join(d, "nope.json")

    # case one: nothing has ever been written to disk — raises,
    # never returns an empty list that would show as "everything healthy"
    try:
        components(missing)
        raise AssertionError("没有体检结果时应当抛,而不是静默返回空")
    except FileNotFoundError:
        pass

    names = [str(c.get("name")) for c in _resources()]
    assert names, "Infra core 一个对象都没读到"

    # case two: a fresh result — shaped per component, with no
    # staleness marker attached
    fresh = os.path.join(d, "fresh.json")
    with open(fresh, "w", encoding="utf-8") as f:
        json.dump({"at": time.time(),
                   "results": {names[0]: {"state": "red", "detail": "测试红"}}}, f)
    got = components(fresh)
    assert len(got) == len(names), "输出组件数应与 Infra core 一致"
    assert got[0]["state"] == "red" and "分钟前" not in got[0]["detail"], "新鲜结果不该标过期"
    assert summary(got)["red"] == 1, "summary 没数对红"
    # a component this check run never covered is skipped, never
    # defaulted to green
    assert all(g["state"] == "skip" for g in got[1:]), "未覆盖的组件不得默认算健康"

    # case three: a stale result — still returned, but every entry
    # states plainly that it's old
    old = os.path.join(d, "old.json")
    with open(old, "w", encoding="utf-8") as f:
        json.dump({"at": time.time() - STALE_S - 60,
                   "results": {names[0]: {"state": "ok", "detail": "测试绿"}}}, f)
    assert all("分钟前" in g["detail"] for g in components(old)), "过期结果必须带时间标注"

    # a newer key the doctor writes, relied on by the cockpit's own
    # infra capacity view — if upstream ever removes it, this fails
    # first, loudly
    _repo.ensure_infra_ops()
    import doctor as D
    assert hasattr(D, "freshness_hours"), "doctor 不再产出 freshness_hours,infra 产能视角会空"
    # two independent definitions of the same file path must stay in
    # sync. This module assembles its own path rather than importing the
    # doctor module directly, to avoid pulling it back onto the request
    # path; a sibling infra view module instead uses the doctor's own
    # path constant directly — same file, two separate definitions, so
    # moving the file upstream would silently break this side, presenting
    # as "checks have never run," an extremely painful thing to debug.
    # Pinned down here explicitly
    assert os.path.abspath(_state_path()) == os.path.abspath(D.STATE_PATH), \
        f"体检落盘路径漂移:health 读 {_state_path()},doctor 写 {D.STATE_PATH}"
    return True

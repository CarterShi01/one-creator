#!/usr/bin/env python3
"""Declaration read view over the Infra declaration: the capability registry.

The capacity view (the read model behind the cockpit's infrastructure tab) groups
by category (and, for mechanisms, domain) and gives each capability atom two
parallel field groups:
  spec (static)     what · category · domain · layer · declared_in · recover_how
  metrics (current) presence · health (ok/red/skip) · critical · freshness_hours

health reuses doctor.py rather than reimplementing it, in two modes:
  `build(live=True)`  — run `doctor.run_check` live. The CLI default: someone
                        watching a terminal should see live state.
  `build(live=False)` — read only what doctor persisted. Used by the cockpit
                        snapshot, which is an HTTP request path and must not carry
                        the cost of full probing.
In both modes the declaration fields are read live from YAML; only health and
freshness differ.

Read-only over declarations. The core tables are composed once by
`OperationsDeclarationRepository`, so this file is unaware of the YAML layout.

Usage:
    python3 ops/observe/infra_view.py           # human view grouped by category, probing live
    python3 ops/observe/infra_view.py --json    # build()'s JSON
    python3 ops/observe/infra_view.py --landed  # no probing; read what was persisted
"""
import json
import os
import sys

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))   # ops/observe/ → repo root

sys.path.insert(0, REPO)
from oc_app.modules.operations.adapters.declarations import (         # noqa: E402
    OperationsDeclarationRepository)
sys.path.insert(0, HERE)            # doctor.py is the sibling next to this file
import doctor  # noqa: E402

CATEGORY_ORDER = ["machine", "hand", "mechanism", "hardware", "account"]
CATEGORY_LABEL = {"machine": "机器", "hand": "手", "hardware": "硬件",
                   "mechanism": "脑的机制", "account": "账号"}
DOMAIN_ORDER = ["scheduling", "knowledge-storage", "io-access", "routing", "runtime-substrate"]
DOMAIN_LABEL = {"scheduling": "调度·编排", "knowledge-storage": "知识·存储",
                "io-access": "接入·IO", "routing": "路由·调用",
                "runtime-substrate": "运行时基底"}


def _landed_results():
    """Read what doctor persisted. Raises when the file does not exist.

    Not tolerated as an empty result, which would make every component fall back to
    `skip` — and `skip` has an exact meaning here: declared, deliberately not
    checked. "The check never ran" would then display as "no component needs
    checking": a calm-looking panel while you actually know nothing about system
    health. A criterion that can lie is more dangerous than no criterion.

    No new `unknown` value either: the snapshot contract pins this field to
    `ok|red|skip` in two places, and inventing a value would break it outright.
    Raising is the honest existing channel — the caller's `probe()` turns it into
    `sources.infra.ok=false` and the panel says it could not fetch, the same way it
    handles the `health` source.
    """
    if not os.path.isfile(doctor.STATE_PATH):
        raise FileNotFoundError(
            "体检结果不存在 —— 先在宿主跑一次 `python3 ops/observe/doctor.py`"
            "(它会写 ops/.state/health.json)")
    with open(doctor.STATE_PATH, encoding="utf-8") as f:
        return (json.load(f) or {}).get("results") or {}


def _backing_index(core_dir=None):
    """`{infra object ref: {capability names it backs}}` — the reverse index of the
    `backed_by` edge.

    This edge used to be entirely invisible: the only link between a catalog
    endpoint's hostname and a component name was a URL substring that no validator
    watched. The criterion is `transport` itself — `stdio` starts on use and exits
    (no expected state), `http` is a resident endpoint and must have an infra
    object.
    """
    out = {}
    for edge in OperationsDeclarationRepository(core=core_dir).edges():
        if edge["rel"] != "backed_by":
            continue
        out.setdefault(edge["dst"], set()).add(edge["src"].split("://", 1)[-1])
    return out


def _atom(c, live=True, landed=None, by_target=None, backing=None):
    impacted = (backing or {}).get(c.get("ref")) or set()
    if live:
        # Goes through the assertion table (`doctor.evaluate`), never the node's
        #   `doctor.check` directly. Reading the node's own check made declared
        #   assertions invisible to this view while the cockpit's persisted path
        #   already had the new behaviour — one declaration, two paths, two answers.
        #   Both sides now share `doctor.evaluate()`.
        got = doctor.evaluate((by_target or {}).get(c.get("ref"), []))
        health, detail = got["state"], got["detail"]
        fresh = got["freshness_hours"]
        expectations = got["expectations"]
    else:
        # Read from disk. A `skip` here really means "this run did not cover it",
        # because reaching this point means a run did happen — the never-ran case
        # already raised in `_landed_results()`.
        r = (landed or {}).get(str(c.get("name"))) or {}
        health = r.get("state") or "skip"
        detail = r.get("detail") or "本次体检未覆盖该组件"
        fresh = r.get("freshness_hours")      # older state files lack this key → None
        expectations = list(r.get("expectations") or [])   # likewise → []
    return {
        # Spec (static): pure declaration layer, read live from YAML in both modes
        "name": c.get("name"),
        "ref": c.get("ref"),
        "title": c.get("title"),
        "description": c.get("description"),
        "category": c.get("category", "mechanism"),   # the default matches older entries' implicit state
        "domain": c.get("domain"),
        "layer": c.get("layer"),
        "platform": c.get("platform"),
        "engine": c.get("engine"),
        "machine_ref": c.get("machine_ref"),
        "status": c.get("status"),
        "modes": list(c.get("modes") or []),
        "declared_in": c.get("declared_in"),
        "recover_how": (c.get("recovery") or {}).get("how"),
        # Metrics (current): probed live, or read from what doctor persisted
        "presence": c.get("presence"),
        "health": health,
        "health_detail": detail,
        "critical": bool(c.get("critical")),
        "freshness_hours": fresh,
        # ── Two slots derived from relations ─────────────────────────────
        # `health_detail` is the aggregated one-liner; with two assertions it
        #   becomes one long string and a person cannot see which is red. The
        #   detail is here, and the cockpit renders it per row.
        "expectations": expectations,
        # Which capabilities this red disables. Capability count, not reachable
        #   node count: everything `runs_on` the single host machine, so node counts
        #   have no discriminating power, while capabilities are what is actually
        #   lost.
        "impacted_capabilities": sorted(impacted),
    }


def build(core_dir=None, live=True):
    """The capacity-view read model.

    `live=True` (CLI default): run `doctor.run_check` live, as a person watching a
    terminal should see. `live=False` (cockpit snapshot): read only what doctor
    persisted.

    The switch exists because this is used as a library on an HTTP request path.
    Without it, every snapshot request would re-run every declared component's
    check, including several `docker ps` calls and a `docker exec` into another
    container. That is a probe's cost and must not sit on a page request.
    """
    resources = OperationsDeclarationRepository(core=core_dir).resources()
    landed = None if live else _landed_results()
    by_target = OperationsDeclarationRepository(core=core_dir).expectations_by_target()
    backing = _backing_index(core_dir)
    atoms = [_atom(r, live, landed, by_target, backing) for r in resources]
    buckets = {}
    for a in atoms:
        buckets.setdefault(a["category"], []).append(a)
    for cat, rows in buckets.items():
        rows.sort(key=lambda a: (a.get("domain") or "", a["name"]))
    return {
        "buckets": buckets,
        "n": len(atoms),
        # Structural problems, kept separate from runtime reds: a runtime red means
        #   a service is sick (go restart it), this means a declaration is sick (go
        #   edit the YAML). Mixed together, a person cannot tell where to go. It
        #   belongs to no single object, so it sits at the top level.
        "findings": OperationsDeclarationRepository(core=core_dir).findings(),
    }


def findings(core_dir=None):
    """Structural problems (a sick declaration); needs no persisted check results.

    Separate from `build()` because `build(live=False)` reads what doctor persisted
    and raises when nothing ran, while these problems look only at the declarations
    — and when no check has ever run they deserve *more* visibility, not less.
    """
    return list(OperationsDeclarationRepository(core=core_dir).findings())


def _print_human(view):
    for cat in CATEGORY_ORDER + [c for c in view["buckets"] if c not in CATEGORY_ORDER]:
        rows = view["buckets"].get(cat)
        if not rows:
            continue
        print(f"\n== {CATEGORY_LABEL.get(cat, cat)}({cat}) ==")
        for a in rows:
            icon = {"ok": "✓", "red": "✗", "skip": "·"}.get(a["health"], "?")
            crit = "★" if a["critical"] else " "
            dom = f"[{DOMAIN_LABEL.get(a['domain'], a['domain'])}] " if a.get("domain") else ""
            pres = f" · presence: {a['presence']}" if a.get("presence") else ""
            hit = a.get("impacted_capabilities") or []
            hits = f"  ⇢ 失能 {'/'.join(hit)}" if hit and a["health"] == "red" else ""
            exps = a.get("expectations") or []
            # One assertion prints as one line; several print one per line, since
            # aggregating hides which one is red — the information that decides
            # what to fix.
            head = a["health_detail"] if len(exps) <= 1 else f"{len(exps)} 条断言"
            print(f"  {icon}{crit} {dom}{a['name']:<24} {head}{pres}{hits}")
            if len(exps) > 1:
                for e in exps:
                    mark = {"ok": "✓", "red": "✗", "skip": "·"}.get(e["state"], "?")
                    sev = "★" if e.get("severity") == "critical" else " "
                    print(f"        {mark}{sev} {e['name']:<26} {e['detail']}")
    print(f"\n共 {view['n']} 个能力原子")


def main():
    try:
        view = build(live="--landed" not in sys.argv)
    except FileNotFoundError as e:
        # --landed with nothing persisted yet: say it plainly, don't dump a stack.
        sys.exit(f"ERROR: {e}")
    if "--json" in sys.argv:
        print(json.dumps(view, ensure_ascii=False, indent=2))
    else:
        _print_human(view)


if __name__ == "__main__":
    main()

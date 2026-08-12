#!/usr/bin/env python3
"""selftest for oc-gate.py (anchor-driven) plus oc_project.py (the anchor
criterion). Isolated HOME, no brain.

Verifies: no anchor is hard silence with no brain query; an anchor is opt-in;
broadcast mode activates on anchor alone; the default mode checks a live card via
fixture. Also unit-tests oc_project's own functions.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "hooks", "lib", "oc-gate.py")
LIBDIR = os.path.join(HERE, "hooks", "lib")
_ok = _fail = 0


def check(name, cond):
    global _ok, _fail
    globals()["_ok" if cond else "_fail"] += 1
    print(f"{'✅' if cond else '❌'} {name}")


def run_gate(cwd, extra_env=None):
    """Run oc-gate.py, returning its exit code (0 activates, 1 silences). Isolated
    HOME, with inherited OC_* variables cleared."""
    home = tempfile.mkdtemp(prefix="oc-gate-home-")
    e = dict(os.environ, HOME=home)
    for k in ("OC_PROJECT", "OC_SESSION", "OC_GATE_ANY_PROJECT", "OC_GATE_FIXTURE"):
        e.pop(k, None)
    if extra_env:
        e.update(extra_env)
    r = subprocess.run([sys.executable, GATE], env=e, cwd=cwd,
                       capture_output=True, text=True, timeout=15)
    return r.returncode


def mk_anchor(slug, flat=False):
    d = tempfile.mkdtemp(prefix="oc-proj-")
    if flat:
        open(os.path.join(d, ".oc-project"), "w").write(slug + "\n")
    else:
        os.makedirs(os.path.join(d, ".oc"))
        open(os.path.join(d, ".oc", "project"), "w").write(slug + "\n")
    return d


def fixture(cards):
    f = os.path.join(tempfile.mkdtemp(prefix="oc-fx-"), "board.json")
    json.dump({"cards": [{"status": s} for s in cards]}, open(f, "w"))
    return f


def main():
    bare = tempfile.mkdtemp(prefix="oc-bare-")
    anchored = mk_anchor("demoproj")
    flat = mk_anchor("demoproj", flat=True)

    # ── oc-gate behaviour ──────────────────────────────────────────────────
    check("没锚目录 → 硬静默(exit 1,不查脑)", run_gate(bare) == 1)
    check("OC_SESSION=1 → 激活(exit 0)即使没锚", run_gate(bare, {"OC_SESSION": "1"}) == 0)
    check("有锚 + 广播模式 → 激活(exit 0,不查板)",
          run_gate(anchored, {"OC_GATE_ANY_PROJECT": "1"}) == 0)
    check("有锚 + 默认 + fixture[ready] → 激活(exit 0)",
          run_gate(anchored, {"OC_GATE_FIXTURE": fixture(["ready", "done"])}) == 0)
    check("有锚 + 默认 + fixture[done] → 静默(exit 1,空队列)",
          run_gate(anchored, {"OC_GATE_FIXTURE": fixture(["done"])}) == 1)
    check("旧扁平锚 .oc-project 已退役 → 不再认 → 静默(exit 1,即使广播)",
          run_gate(flat, {"OC_GATE_ANY_PROJECT": "1"}) == 1)
    check("OC_PROJECT env(无锚)+ 广播 → 激活(exit 0,显式 opt-in)",
          run_gate(bare, {"OC_PROJECT": "envproj", "OC_GATE_ANY_PROJECT": "1"}) == 0)

    # ── oc_project unit tests ─────────────────────────────────────────────
    sys.path.insert(0, LIBDIR)
    import oc_project
    os.environ.pop("OC_PROJECT", None)
    check("oc_project.is_oc_project(无锚)=False", oc_project.is_oc_project(bare) is False)
    check("oc_project.oc_slug(新锚)=demoproj", oc_project.oc_slug(anchored) == "demoproj")
    check("oc_project.oc_slug(旧扁平锚 .oc-project)=\"\"(已退役不认)", oc_project.oc_slug(flat) == "")
    os.environ["OC_PROJECT"] = "envwins"
    check("oc_project.oc_slug:OC_PROJECT env 优先(即使有锚)", oc_project.oc_slug(anchored) == "envwins")
    os.environ.pop("OC_PROJECT", None)

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())

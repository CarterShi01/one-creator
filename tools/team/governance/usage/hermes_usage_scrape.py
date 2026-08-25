#!/usr/bin/env python3
"""Native Hermes skill usage → oc_usage.

Hermes carries its own per-skill usage sidecar, automatically bumped on view and
use, and the curator already reads it for lifecycle decisions — this is the native
truth for "was this skill activated on the brain side", free for the taking. This
script scans the base home and each profile's usage file, recording the delta
against last time into oc_usage. It shares a kind with CC-side otel_ingest, so the
learning report's leaderboard can answer whether a promoted skill is actually used
on the brain side.

Styled after gateway_scrape.py: a counter accumulates, side state records the
last-seen value, only the delta is recorded, and a counter going down (a skill
deleted and rebuilt) re-records from the current value. Runs periodically; the
state key is "<profile>/<skill>" so profiles never cross-contaminate.

Usage:
  hermes_usage_scrape.py [--hermes-home <dir>]
  hermes_usage_scrape.py --selftest
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
sys.path.insert(0, _TEAM)
_REPO = os.path.dirname(os.path.dirname(_TEAM))
if _REPO not in sys.path:
    sys.path.append(_REPO)
import usage as oc_usage  # noqa: E402
from storage import paths as oc_paths  # noqa: E402

STATE_NAME = "hermes-usage-state.json"


def _activity(entry):
    """One usage.json record → an activation count (use plus view; patch is
    self-evolution, not use, and is not counted)."""
    try:
        return int(entry.get("use_count", 0)) + int(entry.get("view_count", 0))
    except (TypeError, ValueError):
        return 0


def usage_entries(home):
    """Scan the base home plus each profile's usage file → {profile: {skill: entry}}.
    The base home's profile name is recorded as "_base". learning_report reuses
    this to read state/pinned; this module extracts activation counts itself."""
    out = {}
    spots = [("_base", os.path.join(home, "skills", ".usage.json"))]
    pdir = os.path.join(home, "profiles")
    if os.path.isdir(pdir):
        for role in sorted(os.listdir(pdir)):
            spots.append((role, os.path.join(pdir, role, "skills", ".usage.json")))
    for profile, p in spots:
        if not os.path.isfile(p):
            continue
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(data, dict):
            out[profile] = {s: e for s, e in data.items() if isinstance(e, dict)}
    return out


def collect(home):
    """→ {"<profile>/<skill>": activity} (use plus view counts, for delta bookkeeping)."""
    return {f"{profile}/{skill}": _activity(entry)
            for profile, skills in usage_entries(home).items()
            for skill, entry in skills.items()}


def scrape(hermes_home=None, state_path=None, usage_path=None):
    """One scan pass: record the delta into oc_usage under the bare skill name, no
    profile prefix, so it shares the same name as CC-side activations. The profile
    dimension exists only in side state, to prevent cross-contamination."""
    home = hermes_home or oc_paths.resolve_hermes_home(_TEAM)
    cur = collect(home)
    sp = state_path or oc_paths.oc_ledger(STATE_NAME, ensure_dir=True)
    last = {}
    if os.path.isfile(sp):
        try:
            last = json.load(open(sp, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            last = {}
    deltas = {}
    for key, total in cur.items():
        prev = int(last.get(key, 0))
        delta = total - prev if total >= prev else total   # a lower count (deleted and rebuilt) records from the current value
        if delta > 0:
            skill = key.split("/", 1)[1]
            oc_usage.record(skill, kind="skill", hand="hermes", count=delta, path=usage_path)
            deltas[key] = delta
    try:
        json.dump(cur, open(sp, "w", encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    return deltas


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    home = tempfile.mkdtemp()

    def _write(profile, data):
        d = (os.path.join(home, "skills") if profile == "_base"
             else os.path.join(home, "profiles", profile, "skills"))
        os.makedirs(d, exist_ok=True)
        json.dump(data, open(os.path.join(d, ".usage.json"), "w"))

    _write("_base", {"ascii-art": {"use_count": 1, "view_count": 1, "state": "active"}})
    _write("dev", {"writing-plans": {"use_count": 2, "view_count": 1},
                   "unused": {"use_count": 0, "view_count": 0}})
    chk("collect:base=_base + per-profile,计 use+view",
        collect(home) == {"_base/ascii-art": 2, "dev/writing-plans": 3, "dev/unused": 0})

    sp = os.path.join(tempfile.mkdtemp(), STATE_NAME)
    up = os.path.join(tempfile.mkdtemp(), "u.jsonl")
    chk("首次 delta = 全量(0 激活的不记)",
        scrape(hermes_home=home, state_path=sp, usage_path=up)
        == {"_base/ascii-art": 2, "dev/writing-plans": 3})
    chk("再扫无变化 → delta 空", scrape(hermes_home=home, state_path=sp, usage_path=up) == {})
    _write("dev", {"writing-plans": {"use_count": 4, "view_count": 1}})   # +2
    chk("增量:dev/writing-plans +2",
        scrape(hermes_home=home, state_path=sp, usage_path=up) == {"dev/writing-plans": 2})
    _write("dev", {"writing-plans": {"use_count": 1, "view_count": 0}})   # a lower count, deleted and rebuilt
    chk("计数变小 → 从当前值记(1)",
        scrape(hermes_home=home, state_path=sp, usage_path=up) == {"dev/writing-plans": 1})
    chk("台账按 skill 名聚合(writing-plans 3+2+1=6,ascii-art 2,kind=skill 计入 popularity)",
        oc_usage.usage_counts(path=up) == {"writing-plans": 6, "ascii-art": 2})
    chk("事件带 hand=hermes",
        all(json.loads(l).get("hand") == "hermes" for l in open(up) if l.strip()))
    chk("home 无 .usage.json → 优雅空", scrape(hermes_home=tempfile.mkdtemp(),
                                              state_path=sp + ".2", usage_path=up) == {})
    print("\n" + ("== hermes_usage_scrape selftest PASS ==" if ok else "== hermes_usage_scrape selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    import argparse
    ap = argparse.ArgumentParser(prog="hermes_usage_scrape.py")
    ap.add_argument("--hermes-home", default=None)
    a = ap.parse_args()
    print(json.dumps(scrape(hermes_home=a.hermes_home), ensure_ascii=False))

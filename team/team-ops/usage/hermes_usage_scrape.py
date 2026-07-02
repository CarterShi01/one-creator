#!/usr/bin/env python3
"""hermes_usage_scrape.py — Hermes 原生 skill 用量 → oc_usage(ADR 0053 层③ Hermes 格;ADR 0056)。

Hermes 自带 per-skill 用量边车 `<home>/skills/.usage.json`(`skill_view`/`skill_manage` 自动 bump
use_count/view_count;curator 读它做生命周期)——这就是"脑侧 skill 被激活"的原生真值,白送不接是浪费。
本脚本扫 base home + 各 `profiles/<role>/skills/.usage.json`,把 (use_count+view_count) 相对上次的
**delta** 记进 oc_usage(kind=skill, hand=hermes)。与 CC 侧 otel_ingest(skill_activated)同 kind 汇流,
learning-report 的复利榜由此能回答"promote 出去的 skill 在脑侧被用了没"。

样式对齐 gateway_scrape.py:counter 累积 → side-state 存 last-seen,只记增量;计数变小(skill 删重建)
→ 从当前值重记。周期跑(cron/loop);state 键 = "<profile>/<skill>"(跨 profile 不串)。

用法:
  hermes_usage_scrape.py [--hermes-home <dir>]   # 扫一轮,记 delta
  hermes_usage_scrape.py --selftest
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
sys.path.insert(0, _TEAM)   # ADR 0055:走 materialize 公共门,不深捅内部
from materialize import api  # noqa: E402
oc_usage = api.usage
oc_paths = api.paths

STATE_NAME = "hermes-usage-state.json"


def _activity(entry):
    """一条 .usage.json 记录 → 激活计数(use+view;patch 是自进化不是使用,不计)。"""
    try:
        return int(entry.get("use_count", 0)) + int(entry.get("view_count", 0))
    except (TypeError, ValueError):
        return 0


def usage_entries(home):
    """扫 base home + 各 profile 的 skills/.usage.json → {profile: {skill: entry}}。
    base home 的 profile 名记 "_base"(general/无 profile 角色的 reflect 落点)。
    learning_report 复用这个读 state/pinned(curator 代谢段),本模块自己取激活计数。"""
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
    """→ {"<profile>/<skill>": activity}(use+view 计数,供 delta 记账)。"""
    return {f"{profile}/{skill}": _activity(entry)
            for profile, skills in usage_entries(home).items()
            for skill, entry in skills.items()}


def scrape(hermes_home=None, state_path=None, usage_path=None):
    """扫一轮 → 记 delta 进 oc_usage(name=skill 名,不带 profile 前缀 —— 与 CC 侧 skill_activated
    同名汇流;profile 维度只存在于 side-state 防串账)。返回 {"<profile>/<skill>": delta}。"""
    home = hermes_home or oc_paths.resolve_hermes_home(_TEAM)
    cur = collect(home)
    sp = state_path or oc_paths.oc_ledger(home, STATE_NAME, ensure_dir=True)
    last = {}
    if os.path.isfile(sp):
        try:
            last = json.load(open(sp, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            last = {}
    deltas = {}
    for key, total in cur.items():
        prev = int(last.get(key, 0))
        delta = total - prev if total >= prev else total   # 计数变小(删重建)→ 从当前值记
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
    _write("dev", {"writing-plans": {"use_count": 1, "view_count": 0}})   # 计数变小(删重建)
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

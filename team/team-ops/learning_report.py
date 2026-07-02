#!/usr/bin/env python3
"""learning_report.py — 学习周报(ADR 0056:漏斗 + 复利榜 + curator 代谢 + 健康)。

学习环(reflux v2,ADR 0021)的转速表:引擎在跑没跑、跑出了什么、promote 出去的 skill 有没有
真被用 —— 一份 md 回答。数据全部来自既有账本/文件,零 LLM:
  漏斗   oc_usage 账本的 FUNNEL_KINDS 事件(learn_deposit/reflect_run/skill_candidate/skill_promoted)
  复利榜 team/core/skills/ 里 metadata.oc.from 标记的"学来的 skill" × 账本 kind=skill 激活数
         (CC 侧 otel skill_activated + 脑侧 hermes_usage_scrape 同 kind 汇流)
  代谢   原生 skills/.usage.json 的 state/pinned(curator 治理的落点,复用 hermes_usage_scrape)
  健康   reflect_run 最近成功年龄 · pending 队列最老条目年龄 · hermes-home 备份 commit 年龄

北极星:近 30 天被激活的已 promote skill / 全部已 promote skill。

用法:
  learning_report.py                    # 打印本周报告(stdout)
  learning_report.py --deliver          # 另写 notebook(<notebook>/reports/)+ 飞书通知(lark_notify)
  learning_report.py --days 14          # 窗口天数(默认 7)
  learning_report.py --selftest
周 cron(agent 容器,先扫脑侧激活再出报):
  python3 /one-creator/team/team-ops/usage/hermes_usage_scrape.py && \
  python3 /one-creator/team/team-ops/learning_report.py --deliver
"""
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = os.path.dirname(HERE)
_REPO = os.path.dirname(_TEAM)
sys.path.insert(0, _TEAM)   # ADR 0055:走 materialize 公共门
sys.path.insert(0, os.path.join(HERE, "usage"))
from materialize import api  # noqa: E402
import hermes_usage_scrape as HUS  # noqa: E402
oc_usage = api.usage
oc_paths = api.paths

DAY = 86400


# ── 数据采集(每段 fail-soft:拿不到就标 n/a,报告永不因某段缺数而挂)───────────────────


def funnel(now, days, ledger=None, home=None):
    """账本漏斗事件 → 本窗口计数 + reflect 健康。"""
    evs = oc_usage.read_events(path=ledger, hermes_home=home, kinds=oc_usage.FUNNEL_KINDS)
    win = [e for e in evs if e.get("ts", 0) >= now - days * DAY]
    deposits = [e for e in win if e["kind"] == "learn_deposit"]
    by_role, by_slug = {}, {}
    for e in deposits:
        by_role[e.get("hand", "?")] = by_role.get(e.get("hand", "?"), 0) + 1
        by_slug[e["name"]] = by_slug.get(e["name"], 0) + 1
    reflects = [e for e in win if e["kind"] == "reflect_run"]
    last_ok = max((e["ts"] for e in evs
                   if e["kind"] == "reflect_run" and e.get("outcome") == "ok"), default=None)
    return {
        "deposits": len(deposits), "deposits_by_role": by_role, "deposits_by_slug": by_slug,
        "reflect_runs": [(e["ts"], e.get("outcome", "?")) for e in reflects],
        "reflect_last_ok_ts": last_ok,
        "candidates": sorted({(e.get("hand", "?"), e["name"]) for e in win
                              if e["kind"] == "skill_candidate"}),
        "promoted": sorted({(e["name"], e.get("outcome", "?")) for e in win
                            if e["kind"] == "skill_promoted"}),
    }


def learned_skills(team_dir=None):
    """资源中心里"学来的" skill(metadata.oc.from ∈ session/candidate/reverse-import)→ {name: from}。"""
    d = os.path.join(team_dir or os.path.join(_REPO, "team"), "core", "skills")
    out = {}
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".md"):
            continue
        try:
            head = open(os.path.join(d, fn), encoding="utf-8").read(2000)
        except OSError:
            continue
        m = re.search(r"^\s*oc:\s*\n\s*from:\s*(\S+)", head, re.M) \
            or re.search(r"from:\s*(session|candidate|reverse-import)\b", head)
        if m:
            out[fn[:-3]] = m.group(1)
    return out


def compounding(now, promoted, ledger=None, home=None):
    """复利榜:每个学来的 skill 的激活数(总/窗口)+ 北极星(30 天激活率)。
    激活 = 账本 kind=skill 事件(CC otel + hermes adapter 汇流),失败 outcome 不计。"""
    evs = [e for e in oc_usage.read_events(path=ledger, hermes_home=home, kinds={"skill"})
           if e.get("outcome") not in oc_usage.FAIL_OUTCOMES]
    rows = []
    active_30d = 0
    for name in sorted(promoted):
        mine = [e for e in evs if e["name"] == name]
        total = sum(int(e.get("count", 1)) for e in mine)
        recent = sum(int(e.get("count", 1)) for e in mine if e.get("ts", 0) >= now - 30 * DAY)
        active_30d += 1 if recent else 0
        rows.append({"skill": name, "from": promoted[name], "total": total, "last30d": recent})
    star = (active_30d, len(promoted))
    return {"rows": rows, "north_star": star}


def curator_metabolism(home):
    """原生 .usage.json 的 state/pinned 聚合(curator 治理的可见面)。"""
    states, pinned = {}, 0
    for skills in HUS.usage_entries(home).values():
        for entry in skills.values():
            st = entry.get("state") or "unknown"
            states[st] = states.get(st, 0) + 1
            pinned += 1 if entry.get("pinned") else 0
    return {"states": states, "pinned": pinned}


_STAMP = re.compile(r"^- \((\d{4}-\d{2}-\d{2} \d{2}:\d{2})\)")


def pending_oldest_ts(home):
    """pending 队列最老条目的 ts(队列空/不存在 → None)。"""
    p = os.path.join(home, "memories", ".reflux", "pending.md")
    if os.environ.get("OC_REFLUX_DIR"):
        p = os.path.join(os.environ["OC_REFLUX_DIR"], "pending.md")
    if not os.path.isfile(p):
        return None
    try:
        for line in open(p, encoding="utf-8"):
            m = _STAMP.match(line.strip())
            if m:
                return time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M"))
    except (OSError, ValueError):
        pass
    return None


def backup_age_s(home, now):
    """hermes-home 最近一次 git commit 的年龄秒数(非 git 仓/无 git → None)。"""
    try:
        r = subprocess.run(["git", "-C", home, "log", "-1", "--format=%ct"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return now - int(r.stdout.strip())
    except Exception:  # noqa: BLE001
        pass
    return None


# ── 报告 ─────────────────────────────────────────────────────────────────────


def _age(now, ts):
    if ts is None:
        return "n/a"
    d = max(0, now - ts)
    return f"{d / DAY:.1f}d" if d >= DAY else f"{d / 3600:.1f}h"


def build_report(now=None, days=7, home=None, ledger=None, team_dir=None):
    now = int(now if now is not None else time.time())
    home = home or oc_paths.resolve_hermes_home(_TEAM)
    fn = funnel(now, days, ledger=ledger, home=home if ledger is None else None)
    promoted = learned_skills(team_dir)
    cp = compounding(now, promoted, ledger=ledger, home=home if ledger is None else None)
    meta = curator_metabolism(home)
    oldest = pending_oldest_ts(home)
    bk = backup_age_s(home, now)

    L = [f"# 学习周报 {time.strftime('%Y-%m-%d', time.localtime(now))}(近 {days} 天)", ""]
    ok, total = cp["north_star"]
    L += [f"**北极星(复利率)**:{ok}/{total} 个已 promote 的 skill 近 30 天被激活"
          + (f"({ok / total:.0%})" if total else "(还没有 promote 出去的 skill)"), ""]
    L += ["## 漏斗", "",
          f"- deposit:**{fn['deposits']}** 条"
          + (f"(按角色 {fn['deposits_by_role']} · 按项目 {fn['deposits_by_slug']})" if fn["deposits"] else ""),
          "- reflect:" + (f"{len(fn['reflect_runs'])} 次 "
          + str([(time.strftime('%m-%d', time.localtime(t)), o) for t, o in fn["reflect_runs"]])
             if fn["reflect_runs"] else "**0 次 ⚠️**"),
          f"- 新候选:{len(fn['candidates'])} 个"
          + (f" {[f'{r}/{s}' for r, s in fn['candidates']]}" if fn["candidates"] else ""),
          f"- promote:{len(fn['promoted'])} 个"
          + (f" {[f'{n}({src})' for n, src in fn['promoted']]}" if fn["promoted"] else ""), ""]
    L += ["## 复利榜(学来的 skill 被激活情况)", ""]
    if cp["rows"]:
        L += ["| skill | 来源 | 激活(总) | 激活(30d) |", "|---|---|---|---|"]
        for r in sorted(cp["rows"], key=lambda x: -x["last30d"]):
            flag = " ⚠️零激活" if r["total"] == 0 else ""
            L.append(f"| {r['skill']}{flag} | {r['from']} | {r['total']} | {r['last30d']} |")
    else:
        L.append("(资源中心还没有学来的 skill)")
    L += ["", "## 代谢(原生 curator 治理面)", "",
          f"- skill 状态分布:{meta['states'] or 'n/a'} · pinned:{meta['pinned']}", ""]
    L += ["## 健康", "",
          "- 上次 reflect 成功:" + (f"{_age(now, fn['reflect_last_ok_ts'])} 前"
          if fn["reflect_last_ok_ts"] is not None else "**从未(账本无成功 reflect_run)⚠️**"),
          f"- pending 队列最老条目:{_age(now, oldest)}"
          + (" 前" if oldest is not None else "(队列空)")
          + (" **⚠️ 超 8 天,reflect 疑似断供**" if oldest and now - oldest > 8 * DAY else ""),
          f"- hermes-home 备份 commit:{_age(now, now - bk if bk is not None else None)} 前"
          + (" **⚠️ 超 1 小时,原生 cron 疑似停摆**" if bk is not None and bk > 3600 else "")
          if bk is not None else "- hermes-home 备份 commit:n/a(非 git 仓)", ""]
    return "\n".join(L)


def deliver(text, home=None):
    """写 notebook(<notebook>/reports/)+ 飞书摘要。两路各自 best-effort。"""
    out = {}
    nb = os.environ.get("OC_NOTEBOOK_DIR") or (
        "/notebook" if os.path.isdir("/notebook") else os.path.join(_REPO, "notebook"))
    try:
        d = os.path.join(nb, "reports")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"learning-weekly-{time.strftime('%Y-%m-%d')}.md")
        open(p, "w", encoding="utf-8").write(text)
        out["notebook"] = p
    except OSError as e:
        out["notebook_error"] = str(e)
    try:
        head = "\n".join(text.splitlines()[:12])
        r = subprocess.run([sys.executable,
                            os.path.join(_REPO, "brain-mcp", "bridge", "housekeeping", "lark_notify.py"),
                            "send", f"📚 学习周报\n{head}\n(全文在 notebook/reports/)"],
                           capture_output=True, text=True, timeout=30)
        out["lark"] = "sent" if r.returncode == 0 else f"rc={r.returncode}"
    except Exception as e:  # noqa: BLE001
        out["lark_error"] = str(e)
    return out


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    now = 1_800_000_000
    home = tempfile.mkdtemp()
    team = tempfile.mkdtemp()
    led = os.path.join(tempfile.mkdtemp(), "u.jsonl")
    # 账本:漏斗事件 + 激活事件
    oc_usage.record("one-creator", kind="learn_deposit", hand="dev", ts=now - DAY, path=led)
    oc_usage.record("one-creator", kind="learn_deposit", hand="qa", ts=now - 2 * DAY, path=led)
    oc_usage.record("weekly-reflect", kind="reflect_run", outcome="ok", ts=now - 3 * DAY, path=led)
    oc_usage.record("my-skill", kind="skill_candidate", hand="dev", ts=now - 3 * DAY, path=led)
    oc_usage.record("my-skill", kind="skill_promoted", outcome="candidate", ts=now - 2 * DAY, path=led)
    oc_usage.record("my-skill", kind="skill", hand="hermes", count=3, ts=now - DAY, path=led)
    oc_usage.record("dead-skill", kind="skill_promoted", outcome="session", ts=now - 40 * DAY, path=led)
    # 资源中心:两个学来的 skill
    os.makedirs(os.path.join(team, "core", "skills"))
    for n, src in (("my-skill", "candidate"), ("dead-skill", "session")):
        open(os.path.join(team, "core", "skills", f"{n}.md"), "w").write(
            f"---\nname: {n}\nmetadata:\n  oc:\n    from: {src}\n---\nbody\n")
    open(os.path.join(team, "core", "skills", "hand-written.md"), "w").write(
        "---\nname: hand-written\n---\nbody\n")   # 无 oc.from → 非学来的,不进复利榜
    # 原生 .usage.json(代谢)+ pending(健康)
    os.makedirs(os.path.join(home, "skills"))
    json.dump({"a": {"state": "active", "pinned": True}, "b": {"state": "stale"}},
              open(os.path.join(home, "skills", ".usage.json"), "w"))
    os.makedirs(os.path.join(home, "memories", ".reflux"))
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(now - 9 * DAY))
    open(os.path.join(home, "memories", ".reflux", "pending.md"), "w").write(
        f"- ({stamp}) [one-creator][dev] old entry\n")

    fn = funnel(now, 7, ledger=led)
    chk("漏斗:deposit=2(按角色 dev/qa 各1)", fn["deposits"] == 2 and fn["deposits_by_role"] == {"dev": 1, "qa": 1})
    chk("漏斗:窗口外的 promote 不计(dead-skill 40d 前)", fn["promoted"] == [("my-skill", "candidate")])
    chk("漏斗:reflect_last_ok 找到", fn["reflect_last_ok_ts"] == now - 3 * DAY)
    ls = learned_skills(team)
    chk("学来的 skill 识别(2 个;hand-written 不算)", ls == {"my-skill": "candidate", "dead-skill": "session"})
    cp = compounding(now, ls, ledger=led)
    chk("北极星 1/2(my-skill 激活过,dead-skill 零)", cp["north_star"] == (1, 2))
    chk("复利榜行:my-skill total=3", any(r["skill"] == "my-skill" and r["total"] == 3 for r in cp["rows"]))
    chk("代谢:states + pinned", curator_metabolism(home) == {"states": {"active": 1, "stale": 1}, "pinned": 1})
    chk("pending 最老条目解析到 9d 前", abs((now - pending_oldest_ts(home)) - 9 * DAY) < DAY / 2)
    rpt = build_report(now=now, days=7, home=home, ledger=led, team_dir=team)
    chk("报告成文:含北极星/漏斗/复利榜/健康", all(s in rpt for s in ("北极星", "## 漏斗", "复利榜", "## 健康")))
    chk("报告点名零激活(dead-skill ⚠️)", "dead-skill ⚠️零激活" in rpt)
    chk("报告报 pending 超 8 天", "疑似断供" in rpt)
    print("\n" + ("== learning_report selftest PASS ==" if ok else "== learning_report selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    import argparse
    ap = argparse.ArgumentParser(prog="learning_report.py")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--deliver", action="store_true", help="写 notebook + 飞书(默认只打印)")
    a = ap.parse_args()
    text = build_report(days=a.days)
    print(text)
    if a.deliver:
        print("\n---\n" + json.dumps(deliver(text), ensure_ascii=False))

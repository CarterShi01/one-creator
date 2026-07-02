#!/usr/bin/env python3
"""oc_usage.py — 资源级用量台账(popcon;ADR 0051 / execution-plan E11)。

资源"实际多被用"= **实测**信号,与**声明**的 tier(= Debian Priority)分开存(ADR 0051 铁律:
实测绝不进 team/core)。落 `$HERMES_HOME/projects/one-creator/resource-usage.jsonl`(经 oc_paths,
**append-only spool**:每事件一行 = 并发安全、无 read-modify-write 竞态,读时聚合 = popcon「事件→聚合」)。

★ metadata-only:只记 name/kind/hand/outcome/ts,**绝不记 args/内容**(record 签名本就不收)。
★ 写方 fail-safe:台账写失败静默,绝不阻塞主流程(遥测不该拖垮调用方)。

写方(live wiring,见 E11):
  · brain-mcp dispatch —— MCP 工具调用 +1(record(name, kind='mcp', hand=...))
  · CC hook —— skill 激活 spool(经 `oc_usage.py record --name <skill> --kind skill`)
读方(沙箱即用):
  · resource_pk —— 撮合 tier 先验 × usage 证据(推荐排序)
  · checkup --usage —— 资源级用量(裸 host 可读,补 role 级需 board 的缺)

与 tier 关系(ADR 0051):tier=声明先验(team/core,可 select);usage=实测证据(本台账,机器写)。
推荐器读时撮合,二者永不互写。
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
sys.path.insert(0, os.path.join(_TEAM, "materialize", "state"))   # ADR 0055:运行态模块归 state/
import oc_paths  # noqa: E402

LEDGER_NAME = "resource-usage.jsonl"


def ledger_path(ensure_dir=False, hermes_home=None):
    # OC_USAGE_LEDGER:显式指定台账文件(e2e/沙箱隔离用 —— 埋点方(learn-skill 等)在临时目录跑时
    # 绝不能落真台账/在 worktree 凭空建 hermes-home;测试还能借它断言事件)。
    envp = os.environ.get("OC_USAGE_LEDGER")
    if envp:
        if ensure_dir:
            d = os.path.dirname(os.path.abspath(envp))
            if d:
                os.makedirs(d, exist_ok=True)
        return envp
    h = hermes_home or oc_paths.resolve_hermes_home(_TEAM)
    return oc_paths.oc_ledger(h, LEDGER_NAME, ensure_dir=ensure_dir)


FAIL_OUTCOMES = {"error", "crashed", "timed_out", "gave_up", "fail", "failed", "blocked"}

# 学习漏斗事件(ADR 0056):与资源用量共账本、不同 kind。usage_counts 默认排除它们 ——
# 资源 popularity(resource_pk/checkup)只该数 skill/mcp 激活,漏斗事件另有读方(learning-report/心跳)。
FUNNEL_KINDS = {"learn_deposit", "reflect_run", "skill_candidate", "skill_promoted"}


def record(name, kind=None, hand=None, outcome=None, ts=None, count=1, path=None):
    """append 一条用量事件(metadata-only)。并发安全(O_APPEND 单行);失败静默(遥测 fail-safe,
    含 ev 构造在内——坏 ts 也不抛进调用方,review #8 修)。
    count>1:一条事件代表 N 次(gateway scraper 记 counter delta 用,免写 N 行)。count<=0 跳过。"""
    if not name:
        return
    try:
        count = int(count)
        if count <= 0:
            return
        ev = {"ts": int(ts if ts is not None else time.time()), "name": name}
        if kind:
            ev["kind"] = kind
        if hand:
            ev["hand"] = hand
        if outcome:
            ev["outcome"] = outcome
        if count != 1:
            ev["count"] = count
        p = path or ledger_path(ensure_dir=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    except Exception:
        pass  # 遥测绝不阻塞主流程(含 ev 构造)


def read_events(path=None, hermes_home=None, since_ts=None, kinds=None):
    """逐条读事件(解析失败的行跳过)→ list[dict]。since_ts=只要 ts>=它;kinds=只要这些 kind。
    漏斗读方(learning-report / 心跳)用这个;资源 popularity 用 usage_counts。台账不存在 = []。"""
    p = path or ledger_path(hermes_home=hermes_home)
    out = []
    if not os.path.isfile(p):
        return out
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if not isinstance(ev, dict) or not ev.get("name"):
                    continue
                if since_ts is not None and int(ev.get("ts", 0)) < int(since_ts):
                    continue
                if kinds is not None and ev.get("kind") not in kinds:
                    continue
                out.append(ev)
    except Exception:
        pass
    return out


def usage_counts(path=None, hermes_home=None, kinds=None):
    """聚合 spool → {name: count}。★只数成功(已知失败 outcome 不计入,防坏资源靠重试刷 popularity,
    review #3 修)。★默认排除学习漏斗事件(ADR 0056:FUNNEL_KINDS 不是资源激活,混进会虚增 popularity);
    kinds= 显式白名单时按白名单取(漏斗读方自取)。台账不存在 = 空 dict(优雅:读方回落 tier 先验)。"""
    counts = {}
    for ev in read_events(path=path, hermes_home=hermes_home, kinds=kinds):
        if kinds is None and ev.get("kind") in FUNNEL_KINDS:
            continue
        if ev.get("outcome") not in FAIL_OUTCOMES:
            n = ev["name"]
            counts[n] = counts.get(n, 0) + int(ev.get("count", 1))
    return counts


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    p = os.path.join(tempfile.mkdtemp(), LEDGER_NAME)
    chk("空台账 → {}", usage_counts(path=p) == {})
    record("git-ops", kind="skill", hand="claude-code", outcome="ok", path=p)
    record("git-ops", kind="skill", path=p)
    record("lark-mcp", kind="mcp", path=p)
    record("flaky-mcp", kind="mcp", outcome="error", path=p)   # 失败 outcome 不计
    record("flaky-mcp", kind="mcp", outcome="crashed", path=p)
    record("", path=p)  # 空 name 忽略
    chk("聚合计数正确(git-ops:2 lark-mcp:1)", usage_counts(path=p) == {"git-ops": 2, "lark-mcp": 1})
    chk("失败 outcome 不计入(flaky-mcp 全 error → 不进 counts)", "flaky-mcp" not in usage_counts(path=p))
    record("bulk-mcp", kind="mcp", count=5, path=p)   # 一条 = 5 次(gateway counter delta)
    record("bulk-mcp", kind="mcp", count=0, path=p)   # count<=0 跳过
    chk("count>1 一条计 N 次(bulk-mcp=5)", usage_counts(path=p).get("bulk-mcp") == 5)
    # ── 学习漏斗事件(ADR 0056)──
    record("one-creator", kind="learn_deposit", hand="dev", path=p, ts=100)
    record("weekly-reflect", kind="reflect_run", outcome="ok", path=p, ts=200)
    record("weekly-reflect", kind="reflect_run", outcome="error", path=p, ts=300)
    record("my-skill", kind="skill_candidate", hand="dev", path=p, ts=400)
    record("my-skill", kind="skill_promoted", outcome="candidate", path=p, ts=500)
    chk("漏斗事件默认不进资源 popularity(usage_counts 无 learn_deposit/weekly-reflect/skill_*)",
        not ({"one-creator", "weekly-reflect", "my-skill"} & set(usage_counts(path=p))))
    chk("kinds 白名单显式取漏斗(skill_promoted → my-skill:1)",
        usage_counts(path=p, kinds={"skill_promoted"}) == {"my-skill": 1})
    evs = read_events(path=p, kinds=FUNNEL_KINDS)
    chk("read_events 按 kinds 取全漏斗(5 条,含 error 的 reflect_run)", len(evs) == 5)
    chk("read_events since_ts 过滤(ts>=300 → 3 条)",
        len(read_events(path=p, since_ts=300, kinds=FUNNEL_KINDS)) == 3)
    chk("事件 metadata-only(无 args/内容字段)",
        all(set(json.loads(l)) <= {"ts", "name", "kind", "hand", "outcome", "count"} for l in open(p) if l.strip()))
    chk("写 fail-safe(坏路径不抛)", (record("x", path="/no/such/dir/x.jsonl") or True))
    print("\n" + ("== oc_usage selftest PASS ==" if ok else "== oc_usage selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(_selftest())
    if a and a[0] == "record":
        import argparse
        ap = argparse.ArgumentParser(prog="oc_usage.py record")
        ap.add_argument("--name", required=True)
        ap.add_argument("--kind")
        ap.add_argument("--hand")
        ap.add_argument("--outcome")
        ns = ap.parse_args(a[1:])
        record(ns.name, kind=ns.kind, hand=ns.hand, outcome=ns.outcome)
        sys.exit(0)
    if a and a[0] == "counts":
        print(json.dumps(usage_counts(), ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__)
    sys.exit(2)

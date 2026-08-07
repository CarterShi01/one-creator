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

# ── 覆盖面声明(ADR 0059 定律4:"没探头" ≠ "声明不计")──────────────────────────
# 每个 kind 明确判「计量吗、为什么」。消费者/审计据此区分"漏做探头"与"有判据地不计"。
METERED = {
    "role":  "联邦自看板(交易权威,永不进账本);修剪决策的主语",
    "skill": "脑内 .usage.json + 手内 OTel 两探头;promote/退役决策靠它",
    "mcp":   "leaf-mcp 经网关 prometheus scrape;下线决策",
}
NOT_METERED = {
    "cc-plugin": "物化成 CC 内 skill/command,价值已透 skill 激活显形;单独计=重复",
    "command":   "plumbing,全局少量;去留是设计判断非数据判断",
    "hook":      "plumbing,全局少量;去留是设计判断非数据判断",
    # 系统/直连 stdio mcp(serena/github/team-ops)= 底座非可修剪资源,不经网关故天然不计(与 tier:system 咬合)
}
ROLE_KIND = "role"   # 联邦读面里唯一走看板(非账本)的 kind


def _current_user():
    """这次记账归谁。**取不到就不写这个键**(= 未归属),不兜底成创始人。

    与 `ownership.owner_of` 同一条纪律:未归属的正确处置是"没有这个字段",
    而不是"算在某个人头上" —— 后者会让别人的花费静默出现在他的账上。
    """
    try:
        import principal_ctx                       # brain-mcp 在 path 上时才有
        return str(principal_ctx.current_or("") or "")
    except Exception:  # noqa: BLE001 —— 手侧/裸脚本没有 brain-mcp
        return str(os.environ.get("OC_USER") or "")


def record(name, kind=None, hand=None, outcome=None, ts=None, count=1, path=None,
           user=None):
    """append 一条用量事件(metadata-only)。并发安全(O_APPEND 单行);失败静默(遥测 fail-safe,
    含 ev 构造在内——坏 ts 也不抛进调用方,review #8 修)。
    count>1:一条事件代表 N 次(gateway scraper 记 counter delta 用,免写 N 行)。count<=0 跳过。

    ★ storage-convergence M4:信封多一个可选的 `user`。此前信封是
    `{ts,kind,name,hand,outcome,count}` —— **有 hand 没有 user**,于是多用户下
    "这个月烧了多少"是所有人加总,谁也算不清自己的。这是单用户假设的残留。

    **不写死必填**:遥测的第一纪律是不阻塞主流程,把它变成必填会让取不到身份的
    调用点开始编造一个。取不到就不写这个键 —— 未归属是一个诚实的状态。
    """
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
        who = user if user is not None else _current_user()
        if who:
            ev["user"] = who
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


# ── 联邦读面(ADR 0059 定律3:role 自看板 / 资源自账本,统一读面不统一存储)────────────
def _role_counts_from_board():
    """role 的使用 = 派卡 = 交易,看板(kanban.db)是权威,永不进账本。
    读看板每 assignee 的派卡数(= checkup.usage() 的核心 6 行,正名成公共门)。
    裸 host / 无 vendor / 无 board → None(优雅降级,与 checkup 一致,绝不写账本)。"""
    try:
        import os as _os, sys as _sys
        bm = _os.path.abspath(_os.path.join(_TEAM, "..", "brain-mcp"))
        if bm not in _sys.path:
            _sys.path.insert(0, bm)
        import _paths  # noqa: F401 — brain-mcp 扁平 sys.path 引导(kanban_tools 在 native/kanban/,必须先它)
        import kanban_tools as kt   # eager kb();裸 host / 无 board 抛
        counts = {}
        # ★ 只扫**活板**(ADR 0087 修订)。板粒度 = 一个 WorkItem 一块之后,
        #   `known_boards()` 含所有历史死板且永不回落 —— 用量账本扫它们纯属白烧,
        #   而且会把早已结束的活的 assignee 一直算进"在用"。算不出就退回全量。
        try:
            from workitem_boards import live_boards
            scan = live_boards()
        except Exception:  # noqa: BLE001
            scan = None
        if scan is None:
            scan = kt.known_boards()
        for b in scan:
            # ★list_cards 返回 {"board","status","count","cards":[...]};卡在 "cards" 键下(不是顶层可迭代!
            #   checkup.usage() 曾直接 for c in list_cards(...) 迭代 dict 键 → c.get 抛 → 静默 None,已实测修正)
            for c in kt.list_cards(board=b, limit=1000).get("cards", []):
                a = c.get("assignee")
                if a:
                    counts[a] = counts.get(a, 0) + 1
        return counts
    except Exception:
        return None   # board 不可达 —— 联邦读面对 role 返回 None,消费者据此显示"需 board 环境"


def of(kind, name=None, path=None, hermes_home=None):
    """★统一读面(ADR 0059):按 kind 联邦到正确的源,消费者只认这一扇门、不知底下两个源。
      · kind='role' → 看板(交易权威);name 给则返回该角色派卡数(board 不可达→None),不给则 {role:count}
      · 其余 kind(skill/mcp/…)→ 账本;name 给则返回该资源激活数,不给则 {name:count}(只该源该 kind)
    覆盖面:METERED/NOT_METERED 声明谁计谁不计(定律4)。"""
    if kind == ROLE_KIND:
        board = _role_counts_from_board()
        if name is None:
            return board          # None(board 不可达)或 {role: 派卡数}
        return None if board is None else board.get(name, 0)
    # 资源族:读账本,按该 kind 过滤(kinds={kind} 走白名单路径,不被 FUNNEL 默认排除逻辑干扰)
    counts = usage_counts(path=path, hermes_home=hermes_home, kinds={kind})
    return counts if name is None else counts.get(name, 0)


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
    # ── 联邦读面 of()(ADR 0059 定律3)──
    chk("of('skill','git-ops') 读账本 → 2", of("skill", "git-ops", path=p) == 2)
    chk("of('mcp') 读账本 → {lark-mcp:1, bulk-mcp:5}", of("mcp", path=p) == {"lark-mcp": 1, "bulk-mcp": 5})
    chk("of('skill','不存在') → 0", of("skill", "nope", path=p) == 0)
    # role 走看板(离线 selftest 无 board → 优雅 None,绝不落账本)
    chk("of('role') 无 board 环境 → None(联邦降级,不写账本)", of("role") is None)
    chk("of('role','dev') 无 board → None", of("role", "dev") is None)
    chk("role 事件从不落账本(账本里无 kind=role)",
        all(json.loads(l).get("kind") != "role" for l in open(p) if l.strip()))
    # 覆盖面声明(定律4)
    chk("覆盖表:role/skill/mcp 计量,cc-plugin/command/hook 声明不计",
        set(METERED) == {"role", "skill", "mcp"} and set(NOT_METERED) == {"cc-plugin", "command", "hook"})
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

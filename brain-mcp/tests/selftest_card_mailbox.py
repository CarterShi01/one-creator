"""selftest_card_mailbox — S5/S6/S7:四条边 · 编译器 · 分流器(2026-08-11)。

考的都是"错了不会报错"的那类语义:

  S5  写闸(没租约不许写)· append-only 真的只加不改 · 双投影无交集且并集完整
  S6  只吃直接依赖 · 可重算 · 手改 INHERITED 被覆盖
  S7  只问 FINDING · 不做硬门

需要 `backlog` 二进制(设 `OC_BACKLOG_BIN`);没有则整体跳过并明说。
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
import card_mailbox as M  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []
P, U = "demo", "wi_mailbox"
BOARD = "%s/%s" % (P, U)
H1 = {"user": "u1", "hand": "cc-a"}
H2 = {"user": "u1", "hand": "cc-b"}


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


def main():
    if not B.binary():
        print("⏭  SKIP selftest_card_mailbox — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return
    tmp = tempfile.mkdtemp(prefix="oc-mailbox-")
    os.environ["OC_MEMORY_ROOT"] = tmp
    os.environ["OC_LEASE_DB"] = os.path.join(tmp, "oc.db")

    # ★ 2026-08-11:本文件不经 `app/wiring.py`,端口化之后要自己接两份 ——
    #   接的实现与线上逐字相同(`app/wiring.py` 那两段),只是接线动作自己做。
    #   ① execution 只要「一个 unit 住在哪」,不该 import memory 域(结构不变量 2)。
    import memory_space                                        # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects,
                            units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    #   ② work 的卡信箱不该 import execution —— 把那条隐式契约接成显式四格。
    #   ⚠️ `write_lock` 必须是后端**那一把**锁,不能新建一把:卡信箱的写与后端的写
    #      要串行,各持各的等于没锁。
    M.register_card_backend(get_card=B.get_card,
                            list_cards=B.list_cards,
                            run_cli=B._cli,
                            write_lock=B._WRITE_LOCK)

    B.init_unit(P, U)
    g = B.create_graph(P, U, [{"title": "上游 A"}, {"title": "上游 B"},
                              {"title": "下游 C", "depends_on": [0, 1]}])
    a, b, c = g["ids"]
    check("[准备] 三卡图建成", g["ok"], g.get("error"))

    # ── S5 写闸:没租约不许写 ───────────────────────────────────────────────
    try:
        M.append_finding(P, U, a, H1, 1, "无租约就写")
        check("[S5] ★ 没有租约时拒绝写 FINDING", False)
    except M.WriteRefused as e:
        check("[S5] ★ 没有租约时拒绝写 FINDING", True, str(e)[:60])

    LEASE.acquire(BOARD, a, H1, run_id=1)
    check("[S5] 有租约后可写 FINDING",
          M.append_finding(P, U, a, H1, 1, "A 的发现一").get("ok"))
    try:
        M.append_finding(P, U, a, H2, 2, "别人的手")
        check("[S5] ★ 别的 holder 写同一张卡被拒", False)
    except M.WriteRefused as e:
        check("[S5] ★ 别的 holder 写同一张卡被拒", True, str(e)[:40])
    try:
        M.append_finding(P, U, a, H1, 999, "旧 run")
        check("[S5] ★ run 被取代后写被拒(迟到的写)", False)
    except M.WriteRefused as e:
        check("[S5] ★ run 被取代后写被拒(迟到的写)", True, str(e)[:40])

    # ── append-only:只加不改 ────────────────────────────────────────────────
    M.append_finding(P, U, a, H1, 1, "A 的发现二")
    fin = M.edges(P, U, a)["FINDING"]
    check("[S5] ★ FINDING 是 append-only(第一条原样还在)",
          "A 的发现一" in fin and "A 的发现二" in fin, fin.replace("\n", " | "))

    # ── INHERITED 是派生物,手写不了 ────────────────────────────────────────
    try:
        M._gate(P, U, a, H1, 1, "INHERITED")
        check("[S5] ★ INHERITED 手写不了(派生物)", False)
    except M.WriteRefused as e:
        check("[S5] ★ INHERITED 手写不了(派生物)", True, str(e)[:40])

    # ── NOTES 走原生(glue-only:不自己改文件)────────────────────────────────
    check("[S5] NOTES 走上游原生 --append-notes",
          M.write_notes(P, U, a, H1, 1, "进展一").get("ok"))
    M.write_notes(P, U, a, H1, 1, "进展二")
    notes = M.edges(P, U, a)["NOTES"]
    check("[S5] NOTES 原生 append 生效(两条都在)",
          "进展一" in notes and "进展二" in notes, notes.replace("\n", " | "))
    check("[S5] Runner 可用 board 形状经同一 lease 闸追加 NOTES",
          M.append_runner_notes(BOARD, a, H1, 1, "OC_HITL_REQUEST probe").get("ok"))
    rows = M.pending_rows(BOARD, a)
    check("[S5] pending 读取保持整段 NOTES，不按行破坏 JSON fence",
          len(rows) == 1 and "OC_HITL_REQUEST probe" in rows[0]["body"], rows)
    B._cli(P, U, ["task", "edit", str(a), "--status", "Blocked"])
    check("[S5] 已校验的控制面答复可在 blocked/无 lease 阶段追加 NOTES",
          M.append_control_notes(BOARD, a, "principal://founder",
                                 "OC_HITL_RESOLVED probe").get("ok"))
    check("[S5] 控制面 NOTES append 不覆盖已有进展",
          all(text in M.edges(P, U, a)["NOTES"] for text in
              ("进展一", "OC_HITL_REQUEST probe", "OC_HITL_RESOLVED probe")))

    # ── 双投影:无交集,并集完整 ────────────────────────────────────────────
    B._cli(P, U, ["task", "edit", str(a), "--ac", "判据一"])
    agent = M.project_for(P, U, a, "agent")
    human = M.project_for(P, U, a, "human")
    check("[S5] ★ 双投影无交集", not (set(agent) & set(human)), (sorted(agent), sorted(human)))
    check("[S5] ★ 双投影并集 = 四条边",
          set(agent) | set(human) == {"INHERITED", "NOTES", "FINDING", "ACCEPTANCE"})
    check("[S5] agent 侧拿 INHERITED/NOTES,human 侧拿 FINDING/ACCEPTANCE",
          set(agent) == {"INHERITED", "NOTES"} and set(human) == {"FINDING", "ACCEPTANCE"})
    check("[S5] ACCEPTANCE 读的是原生 AC 块", "判据一" in human["ACCEPTANCE"], human["ACCEPTANCE"])

    # cancel 是控制面接管动作：它先归档/释放 lease 再留理由，不能冒充旧 holder。
    # 必须按生产顺序测 archived，而不是只在 blocked 上误绿。
    B._cli(P, U, ["task", "edit", str(a), "--status", "Archived"])
    check("[S5] archived 后控制面作废理由仍可在无 lease 时追加 FINDING",
          M.append_override_finding(P, U, a, "principal://founder", "主动停止探针").get("ok"))
    override = M.edges(P, U, a)["FINDING"]
    check("[S5] 作废理由带 actor 且不覆盖既有 FINDING",
          "principal://founder" in override and "主动停止探针" in override
          and "A 的发现一" in override, override.replace("\n", " | ")[:180])

    # ── S6 编译器 ──────────────────────────────────────────────────────────
    LEASE.acquire(BOARD, b, H1, run_id=2)
    M.append_finding(P, U, b, H1, 2, "B 的发现")
    r = M.compile_inherited(P, U, c)
    inh = M.edges(P, U, c)["INHERITED"]
    check("[S6] 编译成功", r.get("ok"), r)
    check("[S6] ★ 两张上游卡的 FINDING 都进了下游 INHERITED",
          "A 的发现一" in inh and "B 的发现" in inh, inh.replace("\n", " | ")[:120])
    check("[S6] ★ 带出处(下游要能追回是哪张卡说的)", ("from:%s" % a) in inh)

    check("[S6] ★ 只吃直接依赖:A 自己没有依赖 → INHERITED 为空提示",
          M.compile_inherited(P, U, a)["candidates"] == 0)

    # 可重算 + 覆盖手改
    M.set_inherited(P, U, c, "手工乱写的内容")
    M.compile_inherited(P, U, c)
    inh2 = M.edges(P, U, c)["INHERITED"]
    check("[S6] ★ 可重算,且手改 INHERITED 被覆盖(派生物不是账本)",
          "手工乱写的内容" not in inh2 and "B 的发现" in inh2)

    M.append_finding(P, U, b, H1, 2, "B 的发现二(后加的)")
    M.compile_inherited(P, U, c)
    check("[S6] ★ 上游 FINDING 变更后重编译,下游随之更新",
          "B 的发现二(后加的)" in M.edges(P, U, c)["INHERITED"])

    # 可注入编译器（生产上是 LLM；这里证明接缝存在且被真的调用）
    called = {}

    def fake(card, findings):
        called["n"] = len(findings)
        return "只留一条"
    M.compile_inherited(P, U, c, compiler=fake)
    check("[S6] ★ 编译器可注入(策略是策略,内核里不放模型)",
          called.get("n") == 2 and M.edges(P, U, c)["INHERITED"] == "只留一条")

    # ── S7 分流器 ──────────────────────────────────────────────────────────
    items = M.harvest_list(P, U)
    findings = {i["finding"] for i in items}
    check("[S7] ★ 关单清单只收 FINDING(不收 NOTES/INHERITED/ACCEPTANCE)",
          "A 的发现一" in findings and "B 的发现" in findings
          and not any("进展" in f for f in findings), sorted(findings))
    check("[S7] 每条带出处卡与四个去向", items and set(items[0]["targets"]) ==
          {"adr", "design", "memory", "archive"})
    check("[S7] ★ 不做硬门:harvest_list 只产清单,不改任何卡、不阻止关卡",
          M.edges(P, U, a)["FINDING"] == override)

    shutil.rmtree(tmp, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ S5/S6/S7:四条边写闸与双投影正确、编译器可重算可注入、分流器只问 FINDING 且不做硬门。")


if __name__ == "__main__":
    main()

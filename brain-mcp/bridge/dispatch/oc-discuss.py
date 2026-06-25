#!/usr/bin/env python3
"""oc-discuss.py — 团队讨论 / council 机制 v0(ADR 0032 议事面 · ADR 0033 走公开 CLI)。

让多个【真 profile】就一个议题轮流发言,driver(缝)持有共享 transcript、每轮喂给下一位;
主持人 profile 每轮判终止,收敛后综合出【讨论纪要:共识 + 分歧 + 建议】。

原理(ADR 0032 §"借身份 + 搬记录本"):
  原生 Hermes 没有"profile 间互相对话"的总线 —— profile 间只经看板单向 handoff(DAG)。
  讨论是 loop 不是 DAG,所以反转成:driver 每轮"借"一个 profile 的身份发言一次,
  profile 本身无状态(下轮重新喂 transcript),"对话"这件事的状态全在 driver 手上。
  → profile = 身份(谁在说);loop = 协议(怎么轮、何时停),协议归 driver(偷 AutoGen
    的 speaker-selection + termination 两个模式)。

为什么走公开 CLI 不 import run_agent.AIAgent(ADR 0033 第 2 条):
  公开 `hermes -p <role> chat -q` 比内部 AIAgent 构造稳,且 CLI 自己完整解析 profile 配置
  (SOUL / 记忆 / skills / model)→ 免掉 reflux-reflect 里那个 `_model_kwargs()` hack。

铁律对账(ADR 0032 §五条铁律):
  ① 议事只产 memo,不派活/不写 board 结构(单写者不破)。机制=【会议纪律(框架词)非能力闸】:辩手
  保有全能力(可做小实验/查证佐证观点),按纪律不启动真工程、不派卡;真派卡等方案定了走 plan_commit +
  创始人门(现实会议机制:开会只做最少支撑性动作,真活等方案定了再干)。④ 记忆模型(2026-06-19 定 a 案,ADR 0032):
  CLI 无 skip-memory flag → 各轮以 skip_memory=False 跑,各 profile 记自己看到/说的那部分、
  主持人(team-discuss)累积全局议事史 —— 视为无害且有用(角色按视角积累经验,主持人记得
  主持过的会),接受 background_review 据此造 skill;最终 memo 仍经 learn_deposit 回流项目记忆(v1)。

跑在 agent 容器(有 hermes bin);经 native cron --no-agent --script,或座舱 /team discuss(team_discuss)触发。

用法:
  oc-discuss.py --question "..." [--panel architect security] [--chair team-discuss] [--rounds 4] [--mode state_machine]
  oc-discuss.py --selftest        # 离线 dry-run 验循环逻辑(本沙箱 / CI 可跑,不调 hermes)

默认 panel/chair = roster 角色(ADR 0032 第 7 条:chair 用专职 council-chair profile team-discuss
当主持人,architect/security 当两个对立视角=设计 vs 风险)。panel 成员须是已物化的 Hermes profile
(gen-profiles 已生成);`hermes -p <role>` 自己解析该 profile,driver 不必设 HERMES_HOME。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

# ── 主持人 / 辩手的框架词(prompt-ware)──────────────────────────────────────────
_CHAIR_OPEN = (
    "【讨论主持 · 开场】你是本场讨论的主持人。议题:\n{question}\n\n"
    "与会者:{panel}。规则:① 紧扣议题、给论据不空谈;② 后说的人要回应前面已说的;"
    "③ 你不替任何与会者发言;④ 这是讨论不是开工——与会者可做小实验/查证佐证观点,但别启动真工程、别建卡派活,"
    "真正的活等方案定了再走 plan_commit。请用 2-3 句框定本场要解决的核心问题与评判标准,然后宣布开始。"
)
_PANELIST = (
    "【讨论 · 轮到你发言 · 你的身份:{role}】议题:\n{question}\n\n"
    "目前为止的讨论:\n{transcript}\n\n"
    "请以 **{role}** 的立场,就议题给出你这一轮的发言:针对前面的论点表态(同意/反驳/补充),给出理由与证据,"
    "必要时提出你认为最该被质疑的假设。**这是讨论不是开工**:你可以做小动作佐证(查代码/记忆、跑个小验证实验),"
    "但别启动真正的工程、别建卡派活——真正的活等方案定了再做。控制在 200 字内,给有依据的观点,别复述别人。"
)
_CHAIR_CHECK = (
    "【讨论主持 · 判终止】下面是目前的讨论:\n{transcript}\n\n"
    "判断现在该不该继续:若各方已达成实质共识、或已陷入无新论点的僵局,则停止;否则继续。"
    "你的回答最后**必须**单独一行,精确给出三者之一:`VERDICT: CONSENSUS` / `VERDICT: DEADLOCK` / `VERDICT: CONTINUE`。"
)
_CHAIR_SYNTH = (
    "【讨论主持 · 综合纪要】议题:\n{question}\n\n全程讨论:\n{transcript}\n\n"
    "请产出一份讨论纪要,严格分三节:\n"
    "## 共识\n(各方一致认可的结论)\n## 分歧 / 保留意见\n(未达成一致之处 + 各自理由)\n## 建议\n"
    "(给创始人的可执行建议;如需落卡,只描述建议,不替他决定)"
)

_STOP_VERDICTS = ("CONSENSUS", "DEADLOCK")


def _render(transcript: list[tuple[str, str]]) -> str:
    """把 (role, text) 列表渲染成可读 transcript。"""
    return "\n\n".join(f"[{role}]: {text}" for role, text in transcript)


def _invoke_profile(role: str, prompt: str, *, max_turns: int = 3, timeout: int = 300) -> str:
    """借 `role` 的身份发言一次 —— 走公开 CLI(ADR 0033 第 2 条),捕获 stdout。

    `hermes -p <role> chat -q "<prompt>" --quiet`:`-p` 在 chat 前(dispatcher 原生同款),
    `-q` 一次性查询;`--quiet`=programmatic 模式,stdout 只出 final response(去掉 banner/spinner/
    tool 预览,session 信息走 stderr)。CLI 自己解析该 profile 的 SOUL/记忆/skills/model。
    """
    cmd = ["hermes", "-p", role, "chat", "-q", prompt, "--quiet", "--max-turns", str(max_turns)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env={**os.environ})
    if r.returncode != 0:
        raise RuntimeError(f"hermes -p {role} chat 失败 rc={r.returncode}: {(r.stderr or '')[:300]}")
    return (r.stdout or "").strip()


def _select_speaker(mode: str, panel: list[str], rnd: int) -> str:
    """speaker-selection(偷自 AutoGen GroupChatManager)。

    v0 两种确定性模式都落到"按 panel 轮转":
      - state_machine:panel=[proposer, skeptic] 时即 proposer↔skeptic 交替(状态机最小形态)
      - round_robin:同样按 panel 顺序轮转
    v1 再加 mode=auto(主持人 LLM 看 transcript 选下一个)。
    """
    return panel[(rnd - 1) % len(panel)]


def _is_stop(verdict_text: str) -> tuple[bool, str]:
    """解析主持人 termination 裁决(偷自 AutoGen termination condition)。"""
    last = ""
    for line in (verdict_text or "").splitlines():
        s = line.strip()
        if s.upper().startswith("VERDICT:"):
            last = s.split(":", 1)[1].strip().upper()
    return (last in _STOP_VERDICTS, last or "CONTINUE")


def discuss(
    question: str,
    panel: list[str],
    *,
    chair: str = "team-discuss",
    rounds: int = 4,
    mode: str = "state_machine",
    check_each_round: bool = True,
    invoke=None,
) -> dict:
    """讨论循环 driver。invoke(role, prompt)->str 默认走 CLI;dry-run/测试时注入 stub。

    只产出纪要(memo)+ transcript;**不写任何 board 结构**(ADR 0032 单写者红线)。
    """
    invoke = invoke or _invoke_profile
    transcript: list[tuple[str, str]] = []

    opening = invoke(chair, _CHAIR_OPEN.format(question=question, panel=", ".join(panel)))
    transcript.append((chair, opening))

    rounds_run = 0
    stop_reason = "MAX_ROUNDS"
    for rnd in range(1, rounds + 1):
        rounds_run = rnd
        speaker = _select_speaker(mode, panel, rnd)
        turn = invoke(speaker, _PANELIST.format(role=speaker, question=question, transcript=_render(transcript)))
        transcript.append((speaker, turn))
        if check_each_round:
            verdict = invoke(chair, _CHAIR_CHECK.format(transcript=_render(transcript)))
            stop, reason = _is_stop(verdict)
            if stop:
                stop_reason = reason
                break

    memo = invoke(chair, _CHAIR_SYNTH.format(question=question, transcript=_render(transcript)))
    return {
        "question": question,
        "panel": panel,
        "chair": chair,
        "mode": mode,
        "rounds_run": rounds_run,
        "stop_reason": stop_reason,
        "transcript": [{"role": r, "text": t} for r, t in transcript],
        "memo": memo,
    }


# ── card-worker 模式(v1):bridge 分流来的议事卡,跑完回写 result ──────────────────────
# 路径:team_discuss 建卡(skills=[discuss],body=JSON spec)→ patched dispatcher 经 handoff_skill
# 路由到 bridge → bridge 见 discuss skill → 起本脚本 --card-worker → 这里读卡跑议事 → K.complete。
def _parse_spec(info: dict) -> dict:
    """从卡解析议事参数。body 优先按 JSON {question,panel,chair,rounds,mode};解析不了就把 body/title 当议题。"""
    body = (info or {}).get("body") or ""
    spec = {}
    try:
        if body.strip().startswith("{"):
            spec = json.loads(body)
    except Exception:  # noqa: BLE001 — body 非 JSON 就走兜底
        spec = {}
    return {
        "question": spec.get("question") or body.strip() or (info or {}).get("title") or "(无议题)",
        "panel": spec.get("panel") or ["architect", "security"],
        "chair": spec.get("chair") or "team-discuss",
        "rounds": int(spec.get("rounds") or 4),
        "mode": spec.get("mode") or "state_machine",
        "check_each_round": bool(spec.get("check_each_round", True)),
    }


def run_card(K, card: str, run_id: int, board, *, invoke=None, on_memo=None) -> dict:
    """card-worker 纯核心(K / invoke / on_memo 可注入 → 离线 selftest)。

    读卡 spec → 跑议事 loop → K.complete(memo, run-id 守卫)。on_memo(out, spec) 做 reflux+通知(best-effort)。
    返回 {status: completed|superseded, ...}。**只回写 result,不写 board 结构**(ADR 0032 单写者红线)。
    """
    info = K.get(card, board=board) or {}
    spec = _parse_spec(info)
    out = discuss(spec["question"], spec["panel"], chair=spec["chair"], rounds=spec["rounds"],
                  mode=spec["mode"], check_each_round=spec["check_each_round"], invoke=invoke)
    res = K.complete(card, out["memo"], expected_run_id=run_id, board=board)
    if not (res or {}).get("ok"):
        return {"status": "superseded", "rounds_run": out["rounds_run"]}
    if on_memo:
        try:
            on_memo(out, spec)
        except Exception as e:  # noqa: BLE001 — reflux/通知与完成解耦
            print(f"oc-discuss on_memo skip: {e}", file=sys.stderr)
    return {"status": "completed", "rounds_run": out["rounds_run"], "stop_reason": out["stop_reason"]}


def _card_worker() -> int:
    """handoff worker 入口:从 HERMES_KANBAN_* env 读议事卡,跑完回写。bridge 在见到 discuss skill 时调本模式。"""
    card = os.environ.get("HERMES_KANBAN_TASK")
    run_id = os.environ.get("HERMES_KANBAN_RUN_ID")
    board = os.environ.get("HERMES_KANBAN_BOARD")
    if not (card and run_id):
        print("oc-discuss card-worker: 缺 HERMES_KANBAN_TASK/RUN_ID", file=sys.stderr)
        return 2
    # restructure: 本文件现在 bridge/dispatch/ → 上溯找 brain-mcp 根 + import _paths(kanban_tools 跨 native/ 域)
    brain = os.environ.get("OC_BRAIN_MCP_DIR")
    if not brain:
        _d = os.path.dirname(os.path.abspath(__file__))
        while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "_paths.py")):
            _d = os.path.dirname(_d)
        brain = _d
    if brain not in sys.path:
        sys.path.insert(0, brain)
    import _paths  # noqa: F401,E402 — brain-mcp 全子目录入 path
    import kanban_tools as K  # noqa: E402
    rid = int(run_id)

    def _on_memo(out, spec):
        try:
            import reflux
            reflux.deposit(out["memo"], slug=board, role="council", title="议事:" + spec["question"][:60])
        except Exception as e:  # noqa: BLE001
            print(f"oc-discuss reflux skip: {e}", file=sys.stderr)
        try:
            import lark_notify
            info = K.get(card, board=board) or {}
            lark_notify.send_text(f"🗣️ 议事完成:{info.get('title') or card}\n纪要已写回卡 {card} 的 result(webui 可看)。")
        except Exception as e:  # noqa: BLE001
            print(f"oc-discuss notify skip: {e}", file=sys.stderr)

    try:
        r = run_card(K, card, rid, board, on_memo=_on_memo)
        print(f"oc-discuss {card} → {r['status']} ({r.get('rounds_run')}轮/{r.get('stop_reason','-')})")
        return 0
    except Exception as e:  # noqa: BLE001 — 任何失败 → block 交回 review(run-id 守卫)
        try:
            K.block(card, f"discuss failed: {e}", expected_run_id=rid, board=board)
        except Exception:  # noqa: BLE001
            pass
        print(f"oc-discuss {card} → blocked: {e}", file=sys.stderr)
        return 1


# ── 离线 selftest(dry-run,不调 hermes;本沙箱 / CI 可跑)─────────────────────────
def _selftest() -> int:
    fails = []
    n = [0]

    def check(name, ok):
        n[0] += 1
        print(("✅" if ok else "❌") + " " + name)
        if not ok:
            fails.append(name)

    # stub invoker:第 2 轮后主持人判共识 → 验早停 + transcript 累积 + 纪要产出
    calls = {"n": 0}

    def stub(role, prompt):
        calls["n"] += 1
        if "判终止" in prompt:
            # 头一轮 CONTINUE,之后 CONSENSUS(验早停)
            return "略。\nVERDICT: " + ("CONTINUE" if "[skeptic]" not in prompt else "CONSENSUS")
        if "综合纪要" in prompt:
            return "## 共识\nX\n## 分歧 / 保留意见\nY\n## 建议\nZ"
        if "开场" in prompt:
            return "开场:核心问题是 …,评判标准 …。开始。"
        return f"({role} 的发言)"

    out = discuss("要不要做 X?", ["proposer", "skeptic"], chair="team-discuss",
                  rounds=4, mode="state_machine", invoke=stub)

    check("transcript 含开场 + 至少 2 轮发言", len(out["transcript"]) >= 3)
    check("speaker-selection 交替 proposer/skeptic",
          out["transcript"][1]["role"] == "proposer" and out["transcript"][2]["role"] == "skeptic")
    check("termination 早停(stop_reason=CONSENSUS,未跑满 4 轮)",
          out["stop_reason"] == "CONSENSUS" and out["rounds_run"] < 4)
    check("纪要含三节(共识/分歧/建议)",
          all(k in out["memo"] for k in ("共识", "分歧", "建议")))
    check("只产 memo,无 board 结构(返回里没有 card/task 字段)",
          not any(k in out for k in ("card", "task", "board_writes")))

    # _is_stop 解析
    check("_is_stop 认 CONSENSUS", _is_stop("foo\nVERDICT: CONSENSUS")[0] is True)
    check("_is_stop 认 CONTINUE 不停", _is_stop("VERDICT: CONTINUE")[0] is False)
    check("_is_stop 取最后一条 VERDICT", _is_stop("VERDICT: CONTINUE\nVERDICT: DEADLOCK")[1] == "DEADLOCK")

    # ── card-worker 核心:_parse_spec + run_card(v1)──
    sp = _parse_spec({"body": '{"question":"做不做X?","panel":["architect","security"],"rounds":3}'})
    check("_parse_spec 解析 JSON body",
          sp["question"] == "做不做X?" and sp["panel"] == ["architect", "security"] and sp["rounds"] == 3)
    sp2 = _parse_spec({"body": "纯文本议题", "title": "T"})
    check("_parse_spec 非 JSON 兜底(body 当议题 + 默认 panel/chair)",
          sp2["question"] == "纯文本议题" and sp2["panel"] == ["architect", "security"] and sp2["chair"] == "team-discuss")

    completed = {}

    class _FakeK:
        @staticmethod
        def get(c, board=None):
            return {"id": c, "title": "议事",
                    "body": '{"question":"做不做X?","panel":["proposer","skeptic"],"chair":"team-discuss","rounds":4}'}

        @staticmethod
        def complete(c, result, expected_run_id=None, board=None):
            completed.update(card=c, result=result, run_id=expected_run_id)
            return {"ok": True}

    memo_seen = {}
    r = run_card(_FakeK, "card-1", 77, "one-creator", invoke=stub,
                 on_memo=lambda out, spec: memo_seen.update(q=spec["question"], memo=out["memo"]))
    check("run_card → completed", r["status"] == "completed")
    check("run_card complete 带 memo + run-id(77),不写 board 结构",
          completed.get("card") == "card-1" and completed.get("run_id") == 77 and "共识" in completed.get("result", ""))
    check("run_card 触发 on_memo(reflux/notify 钩子)",
          memo_seen.get("q") == "做不做X?" and "建议" in memo_seen.get("memo", ""))

    class _StaleK(_FakeK):
        @staticmethod
        def complete(c, result, expected_run_id=None, board=None):
            return {"ok": False, "stale": True}

    r2 = run_card(_StaleK, "card-2", 9, None, invoke=stub, on_memo=lambda *a: None)
    check("run_card complete 被 run-id 守卫拒 → superseded(非错)", r2["status"] == "superseded")

    print()
    print(f"{'PASS' if not fails else 'FAIL'} — {n[0]} 项,{len(fails)} 失败")
    return 0 if not fails else 1


def main(argv):
    ap = argparse.ArgumentParser(description="oc-discuss v0 — 多 profile 团队讨论(ADR 0032/0033)")
    ap.add_argument("--question", help="议题")
    ap.add_argument("--panel", nargs="+", default=["architect", "security"],
                    help="与会 profile 列表(默认现有 roster 角色 architect security=设计 vs 风险)")
    ap.add_argument("--chair", default="team-discuss",
                    help="主持人 profile(默认 team-discuss = 专职 council-chair,/team discuss 面对齐)")
    ap.add_argument("--rounds", type=int, default=4, help="最大轮数(硬上限)")
    ap.add_argument("--mode", default="state_machine", choices=["state_machine", "round_robin"])
    ap.add_argument("--no-check", action="store_true", help="不每轮判终止(省调用,跑满 rounds)")
    ap.add_argument("--card-worker", action="store_true",
                    help="handoff worker 模式:从 HERMES_KANBAN_* env 读议事卡跑完回写 result(bridge 调,v1)")
    ap.add_argument("--selftest", action="store_true", help="离线 dry-run 自测,不调 hermes")
    a = ap.parse_args(argv)

    if a.selftest:
        return _selftest()
    if a.card_worker:
        return _card_worker()
    if not a.question:
        ap.error("需要 --question(panel/chair 有默认值;或用 --selftest)")
    out = discuss(a.question, a.panel, chair=a.chair, rounds=a.rounds,
                  mode=a.mode, check_each_round=not a.no_check)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

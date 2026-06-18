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
  ① 只产 memo,不写 board 结构(单写者不破);④ 记忆模型(2026-06-19 定 a 案,ADR 0032):
  CLI 无 skip-memory flag → 各轮以 skip_memory=False 跑,各 profile 记自己看到/说的那部分、
  主持人(chief-consultant)累积全局议事史 —— 视为无害且有用(角色按视角积累经验,主持人记得
  主持过的会),接受 background_review 据此造 skill;最终 memo 仍经 learn_deposit 回流项目记忆(v1)。

跑在 agent 容器(有 hermes bin);经 native cron --no-agent --script,或座舱 /team discuss(team_discuss)触发。

用法:
  oc-discuss.py --question "..." [--panel architect security] [--chair chief-consultant] [--rounds 4] [--mode state_machine]
  oc-discuss.py --selftest        # 离线 dry-run 验循环逻辑(本沙箱 / CI 可跑,不调 hermes)

默认 panel/chair = 现有 roster 角色(无需新建 profile;ADR 0032 第 7 条:MVP 复用 chief-consultant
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
    "③ 你不替任何与会者发言。请用 2-3 句框定本场要解决的核心问题与评判标准,然后宣布开始。"
)
_PANELIST = (
    "【讨论 · 轮到你发言 · 你的身份:{role}】议题:\n{question}\n\n"
    "目前为止的讨论:\n{transcript}\n\n"
    "请以 **{role}** 的立场,就议题给出你这一轮的发言:针对前面的论点表态(同意/反驳/补充),"
    "给出理由与证据,必要时提出你认为最该被质疑的假设。控制在 150 字内,只说你的观点,不要复述别人。"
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
    chair: str = "chief-consultant",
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


# ── 离线 selftest(dry-run,不调 hermes;本沙箱 / CI 可跑)─────────────────────────
def _selftest() -> int:
    fails = []

    def check(name, ok):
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

    out = discuss("要不要做 X?", ["proposer", "skeptic"], chair="chief-consultant",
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

    print()
    print(f"{'PASS' if not fails else 'FAIL'} — {7 + 1} 项,{len(fails)} 失败")
    return 0 if not fails else 1


def main(argv):
    ap = argparse.ArgumentParser(description="oc-discuss v0 — 多 profile 团队讨论(ADR 0032/0033)")
    ap.add_argument("--question", help="议题")
    ap.add_argument("--panel", nargs="+", default=["architect", "security"],
                    help="与会 profile 列表(默认现有 roster 角色 architect security=设计 vs 风险)")
    ap.add_argument("--chair", default="chief-consultant",
                    help="主持人 profile(默认复用现有 chief-consultant,ADR 0032 第 7 条 MVP)")
    ap.add_argument("--rounds", type=int, default=4, help="最大轮数(硬上限)")
    ap.add_argument("--mode", default="state_machine", choices=["state_machine", "round_robin"])
    ap.add_argument("--no-check", action="store_true", help="不每轮判终止(省调用,跑满 rounds)")
    ap.add_argument("--selftest", action="store_true", help="离线 dry-run 自测,不调 hermes")
    a = ap.parse_args(argv)

    if a.selftest:
        return _selftest()
    if not a.question:
        ap.error("需要 --question(panel/chair 有默认值;或用 --selftest)")
    out = discuss(a.question, a.panel, chair=a.chair, rounds=a.rounds,
                  mode=a.mode, check_each_round=not a.no_check)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

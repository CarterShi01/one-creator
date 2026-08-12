#!/usr/bin/env python3
"""oc-discuss.py: the v0 team-discussion/council mechanism.

Lets multiple real profiles speak in turn on one topic; a driver script
(the glue) holds the shared transcript and feeds it to the next speaker
each round. A chair profile judges termination each round, and once
converged, synthesizes a discussion memo: consensus, disagreement, and
recommendations.

Underlying principle, "borrow an identity, carry the transcript
yourself": the native provider has no bus for profiles talking to each
other — profiles only ever hand off one-directionally through a board,
a graph, not a loop. Discussion is a loop, not a graph, so this inverts
the model: each round, the driver borrows one profile's identity to
speak once. The profile itself is stateless — the transcript gets fed
back in fresh every round — and all of the conversation's actual state
lives in the driver. So a profile is an identity, who is speaking; the
loop is a protocol, how turns rotate and when it stops, and that
protocol belongs to the driver, borrowing two ideas from an external
multi-agent framework: speaker selection and termination conditions.

Why this goes through the public CLI instead of importing an internal
agent class directly: the public chat-query invocation is more stable
than constructing that internal class directly, and the CLI already
fully resolves a profile's own configuration — soul, memory, skills,
model — sparing this from a fragile keyword-argument hack used
elsewhere.

Reconciled against five standing rules:
Rule 1: discussion only produces a memo, never dispatches work or
writes board structure (the single-writer rule stays intact). The
mechanism is meeting discipline, a framing convention, not a capability
gate: a debater keeps full capability the whole time (can run a small
experiment, verify a claim) but by discipline never starts real
engineering work or dispatches a card; a real dispatch happens only
once a plan is settled, through the commit path plus the founder's own
gate — mirroring how a real meeting works: do the minimum supporting
work during the meeting, do the real work once a plan is decided.
Rule 4, the memory model: the CLI has no skip-memory flag, so every
round runs with memory enabled — each profile remembers its own slice
of what it saw and said, and the chair accumulates the full discussion
history across rounds. This is treated as harmless and useful (a role
accumulates experience from its own perspective; a chair remembers the
meetings it has chaired), feeding a later background-review pass that
can turn it into a skill; the final memo still flows back into project
memory through the normal learning-deposit path.

Runs inside an agent container with the provider binary available. The
trigger surface is the "convene" facet of the asking command; a
dispatch function calls discuss() synchronously to get the memo back —
no discussion card is created anymore, and it no longer goes through a
dispatcher or bridge. This file can also be run directly as a CLI.

Usage:
  oc-discuss.py --question "..." [--panel architect security] [--chair team-discuss] [--rounds 4] [--mode state_machine]
  oc-discuss.py --selftest        # an offline dry run verifying loop logic; runs in this sandbox or CI, calls no provider

Default panel/chair come from roster roles: chair uses a dedicated
council-chair profile as the moderator, with architect and security as
two opposing perspectives — design versus risk. Panel members must be
already-materialized profiles; the CLI itself resolves each profile, so
the driver doesn't need to set a home-directory environment variable.

"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

# framing language for the chair and debaters (prompt-ware)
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
    """Renders a list of (role, text) pairs into a readable transcript."""
    return "\n\n".join(f"[{role}]: {text}" for role, text in transcript)


def _invoke_profile(role: str, prompt: str, *, max_turns: int = 3, timeout: int = 300) -> str:
    """Speaks once, borrowing role's identity, through the public CLI,
    capturing stdout.

    The invocation places the profile flag before the chat subcommand,
    matching the dispatcher's own native call shape; a one-shot query
    flag runs it once; a quiet flag switches to programmatic mode, so
    stdout carries only the final response with banner, spinner, and
    tool-preview output stripped, and session information routed to
    stderr instead. The CLI resolves that profile's own soul, memory,
    skills, and model itself.
    """
    cmd = ["hermes", "-p", role, "chat", "-q", prompt, "--quiet", "--max-turns", str(max_turns)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env={**os.environ})
    if r.returncode != 0:
        raise RuntimeError(f"hermes -p {role} chat 失败 rc={r.returncode}: {(r.stderr or '')[:300]}")
    return (r.stdout or "").strip()


def _select_speaker(mode: str, panel: list[str], rnd: int) -> str:
    """Speaker selection, an idea borrowed from an external multi-agent
    framework's own group-chat manager.

    Both v0 deterministic modes collapse to "rotate through the panel":
    a state-machine mode alternates between two roles when the panel is
    exactly a proposer and a skeptic, the minimal form of a state
    machine; a round-robin mode rotates through the panel in order the
    same way. A later version adds an auto mode, where the chair model
    reads the transcript and picks the next speaker itself.
    """
    return panel[(rnd - 1) % len(panel)]


def _is_stop(verdict_text: str) -> tuple[bool, str]:
    """Parses the chair's termination verdict, an idea borrowed from an
external multi-agent framework's own termination condition."""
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
    """The discussion loop driver. invoke defaults to calling the CLI; a dry
    run or test injects a stub instead.

    Produces only a memo plus a transcript — never writes any board
    structure, the standing single-writer line.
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


# card-worker mode: removed
#
# the old path: an entry point created a discussion card, a patched
# dispatcher routed it through a handoff skill to a bridge, the bridge
# recognized the discuss skill and started this script in card-worker
# mode, which read the card, ran the discussion, and completed it.
#
# once discussion became a synchronous call, no card was created
# anymore, and this path had no producer left. Verified before removal:
# across 139 kanban repositories, 61 discuss cards total, zero non-
# terminal — nothing was left orphaned.
#
# three helper functions removed alongside it existed only to read
# parameters off a card and write the memo back onto it — the
# synchronous path takes discuss()'s return value directly, never
# touching a card, so none of them are needed anymore. discuss() itself
# didn't change by a single line — the loop lost nothing, only the card
# around it disappeared


# offline selftest: a dry run, calling no provider; runs in this
# sandbox or CI
def _selftest() -> int:
    fails = []
    n = [0]

    def check(name, ok):
        n[0] += 1
        print(("✅" if ok else "❌") + " " + name)
        if not ok:
            fails.append(name)

    # a stub invoker: the chair judges consensus after round two,
    # verifying early stopping, transcript accumulation, and memo output
    calls = {"n": 0}

    def stub(role, prompt):
        calls["n"] += 1
        if "判终止" in prompt:
            # continue on the first round, consensus afterward — verifies early stopping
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

    # parsing the stop check
    check("_is_stop 认 CONSENSUS", _is_stop("foo\nVERDICT: CONSENSUS")[0] is True)
    check("_is_stop 认 CONTINUE 不停", _is_stop("VERDICT: CONTINUE")[0] is False)
    check("_is_stop 取最后一条 VERDICT", _is_stop("VERDICT: CONTINUE\nVERDICT: DEADLOCK")[1] == "DEADLOCK")

    # four assertions covering card-worker mode were removed along with it
    # they tested the two helper functions reading parameters off a card
    # and writing the memo back onto it. Once discussion became
    # synchronous and stopped touching a card, those functions were
    # removed, and the assertions went with them — this isn't a coverage
    # gap: the synchronous path's equivalent coverage lives on discuss()
    # itself, in the assertions above covering round limits, termination
    # judgment, and never writing board structure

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
    # note: card-worker mode was removed once discussion became
    # synchronous — discussion no longer creates a card, so there's
    # nothing left to read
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

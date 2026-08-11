#!/usr/bin/env python3
"""selftest_platform — per-L2-platform onboarding conformance (Phase 4).

判一个平台"能不能当 OC 的手 + 加它有没有污染 L2 核心",对 hands.yaml 里每个引擎查:
  1. ★红线:brain-mcp 意图层【无 if-platform 分支】(不按平台身份改行为)——加平台不准污染 L2 核心。
    2. MCP 总闸(l2-platforms §6):persona 意图面由各领域集合无漏项、无幽灵项地组成。
  3. 可投影:hands.yaml 有该平台 projection.content(rules/skill/mcp 原生位)。
  4. 物化路径:声明 ambient.supported=true 的平台必须有 adapter(bridge/<platform>/apply.sh)且语法通过;
     无 adapter = MCP-only 降级(允许,不阻塞接入——命令/hook 是延后的机会性 UX)。

无网、可离线(brain 不必在跑)。可选 live 探测留给 selftest_layering #8(已做 wire 注册==surface)。
Run:  python3 brain-mcp/selftest_platform.py [platform...]   # 缺省=hands.yaml 全部引擎
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)   # restructure: selftests 住 brain-mcp/tests/ → 源码/引导在 brain-mcp/
REPO = os.path.dirname(BRAIN)   # → repo 根(brain-mcp 上一级)
BRIDGE = os.path.join(REPO, "team", "materialize", "compile")
ENGINES_F = os.path.join(REPO, "team", "core", "hands.yaml")   # ADR 0055:hands.yaml 迁 core/
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402  (restructure: brain-mcp 全子目录入 sys.path)
import persona as P  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _load(p):
    import yaml
    return (yaml.safe_load(open(p, encoding="utf-8")) or {}) if os.path.isfile(p) else {}


# ── 1. 红线:意图层无 if-platform 分支 ────────────────────────────────────────────
# 默认参数值(by="claude-code")是 passthrough 标签,允许;禁的是【按平台身份分支改行为】:
# == / != / in (…) 对平台名字面的比较。intent 工具对调用它的是哪只手必须无感。
# restructure: 意图体已分 intent/{serve,control,cockpit};team_api 拆成 team_read+dispatch。按 basename 子树解析。
_INTENT_FILES = ["work_api.py", "team_read.py", "dispatch.py", "team_draft_api.py", "learn_api.py", "recall_api.py",
                 "cockpit_api.py", "server.py"]


def _find_in_subtree(base):
    for root, _dirs, files in os.walk(BRAIN):
        if "tests" in root.split(os.sep):
            continue
        if base in files:
            return os.path.join(root, base)
    return None


_BRANCH = re.compile(r"""(==|!=)\s*["'](cc|codex|claude-code)["']|"""
                     r"""\bin\s*\(\s*["'](cc|codex|claude-code)["']""")
violations = []
for f in _INTENT_FILES:
    _p = _find_in_subtree(f)
    src = open(_p, encoding="utf-8").read() if _p else ""
    for i, line in enumerate(src.splitlines(), 1):
        if _BRANCH.search(line):
            violations.append(f"{f}:{i}")
check("★红线:brain-mcp 意图层无 if-platform 分支(L2 核心平台无关)",
      not violations, ("违规:" + ", ".join(violations)) if violations else "intent 层零平台分支")

# ── 2. MCP 总闸:意图控制面由领域集合构造,不重复钉一个会漂移的魔法数字 ────────────────
expected_intents = (P.WORK_INTENTS | P.LEARN_INTENTS | P.RECALL_INTENTS | P.READ_TEAM
              | P.PLAN_INTENTS | P.TEAM_INTENTS | P.TEAM_DRAFTS | P.WORKITEM_INTENTS
              | P.CONTEXT | P.PROJECT_INTENT_INTENTS | P.DESK)
check("MCP 总闸:INTENTS == 各领域意图集合并集",
    P.INTENTS == expected_intents,
    f"actual={len(P.INTENTS)} expected={len(expected_intents)}")
# 2026-08-07(storage-convergence M1c):非意图集 +`MEMORY_SPACE`。
# 与前三组同性质、判据同样是"判过的例外":手侧无状态之后,这五件是产物回中心的唯一通道
# (docs/design/memory-plane.md §6)。
# ⚠️ **这条断言一共有三份拷贝**,改一处必须三处一起改,否则一边绿一边红:
#      `selftest_persona.py` 的 ⓐ · `selftest_layering.py` · 本文件。
#    (原注释写的是"两处",漏了 layering —— 2026-08-11 ADR 0111 那次正是被这个漏字绊到:
#     前两处改了、这处没改,而当时的回归脚本又靠 grep 文本判红,把它藏了一轮。)
# 2026-08-11(ADR 0111):非意图集 +`CONSULT`(profile_ask)——同性质的"判过的例外"。
check("MCP 总闸:hand surface well-defined;非意图部分恰好是作废/留痕 + HITL 回复/解阻 + `/brain` 问脑 + 中心 Memory + approval_prepare + architecture/infra 路标 + 咨询",
      P.surface_for("hand") == P.HAND_SURFACE
      and (P.HAND_SURFACE - P.INTENTS) == (set(P.UNDO_INTENTS) | set(P.HAND_HITL_INTENTS)
                                           | set(P.BRAIN_ASK_INTENTS) | set(P.MEMORY_SPACE)
                                           | set(P.APPROVAL) | set(P.ARCHITECTURE)
                                           | set(P.INFRA)
                                           | set(P.CONSULT)),
      str(sorted(P.HAND_SURFACE - P.INTENTS)))
check("MCP 总闸:orchestrator surface ⊇ hand(座舱含手面)",
      P.surface_for("orchestrator") == P.COCKPIT_SURFACE and P.HAND_SURFACE <= P.COCKPIT_SURFACE,
      str(len(P.COCKPIT_SURFACE)))

# ── 3+4. 逐引擎 conformance ──────────────────────────────────────────────────────
engines = _load(ENGINES_F).get("hands", {}) or {}
targets = [a for a in sys.argv[1:] if not a.startswith("-")] or sorted(engines)
for eng in targets:
    cfg = engines.get(eng) or {}
    proj = cfg.get("projection") or {}
    content = proj.get("content") or {}
    # 3a. 描述符脊柱(§4.5 脊柱化):profile×project 两轴落点 + 内容/自动化/后端标志齐 = 加平台只填这一块。
    landing = proj.get("landing") or {}
    project_axis = landing.get("project") or {}
    ambient = proj.get("ambient") or {}
    spine_miss = []
    if not landing.get("profile"):
        spine_miss.append("landing.profile")
    if not (isinstance(project_axis, dict) and project_axis.get("repo") and project_axis.get("global")):
        spine_miss.append("landing.project.{repo,global}")
    if "supported" not in ambient or not ambient.get("mechanism"):
        spine_miss.append("ambient.{supported,mechanism}")
    if proj.get("projector") not in ("ruler", "self"):
        spine_miss.append("projector∈{ruler,self}")
    if not proj.get("adapter"):
        spine_miss.append("adapter")
    check(f"[{eng}] 描述符脊柱齐(profile×project 两轴 + ambient + projector + adapter)",
          not spine_miss, ("缺:" + ", ".join(spine_miss)) if spine_miss else "spine complete")
    # 3b. 可投影:projection.content 有 rules/skill/mcp 原生位
    ok_content = all(content.get(k) and content.get(k) != "?" for k in ("skills_dir", "rules_file", "mcp"))
    check(f"[{eng}] 可投影:hands.yaml projection.content 齐(rules/skill/mcp 原生位)",
          ok_content, str(content) if not ok_content else f"rules={content.get('rules_file')}")
    # 4. 物化路径:adapter 存在性 vs ambient 声明。引擎键(claude-code)→ 派发器简名(cc)经 projection.adapter。
    adir = proj.get("adapter") or eng
    adapter = os.path.join(BRIDGE, adir, "apply.sh")
    has_adapter = os.path.isfile(adapter)
    ambient_supported = bool((proj.get("ambient") or {}).get("supported"))
    _backend = proj.get("projector") or "self"
    if has_adapter:
        synt = subprocess.run(["bash", "-n", adapter], capture_output=True, text=True)
        check(f"[{eng}] 物化 adapter bridge/{adir}/apply.sh 语法通过", synt.returncode == 0, synt.stderr[-160:])
    elif _backend == "self":
        # self 后端(如 hermes)自投影(gen-profiles/install-team),ambient 是引擎原生(cron/dispatcher),
        # 不经 bridge/<adapter>/apply.sh →"ambient.supported 必须有 bridge adapter"对 self 不适用。
        check(f"[{eng}] self 后端 → 自投影(gen-profiles 等)+ 原生 ambient,无需 bridge adapter", True,
              "self 引擎自物化;ambient 是引擎本身提供(非 OC 经 apply.sh 物化)")
    elif ambient_supported:
        check(f"[{eng}] 声明 ambient.supported(非 self 后端)却缺 adapter(bridge/{adir}/apply.sh)", False,
              "ruler/外部后端声明支持 ambient 就必须有物化器")
    else:
        check(f"[{eng}] 无 adapter = MCP-only 降级(允许;命令/hook 延后)", True,
              "经 MCP 即可当手;命令/hook 为机会性 UX")

_ok, _n = sum(results), len(results)
print(f"\n== {_ok}/{_n} checks passed ==")
if _ok != _n:
    sys.exit(1)
print("✅ 平台 onboarding conformance:红线守住 + MCP 总闸 well-defined + 各引擎可投影/物化路径自洽。")

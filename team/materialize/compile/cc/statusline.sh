#!/usr/bin/env bash
# statusline.sh — L3【人】的通道(docs/design/hand-oc-contact-surface.md §2/§4)。
#
# 给人看的东西不进 agent 的 context —— 这条是渐进式暴露重设计里唯一投在这个通道的信息:
# 【项目】一行 + 漂移告警 + 待你 YES 的卡数。CC 按 settings.json 里 statusLine.refreshInterval
# 定期调用本脚本(stdin 喂会话 JSON),**成本对 agent 恒为 0 字**——这正是它存在的意义。
#
# 纯本地读,不发 MCP 网络请求(refreshInterval 通常几秒一次,不能背网络往返):
#   · 漂移 = 本地 git rev-parse 比对 harness-version 戳(同 session-start.sh 的判据,但脱离
#     gate-B——之前挂在 gate-B 后面,board 无活卡/brain 不可达时"信号和噪音一起被关掉",
#     这条正是审视中"装 23 要 2 交集 0"没被及早发现的原因)。
#   · 待 YES 卡数 = 读 board-feedback.sh 已经在维护的 `.oc/board-seen.json` 缓存(它按 60s
#     节流做真正的 MCP 轮询;本脚本只读它写下的结果,不重复查询)。
set -uo pipefail

command -v python3 >/dev/null 2>&1 || { echo ""; exit 0; }

INPUT="$(cat 2>/dev/null || true)"
LIBDIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks/lib"

python3 - "$LIBDIR" "$INPUT" <<'PY' 2>/dev/null
import json, os, subprocess, sys

libdir, raw_input = sys.argv[1], sys.argv[2]
sys.path.insert(0, libdir)

# 1) cwd:CC 的 statusLine 输入 JSON 里给(.workspace.current_dir 或 .cwd);读不到就用进程 cwd。
cwd = os.getcwd()
try:
    ev = json.loads(raw_input) if raw_input else {}
    cwd = (ev.get("workspace") or {}).get("current_dir") or ev.get("cwd") or cwd
except Exception:
    pass

try:
    import oc_project
except Exception:
    print("")
    raise SystemExit(0)

slug = oc_project.oc_slug(cwd)
if not slug:
    print("")   # 非 OC 项目 → 空(不污染原生 CC 的状态栏)
    raise SystemExit(0)

bits = [f"OC {slug}"]

# 2) 漂移(纯本地 git,不联网):harness-version 戳的 sha vs 该仓库当前 HEAD。
# CLAUDE_CONFIG_DIR 是 CC 运行期实际给的配置目录 env(同 session-start.sh 的判据);
# OC_CC_HOME 是 apply.sh 物化时才用的覆盖变量,运行期不应该看它 —— 之前这里抄错了变量名,
# 导致 drift 永远读不到真实戳(生产 CLAUDE_CONFIG_DIR 未设时两者恰好都落回 ~/.claude 才不露馅)。
stamp_path = os.path.join(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"), "oc", "harness-version")
try:
    stamp = json.load(open(stamp_path, encoding="utf-8"))
    repo, sha = stamp.get("repo", ""), stamp.get("sha", "")
    if repo and sha:
        o = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"],
                            capture_output=True, text=True, timeout=3)
        head = o.stdout.strip() if o.returncode == 0 else ""
        if head and head != sha:
            bits.append(f"⚠️物化漂移({sha[:7]}→{head[:7]})")
except Exception:
    pass

# 3) 待 YES 卡数:只读 board-feedback.sh 已维护的缓存,不重复查询 brain-mcp。
ocdir = oc_project.oc_dir(slug, cwd)
seen_path = (os.path.join(ocdir, "board-seen.json") if ocdir
             else os.path.expanduser(f"~/.oc-board-seen-{slug}.json"))
try:
    state = json.load(open(seen_path, encoding="utf-8"))
    n = len(state.get("blocked") or [])
    if n:
        bits.append(f"{n}待YES")
except Exception:
    pass

print(" · ".join(bits))
PY

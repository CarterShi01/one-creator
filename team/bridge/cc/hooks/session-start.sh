#!/usr/bin/env bash
# SessionStart hook — 开 CC 自动 surface 我的队列 + 待审硬门(OC work-mode, ADR 0013 pull 模型),
# 并做跨机声明漂移自检(本机物化的声明 SHA vs 仓库当前 HEAD)。
#
# 注:board 经 brain-mcp(MCP,模型侧)读,shell hook 不直接拿数据;故本 hook 用 additionalContext
# 注入一条指令,让 CC 一开场就自己去 my_work + 列待审硬门。这是"零命令看全局"的实现。
#
# projector(team/scripts/project.sh cc --apply)装到 ~/.claude/hooks/ 并接进 settings。
set -euo pipefail

# OC 上下文门(P1,gate:oc-project):cwd(或祖先目录)有 .oc-project marker = 这是 OC 项目 → 激活;
# 否则静默退出 → 在非 OC 目录里 plain `claude` 体验和原生 CC 完全一样,不必先走 oc-cc.sh。
# OC_SESSION=1 仍作显式覆盖(向后兼容 oc-cc.sh 启动的会话)。
_oc_ctx() {
  [ "${OC_SESSION:-}" = "1" ] && return 0
  local d="${PWD:-$(pwd)}"
  while [ -n "$d" ] && [ "$d" != "/" ]; do
    [ -f "$d/.oc-project" ] && return 0
    d="$(dirname "$d")"
  done
  return 1
}
_oc_ctx || exit 0

# 漂移自检(跨机,ADR 0013):读 --apply 写的版本戳,比对仓库 HEAD(纯本地,不联网)。
# 落后 = 你 pull 了新声明却没重跑 --apply → 角色/工具可能过时。便宜检查,只读 git。
DRIFT=""
STAMP="$HOME/.oc-harness-version"
if command -v python3 >/dev/null 2>&1 && [ -f "$STAMP" ]; then
  DRIFT="$(python3 - "$STAMP" <<'PY' 2>/dev/null || true
import json, subprocess, sys
try:
    s = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    sys.exit(0)
repo, sha = s.get("repo", ""), s.get("sha", "")
if not (repo and sha):
    sys.exit(0)
try:
    o = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"],
                       capture_output=True, text=True, timeout=5)
    head = o.stdout.strip() if o.returncode == 0 else ""
except Exception:
    head = ""
if head and head != sha:
    print(f"⚠️ OC 声明已变(物化于 {sha[:7]},仓库现 {head[:7]}):先 git pull 再 "
          "bash team/scripts/project.sh cc --apply 重新物化,免得角色/工具过时。")
PY
)"
fi

CTX="OC 项目:本会话开始先调 brain-mcp awaiting_hand 看派给我、等我处理的卡(bridge 已代持它们、带 run_id),并列『待我 YES 的硬门(blocked)』,一句话报给我;不要自动执行硬门卡。然后等我说 /work 或具体指示。"
if [ -n "$DRIFT" ]; then CTX="$DRIFT $CTX"; fi

# additionalContext 必须是合法 JSON → 用 python 安全序列化(避免引号/换行/中文炸 JSON);无 python 则回退静态。
OUT="$(python3 - "$CTX" <<'PY' 2>/dev/null
import json, sys
print(json.dumps({"hookSpecificOutput": {
    "hookEventName": "SessionStart", "additionalContext": sys.argv[1]}}, ensure_ascii=False))
PY
)"
if [ -z "$OUT" ]; then
  OUT='{ "hookSpecificOutput": { "hookEventName": "SessionStart", "additionalContext": "OC 项目:开场先 awaiting_hand 列等我处理的卡 + 待审硬门,报我;不自动执行硬门卡;等我 /work。" } }'
fi
printf '%s\n' "$OUT"

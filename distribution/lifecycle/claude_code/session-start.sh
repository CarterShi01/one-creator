#!/usr/bin/env bash
# SessionStart hook — 渐进式暴露(2026-08-07,docs/design/5-surfaces/progressive-disclosure.md):
# 只报【项目】身份这一项有用 delta。release 漂移由 `oc doctor` 对
# InstalledState 与 Distribution manifest 判断；runtime hook 不读取源码仓库。
# 本文件由 Distribution 打进 Claude Code plugin，并经 hooks.json 原生注册。
set -euo pipefail
SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_POLICY_ROOT="$SCRIPT_ROOT/../policy"

# 在场上报,**放在下面那道 gate 之前**:gate 在「板上没有活卡」时静默退出,而最该被
# 看见的恰恰是那类会话 —— 人正在探索、还没有卡。放到 gate 之后就永远观测不到它们。
#
# 三条纪律,缺一条都会让观测反过来伤到被观测的工作:后台跑、吞掉全部输出、永不改变
# 本 hook 的退出码。探针自己也保证失败静默,这里是第二道。
_OC_PROBE="${OC_ACTIVITY_HOME:-$HOME/.oc/activity}/__main__.py"
if [ -f "$_OC_PROBE" ] && command -v python3 >/dev/null 2>&1; then
  (python3 "$_OC_PROBE" beat --cwd "$PWD" >/dev/null 2>&1 &) || true
fi

# gate-B(#1):board 有活卡(todo/ready/running/blocked)才激活,否则静默(= 原生 CC);
# 空队列天然闭嘴。slug→查 brain-mcp 的 helper 由 projector 装到 hooks/lib/oc-gate.py。OC_SESSION=1 显式覆盖。
_OC_GATE="$SCRIPT_ROOT/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi

CTX=""

# 面身份注入 —— 已删(2026-08-07,渐进式暴露重设计 P0):ADR 0091(accepted, 2026-08-05)
# 已退役 hand/orchestrator 双面(persona 32 面闭集塌成一份工具清单),这条注入的是已死模型的
# 能力分级信息。见 docs/design/5-surfaces/progressive-disclosure.md §2 与 docs/adr/0091-*.md。

# 项目身份注入(ADR 0069 落地阶段 ④ 接线)——「我在哪个项目、它是什么」。
# `<cwd>/.oc/project` 是 `oc join` 写入的最小、权威本地身份；可选的
# `<cwd>/.oc/project.json` 只补充标题/归类等可弃元数据。新接入项目不能因为尚未
# 拉到元数据缓存就丢掉 slug，否则 agent 会把系统名误判成当前项目名。
# 支持 SessionStart hook 的 Hand 都从本地锚读取项目身份，不必把会话态写进
# repo 内规则文件随 git travel；事件协议和安装位置由各自的 target adapter 翻译。
# 元数据缓存缺失 = 仍注入锚中的 slug；绝不阻断会话。
PROJ="$(python3 - "$SCRIPT_ROOT/lib" "$SOURCE_POLICY_ROOT" <<'PY' 2>/dev/null
import os, sys
for path in sys.argv[1:]:
    if os.path.isdir(path):
        sys.path.insert(0, path)
try:
    import project_context
except Exception:
    raise SystemExit(0)
print(project_context.render())
PY
)"
if [ -n "$PROJ" ]; then CTX="$PROJ $CTX"; fi

# 渐进式暴露:没有项目身份可读就不注入；不喂排队祈使句。
[ -z "$CTX" ] && exit 0

# additionalContext 必须是合法 JSON → 用 python 安全序列化(避免引号/换行/中文炸 JSON);无 python 则回退静态。
OUT="$(python3 - "$CTX" <<'PY' 2>/dev/null
import json, sys
print(json.dumps({"hookSpecificOutput": {
    "hookEventName": "SessionStart", "additionalContext": sys.argv[1]}}, ensure_ascii=False))
PY
)"
[ -n "$OUT" ] && printf '%s\n' "$OUT"

#!/usr/bin/env bash
# SessionStart hook — 渐进式暴露(2026-08-07,docs/design/hand-oc-contact-surface.md):
# 只报【项目】身份这一项有用 delta。release 漂移由 `oc doctor` 对
# InstalledState 与 Distribution manifest 判断；runtime hook 不读取源码仓库。
# 本文件由 Distribution 打进 Claude Code plugin，并经 hooks.json 原生注册。
set -euo pipefail
SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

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
# 能力分级信息。见 docs/design/hand-oc-contact-surface.md §2 与 docs/adr/0091-*.md。

# 项目身份注入(ADR 0069 落地阶段 ④ 接线)——「我在哪个项目、它是什么」。
# `<cwd>/.oc/project` 是 `oc join` 写入的最小、权威本地身份；可选的
# `<cwd>/.oc/project.json` 只补充标题/归类等可弃元数据。新接入项目不能因为尚未
# 拉到元数据缓存就丢掉 slug，否则 agent 会把系统名误判成当前项目名。
# CC 有 hook(hands.yaml ambient.supported=true)→ 走 native 策略:项目身份从这里读,
# **不必**把它写进 repo 内 CLAUDE.md 随 git travel。无 hook 的手(codex)才走 rules_file 降级。
# 元数据缓存缺失 = 仍注入锚中的 slug；绝不阻断会话。
PROJ="$(python3 - "$SCRIPT_ROOT/lib" <<'PY' 2>/dev/null
import json, os, sys
sys.path.insert(0, sys.argv[1])
try:
    import oc_project                      # 与 oc-gate/squad_gate 同一份判据(DRY)
except Exception:
    raise SystemExit(0)
# oc_dir 仅当 cwd 的锚 == slug 才给目录 —— 防 OC_PROJECT env 覆盖时读到别的项目的缓存。
slug = oc_project.oc_slug()
d = oc_project.oc_dir(slug)
if not d or not slug:
    raise SystemExit(0)
try:
    p = json.load(open(os.path.join(d, "project.json"), encoding="utf-8"))
except Exception:
    p = {}
if not isinstance(p, dict):
    p = {}
slug = p.get("slug") or slug
meta = [f"归类 {p['category']}"] if p.get("category") else []
if p.get("division"):
    meta.append(f"职能 {p['division']}")
if p.get("exposure"):
    meta.append(f"出境 {p['exposure']}")
desc = " ".join(str(p.get("description") or "").split())
inside = f"`{slug}`" + (f";{' · '.join(meta)}" if meta else "")
print(f"【项目】{p.get('title') or slug}({inside})"
      + (f" {desc}" if desc else ""))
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

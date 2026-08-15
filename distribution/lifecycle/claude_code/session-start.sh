#!/usr/bin/env bash
# SessionStart hook — 渐进式暴露(2026-08-07,docs/design/hand-oc-contact-surface.md):
# 只报两样有 delta 的东西——【项目】身份一行 + 跨机声明漂移自检(本机物化的声明 SHA vs 仓库当前
# HEAD)。看队列、领卡是 `/next`/`/do` 的事(pull,command 里查),本 hook 不再推(不注入祈使句)。
#
# projector(team/materialize/compile/dispatch.sh cc --apply)装到 ~/.claude/hooks/ 并接进 settings。
set -euo pipefail

# gate-B(#1):board 有活卡(todo/ready/running/blocked)才激活,否则静默(= 原生 CC);
# 空队列天然闭嘴。slug→查 brain-mcp 的 helper 由 projector 装到 hooks/lib/oc-gate.py。OC_SESSION=1 显式覆盖。
_OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi

# 漂移自检(跨机,ADR 0013):读 --apply 写的版本戳,比对仓库 HEAD(纯本地,不联网)。
# 落后 = 你 pull 了新声明却没重跑 --apply → 角色/工具可能过时。便宜检查,只读 git。
DRIFT=""
# 手全局戳 = CC 配置目录下 oc/harness-version(= apply.sh 的 OC_CC_HOME/oc/ 写处)。
# 用 CC 规范配置目录解析 ${CLAUDE_CONFIG_DIR:-$HOME/.claude}:测试(=OC_CC_HOME)与生产(=~/.claude)都对齐;
# 修旧版读 $HOME 根 `.oc-harness-version`、而 apply 写 OC_CC_HOME 的路径不一致 bug。
STAMP="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/oc/harness-version"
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
          "bash team/materialize/compile/dispatch.sh cc --apply 重新物化,免得角色/工具过时。")
PY
)"
fi

CTX=""
if [ -n "$DRIFT" ]; then CTX="$DRIFT"; fi

# 面身份注入 —— 已删(2026-08-07,渐进式暴露重设计 P0):ADR 0091(accepted, 2026-08-05)
# 已退役 hand/orchestrator 双面(persona 32 面闭集塌成一份工具清单),这条注入的是已死模型的
# 能力分级信息。见 docs/design/hand-oc-contact-surface.md §2 与 docs/adr/0091-*.md。

# 项目身份注入(ADR 0069 落地阶段 ④ 接线)——「我在哪个项目、它是什么」。
# 源 = `<cwd>/.oc/project.json`,由 project/materialize/compile/apply.py 从声明层
# (project/core/<slug>.yaml)物化下来的**可弃缓存**(ADR 0041 已把 `.oc/` 定为此用途)。
# CC 有 hook(hands.yaml ambient.supported=true)→ 走 native 策略:项目身份从这里读,
# **不必**把它写进 repo 内 CLAUDE.md 随 git travel。无 hook 的手(codex)才走 rules_file 降级。
# 缓存缺失 = 该项目还没物化到本手 → 静默跳过,绝不阻断(物化是按需的)。
PROJ="$(python3 - "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks/lib" <<'PY' 2>/dev/null
import json, os, sys
sys.path.insert(0, sys.argv[1])
try:
    import oc_project                      # 与 oc-gate/squad_gate 同一份判据(DRY)
except Exception:
    raise SystemExit(0)
# oc_dir 仅当 cwd 的锚 == slug 才给目录 —— 防 OC_PROJECT env 覆盖时读到别的项目的缓存。
d = oc_project.oc_dir(oc_project.oc_slug())
if not d:
    raise SystemExit(0)
try:
    p = json.load(open(os.path.join(d, "project.json"), encoding="utf-8"))
except Exception:
    raise SystemExit(0)
slug = p.get("slug") or ""
if not slug:
    raise SystemExit(0)
meta = [f"归类 {p['category']}"] if p.get("category") else []
if p.get("division"):
    meta.append(f"职能 {p['division']}")
meta.append(f"出境 {p.get('exposure') or 'private'}")
desc = " ".join(str(p.get("description") or "").split())
print(f"【项目】{p.get('title') or slug}(`{slug}`;{' · '.join(meta)})"
      + (f" {desc}" if desc else ""))
PY
)"
if [ -n "$PROJ" ]; then CTX="$PROJ $CTX"; fi

# 渐进式暴露(2026-08-07):没有 delta(无漂移、无项目身份可读)就不注入 —— 常驻只留【项目】
# 一行 + 漂移告警,不再喂"先调 work_next…等我说 /next"这类祈使句(拼进用户发言、模型分不出人话)。
[ -z "$CTX" ] && exit 0

# additionalContext 必须是合法 JSON → 用 python 安全序列化(避免引号/换行/中文炸 JSON);无 python 则回退静态。
OUT="$(python3 - "$CTX" <<'PY' 2>/dev/null
import json, sys
print(json.dumps({"hookSpecificOutput": {
    "hookEventName": "SessionStart", "additionalContext": sys.argv[1]}}, ensure_ascii=False))
PY
)"
[ -n "$OUT" ] && printf '%s\n' "$OUT"

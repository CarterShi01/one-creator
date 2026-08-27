#!/usr/bin/env bash
# wipe.sh — 把一只手上的 OC 痕迹抹干净,模拟「第一次用」(S0 前置;所有场景测试的公共起点)。
#
# **本脚本不再自己认哪些文件是 OC 的。** 它是 `oc leave` 的薄壳:
#   ① v2 装机 → distribution/apply/uninstall.py 读装机账本(owned_files + 声明的 runtime_paths)
#   ② v1 残留 → distribution/apply/claude_code_v1_migration.py 按 v1 stamp 退役(带备份可回滚)
#   ③ 残留断言 → 两趟之后再按签名扫一遍;**扫到就红**,不再顺手删
#
# 为什么这么改:原版靠【硬编码清单】+【内容签名】四层启发式认领,而认领方式与安装方式不同源,
# 清单必然随安装面演进而腐烂(2026-08-08 就因此漏删过 23 个 agents / 4 个命令 / 整个 Codex 侧)。
# 账本是同源的那一份 —— 装的时候写下什么,卸的时候就摘什么。启发式降级成**断言**:
# 它的价值是「发现账本还有盲区」,不是「替账本把活干了」。扫到未认领残留 = 声明缺一条,
# 该去补 distribution/targets/<target>.yaml 的 uninstall.runtime_paths,而不是在这里加名字。
#
# 只动【手侧物化产物】,绝不碰:用户凭证(~/.claude.json 登录态、$CODEX_HOME/auth.json)、
# 用户自己的命令/agents/hook/skill/memory/rules、项目代码、脑侧数据。
#
# 用法:
#   wipe.sh --dry-run                看会删什么(默认)
#   wipe.sh --yes                    真删(手侧)
#   wipe.sh --yes --project <dir>    顺带清某项目目录的 .oc/ 与 rules 受管块
#   wipe.sh --yes --keep-codex       只卸 CC 侧,不动 Codex
# env:OC_CC_HOME(默认 ~/.claude)· CODEX_HOME(默认 ~/.codex)· OC_RUNNER_HOME(默认 ~/.oc)
set -euo pipefail

CC="${OC_CC_HOME:-$HOME/.claude}"
CODEX="${CODEX_HOME:-$HOME/.codex}"
RUNNER="${OC_RUNNER_HOME:-$HOME/.oc}"
DRY=1; PROJ=""; KEEP_CODEX=0
while [ $# -gt 0 ]; do case "$1" in
  --yes) DRY=0; shift;;
  --dry-run) DRY=1; shift;;
  --project) PROJ="${2:?--project 需要目录}"; shift 2;;
  --keep-codex) KEEP_CODEX=1; shift;;
  *) echo "unknown arg $1" >&2; exit 64;;
esac; done

SELF="$(readlink -f "$0" 2>/dev/null || echo "$0")"
REPO="$(cd "$(dirname "$SELF")/../../.." 2>/dev/null && pwd)"
DIST="$REPO/distribution"

echo "== wipe(手侧 OC 痕迹)$([ $DRY = 1 ] && echo '[dry-run]') =="

# ── 真删的沙箱护栏(原样保留:E2E 的真删必须被显式临时根包住)────────────────────
if [ $DRY = 0 ] && [ "${OC_E2E_ALLOW_REAL_WIPE:-0}" != 1 ]; then
  [ "${OC_E2E_ISOLATED_HOME:-0}" = 1 ] || {
    echo "wipe: REFUSED: --yes requires OC_E2E_ISOLATED_HOME=1 (or explicit OC_E2E_ALLOW_REAL_WIPE=1)" >&2
    exit 3
  }
  [ -n "${OC_E2E_SANDBOX_ROOT:-}" ] || { echo "wipe: REFUSED: OC_E2E_SANDBOX_ROOT is required" >&2; exit 3; }
  SANDBOX_ROOT="$OC_E2E_SANDBOX_ROOT" CC="$CC" CODEX="$CODEX" RUNNER="$RUNNER" \
    PROJ="$PROJ" WIPE_HOME="$HOME" python3 - <<'PY'
import os, sys
root = os.path.realpath(os.environ["SANDBOX_ROOT"])
paths = [(k, os.environ[k]) for k in ("CC", "CODEX", "RUNNER", "WIPE_HOME")]
if os.environ.get("PROJ"):
    paths.append(("PROJ", os.environ["PROJ"]))
for name, raw in paths:
    path = os.path.realpath(raw)
    try:
        inside = os.path.commonpath([root, path]) == root
    except ValueError:
        inside = False
    if not inside or (name != "WIPE_HOME" and path == root):
        print(f"wipe: REFUSED: target escapes sandbox: {raw} -> {path}", file=sys.stderr)
        raise SystemExit(3)
PY
fi

# ── ① v2 装机:每个 target 一本账,卸载器只认账 ─────────────────────────────────
leave_target() { # target hand_home install_root rules_name
  local target="$1" hand_home="$2" root="$3" rules="$4"
  local state="$RUNNER/installations/$target/user.json"
  local remover="$RUNNER/installations/$target/uninstall.py"
  [ -f "$state" ] || { echo "  · $target:无装机账本(没装过或已卸)"; return 0; }
  [ -f "$remover" ] || remover="$DIST/apply/uninstall.py"
  [ -f "$remover" ] || { echo "  ✗ $target:找不到卸载器" >&2; return 1; }
  local args=(--state "$state" --install-root "$root" --hand-home "$hand_home" --runner-home "$RUNNER")
  [ -n "$PROJ" ] && args+=(--project "$PROJ" --rules-file "$PROJ/$rules")
  [ $DRY = 0 ] && args+=(--yes)
  python3 "$remover" "${args[@]}"
}

leave_target claude-code "$CC" \
  "${OC_CC_PLUGIN_ROOT:-$CC/skills/one-creator}" CLAUDE.md
[ "$KEEP_CODEX" = 0 ] && leave_target codex "$CODEX" \
  "${OC_CODEX_MARKETPLACE_ROOT:-$RUNNER/marketplaces/one-creator}" AGENTS.md

# ── ② v1 残留:退役 pre-Distribution projector 铺的东西(同样带备份、可回滚)──────
if [ -f "$CC/oc/harness-version" ] && [ -f "$DIST/apply/claude_code_v1_migration.py" ]; then
  if [ $DRY = 1 ]; then
    echo "  · v1 stamp 在场 → 会按 claude_code_v1_migration 退役 commands/agents/hooks + settings 接线"
  else
    state="$RUNNER/installations/claude-code/user.json"; mkdir -p "$(dirname "$state")"
    python3 "$DIST/apply/claude_code_v1_migration.py" --config-root "$CC" --state "$state" --phase prepare >/dev/null
    python3 "$DIST/apply/claude_code_v1_migration.py" --config-root "$CC" --state "$state" --phase commit >/dev/null
    echo "  · v1 残留已退役(备份在 $(dirname "$state")/v1-backup-*)"
  fi
fi

# ── ③ 残留断言:签名扫一遍。**只报不删** —— 扫到即声明有盲区,该补 target 描述符 ───
# 只在真删后扫:dry-run 时上面列出的东西都还在,扫出来只会和计划自相矛盾。
if [ $DRY = 1 ]; then echo; echo "→ 真删加 --yes"; exit 0; fi
UNCLAIMED="$(CC="$CC" CODEX="$CODEX" RUNNER="$RUNNER" PROJ="$PROJ" python3 - <<'PY'
import os, re, sys
CC, CODEX, RUNNER, PROJ = (os.environ[k] for k in ("CC", "CODEX", "RUNNER", "PROJ"))
SIG = re.compile(r"你是 OC 的「.+?」角色")
found = []


def sig_files(directory):
    if not os.path.isdir(directory):
        return
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if not os.path.isfile(path) or not name.endswith((".md", ".toml")):
            continue
        try:
            if SIG.search(open(path, encoding="utf-8", errors="ignore").read(4000)):
                found.append((path, "OC 角色正文签名"))
        except OSError:
            pass


for lane in ("agents", "agents-library", "commands"):
    sig_files(os.path.join(CC, lane))
sig_files(os.path.join(CODEX, "agents"))
for path, why in ((os.path.join(CC, ".oc-squad"), "squad 缓存"),
                  (os.path.join(CC, "oc"), "版本戳/statusline"),
                  (os.path.join(CC, "hooks", "lib"), "hook helper 库"),
                  (os.path.join(CODEX, "oc-commands"), "Codex 命令 spec 副本"),
                  (os.path.join(RUNNER, "runner"), "runner"),
                  (os.path.join(PROJ, ".oc") if PROJ else "", "项目锚")):
    if path and os.path.lexists(path):
        found.append((path, why))
for path in sorted(os.listdir(os.path.join(CC, "hooks"))) if os.path.isdir(os.path.join(CC, "hooks")) else []:
    if path.startswith("oc-") and path.endswith(".sh"):
        found.append((os.path.join(CC, "hooks", path), "v1 hook"))
for path, why in found:
    print(f"{path}\t{why}")
PY
)"

if [ -n "$UNCLAIMED" ]; then
  echo
  echo "  ⚠ 卸载后仍有 OC 痕迹 —— 说明某条 runtime_paths 声明缺失(补 distribution/targets/<target>.yaml):"
  printf '%s\n' "$UNCLAIMED" | while IFS="$(printf '\t')" read -r p why; do echo "      $p    # $why"; done
  echo "  ✗ wipe 未达成「第一次用」状态" >&2
  exit 1
fi
echo "  ✓ 手侧无 OC 残留"

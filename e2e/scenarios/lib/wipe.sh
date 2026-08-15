#!/usr/bin/env bash
# wipe.sh — 把一只手上的 OC 痕迹抹干净,模拟「第一次用」(S0 前置;所有场景测试的公共起点)。
#
# 同时是缺失动词 **`oc leave`/`oc uninstall` 的原型**(产品缺口,Mode B 测试 2026-07-09 发现):
# 用户装得上(curl|sh + join)就该卸得掉;此脚本验证过的语义将来应收编进 oc 客户端。
#
# 只动【手侧物化产物】,绝不碰:用户凭证(~/.claude.json 的登录态、$CODEX_HOME/auth.json)、
# 用户自己的命令/agents/hook/skill/memory/rules、项目代码、脑侧数据(板/registry 归档属脑侧操作)。
#
# ── 识别策略(2026-08-08 重写)───────────────────────────────────────────────────
# 原版靠【硬编码文件名清单】+【apply.sh 根本不写的 `OC generated` 标记】识别,实测漏删:
# 23 个 agents 一个都删不掉、ask/do/next/result 四个命令留在原地、Codex 侧完全没动、
# ~/.oc/ runner 不知道。根因是**识别方式与安装方式不同源**,清单必然随 apply.sh 演进而腐烂。
# 现在改成四层降级,越靠前越权威:
#   ① 装机清单  $CC/oc/harness-version 的 agents[](cc/apply.sh 写的)—— 无 repo 也能用
#   ② repo 派生 emit.commands_for_hand("claude-code") / roster —— 与 apply.sh 同源,不会过期
#   ③ 内容签名  `你是 OC 的「<name>」角色`(两侧 apply.sh 生成的正文都带)+ OC 独有目录
#   ④ 退役名单  track/reflux/work/team —— 清老装机残留(与 cc/apply.sh 的 prune 段一致)
# 三条安全底线:只删能被上面任一层认领的路径;目录只在**空了**才 rmdir;symlink 只删链接本身。
#
# 用法:
#   wipe.sh --dry-run          看会删什么(默认)
#   wipe.sh --yes              真删(手侧)
#   wipe.sh --yes --project <dir>   顺带清某项目目录的 .oc/(锚+缓存)
#   wipe.sh --yes --keep-codex      只卸 CC 侧,不动 Codex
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

# repo 定位(层 ②;经 readlink 解真实位置 → softlink 调用也能找到 team/)。无 repo 时留空,降级到 ①③④。
SELF="$(readlink -f "$0" 2>/dev/null || echo "$0")"
TEAM_DIR="$(cd "$(dirname "$SELF")/../../.." 2>/dev/null && pwd)/team"
[ -d "$TEAM_DIR" ] || TEAM_DIR=""

# ── 规划:python 一次算出目标清单(四层识别),打印给人看,--yes 时执行 ──────────────
PLAN="$(CC="$CC" CODEX="$CODEX" RUNNER="$RUNNER" TEAM_DIR="$TEAM_DIR" PROJ="$PROJ" \
        KEEP_CODEX="$KEEP_CODEX" python3 - <<'PY'
import json, os, re, sys

CC, CODEX, RUNNER = os.environ["CC"], os.environ["CODEX"], os.environ["RUNNER"]
TEAM_DIR, PROJ = os.environ["TEAM_DIR"], os.environ["PROJ"]
KEEP_CODEX = os.environ["KEEP_CODEX"] == "1"
targets, notes = [], []


def add(p, why):
    if p and os.path.lexists(p) and p not in [t[0] for t in targets]:
        targets.append((p, why))


# ── 层 ①:装机清单(cc/apply.sh 写的版本戳,含本次部署的 agents[])────────────────
roles, stamp = set(), os.path.join(CC, "oc", "harness-version")
if os.path.isfile(stamp):
    try:
        roles |= set(json.load(open(stamp, encoding="utf-8")).get("agents") or [])
        notes.append(f"清单 harness-version:{len(roles)} 个角色")
    except Exception as e:
        notes.append(f"清单不可读({e.__class__.__name__}),降级到 repo/签名")

# ── 层 ②:repo 派生(与 apply.sh 同源:同一个 emit + 同一份 roster)────────────────
commands = set()
if TEAM_DIR:
    sys.path.insert(0, os.path.join(TEAM_DIR, "materialize", "compile"))
    sys.path.insert(0, os.path.join(TEAM_DIR, "materialize", "model"))
    try:
        import emit as _emit
        commands |= {f"{r['name']}.md" for r in _emit.commands_for_hand("claude-code")}
        notes.append(f"repo 派生命令:{len(commands)} 个")
    except Exception as e:
        notes.append(f"repo 命令派生失败({e.__class__.__name__}),降级到签名/退役名单")
    try:                                  # 真 roster(不是 roster.example.yaml —— 那只有 3 个示例角色)
        import yaml
        _rp = os.path.join(TEAM_DIR, "core", "roster.yaml")
        roles |= {r["name"] for r in (yaml.safe_load(open(_rp, encoding="utf-8")) or {}).get("roles", [])
                  if r.get("name")}
    except Exception:
        pass

# ── 层 ④:兜底名单 —— 退役名(与 cc/apply.sh prune 段一致,清老装机残留)+ 当前在册名。
# 后半截只在**无 repo**(手侧盒子跑 `oc uninstall`)时起作用:命令文件没有可靠内容签名,
# 层 ③ 认不出来。它会随 core/commands/ 演进而腐烂 —— 有 repo 时被层 ② 覆盖掉,所以只烂在
# 降级路径上。**根治要 cc/apply.sh 把 commands[]/hooks[] 一并写进 harness-version 装机清单**
# (像它已经写 agents[] 那样),那样无 repo 也权威。改装机器属部署面,须走 core preflight,故留待后续。
commands |= {"track.md", "reflux.md", "work.md", "team.md"}
if not TEAM_DIR:
    commands |= {"ask.md", "brain.md", "do.md", "learn.md", "next.md", "result.md"}
    notes.append("无 repo → 命令用兜底名单(可能滞后于 core/commands/;有 repo 时以派生为准)")

# ── CC 侧 ────────────────────────────────────────────────────────────────────
for c in sorted(commands):
    add(os.path.join(CC, "commands", c), "命令")

# agents:清单/roster 认领 + 层 ③ 内容签名兜底(apply.sh 生成的正文必有这句)。
SIG = re.compile(r"你是 OC 的「.+?」角色")
for d, why in ((os.path.join(CC, "agents"), "角色(可见位)"),
               (os.path.join(CC, "agents-library"), "角色(库)")):
    if not os.path.isdir(d):
        continue
    if os.path.basename(d) == "agents-library":
        add(d, "角色库(OC 独有目录,整删)")     # 原生 CC 无此目录 → 整个是 OC 的
        continue
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".md"):
            continue
        p = os.path.join(d, fn)
        if fn[:-3] in roles:
            add(p, why)
            continue
        try:                                    # 层 ③:清单缺失时靠正文签名认
            if SIG.search(open(p, encoding="utf-8", errors="ignore").read(4000)):
                add(p, why + "·签名认领")
        except Exception:
            pass

# hooks:apply.sh 装的是 oc-<name>.sh + lib/ 里的 helper;用户自己的 hook 不该叫 oc-*。
hd = os.path.join(CC, "hooks")
if os.path.isdir(hd):
    for fn in sorted(os.listdir(hd)):
        if fn.startswith("oc-") and fn.endswith(".sh"):
            add(os.path.join(hd, fn), "hook")
    add(os.path.join(hd, "lib"), "hook helper 库(OC 独有,整删)")

add(os.path.join(CC, ".oc-squad"), "squad 缓存")
add(os.path.join(CC, "oc"), "版本戳/statusline")
add(os.path.join(os.environ["HOME"], ".local", "bin", "oc"), "oc 客户端")

# ── Codex 侧(原版只打印提示不动手 → 补上)───────────────────────────────────────
if not KEEP_CODEX:
    # AGENTS.md 只在**确认是 apply.sh 生成的**时候删;用户手写的同名文件必须留。
    am = os.path.join(CODEX, "AGENTS.md")
    if os.path.isfile(am):
        head = open(am, encoding="utf-8", errors="ignore").read(400)
        if "OC work-mode" in head or "codex/apply.sh" in head:
            add(am, "Codex work-mode 指令(生成物)")
        else:
            notes.append(f"跳过 {am}:非 apply.sh 生成(无生成头)→ 判为用户自有")
    add(os.path.join(CODEX, "oc-commands"), "Codex 命令 spec 副本(OC 独有目录)")
    ad = os.path.join(CODEX, "agents")
    if os.path.isdir(ad):
        for fn in sorted(os.listdir(ad)):
            p = os.path.join(ad, fn)
            if not fn.endswith(".toml"):
                continue
            try:
                body = open(p, encoding="utf-8", errors="ignore").read(4000)
            except Exception:
                continue
            if fn[:-5] in roles or SIG.search(body):
                add(p, "Codex subagent")

# ── runner(ADR 0094;hand-neutral,两侧 apply.sh 都会铺)─────────────────────────
# ~/.oc/work 是指向 workspace 的 symlink:rm 只摘链接,不跟进去删目标(下面统一用 lexists+不 follow)。
add(os.path.join(RUNNER, "runner"), "oc run runner")
add(os.path.join(RUNNER, "runner.yaml"), "runner 配置")
add(os.path.join(RUNNER, "runlogs"), "runner 日志")
add(os.path.join(RUNNER, "work"), "work 软链(只摘链接,不动目标)")

if PROJ:
    add(os.path.join(PROJ, ".oc"), "项目锚/缓存")

json.dump({"targets": targets, "notes": notes}, sys.stdout, ensure_ascii=False)
PY
)"

echo "== wipe(手侧 OC 痕迹)$([ $DRY = 1 ] && echo '[dry-run]') =="
python3 - "$PLAN" <<'PY'
import json, sys
p = json.loads(sys.argv[1])
for n in p["notes"]:
    print(f"  · {n}")
if p["notes"]:
    print()
for t, why in p["targets"]:
    print(f"  rm -rf {t}    # {why}")
if not p["targets"]:
    print("  (无文件目标)")
PY

echo "  claude mcp remove brain-mcp(用户级注册)"
[ "$KEEP_CODEX" = 0 ] && echo "  codex mcp remove brain-mcp(写回 config.toml,不动 auth.json 登录态)"
echo "  settings.json:摘掉 OC hook 接线 + 指向 oc/statusline.sh 的 statusLine(其余键原样保留)"

if [ $DRY = 1 ]; then echo "→ 真删加 --yes"; exit 0; fi

# ── 执行 ─────────────────────────────────────────────────────────────────────
# E2E 的真删必须被一个显式临时根包住。只有人工明确设置
# OC_E2E_ALLOW_REAL_WIPE=1 才能卸载真实用户环境；自动化永远不走该逃生口。
if [ "${OC_E2E_ALLOW_REAL_WIPE:-0}" != 1 ]; then
  [ "${OC_E2E_ISOLATED_HOME:-0}" = 1 ] || {
    echo "wipe: REFUSED: --yes requires OC_E2E_ISOLATED_HOME=1 (or explicit OC_E2E_ALLOW_REAL_WIPE=1)" >&2
    exit 3
  }
  [ -n "${OC_E2E_SANDBOX_ROOT:-}" ] || {
    echo "wipe: REFUSED: OC_E2E_SANDBOX_ROOT is required" >&2
    exit 3
  }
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

python3 - "$PLAN" <<'PY'
import json, os, shutil, sys
for t, _ in json.loads(sys.argv[1])["targets"]:
    if os.path.islink(t) or os.path.isfile(t):
        os.remove(t)                      # symlink:只摘链接,目标不受影响
    elif os.path.isdir(t):
        shutil.rmtree(t)
PY

# 目录只在**空了**才收(用户自己的命令/agents 还在就原样留着)
for d in "$CC/commands" "$CC/agents" "$CC/hooks" "$CODEX/agents" "$RUNNER"; do
  rmdir "$d" 2>/dev/null || true
done

# settings.json:摘 OC 接线(hook 命令路径含 /hooks/oc- · statusLine 指向 oc/)。
# 原版认为"残段无害",但 statusLine 指向已删脚本会每帧报错,hook 残条也会刷错误 → 必须清。
CC="$CC" python3 - <<'PY'
import json, os
p = os.path.join(os.environ["CC"], "settings.json")
if os.path.isfile(p):
    try:
        cfg = json.load(open(p, encoding="utf-8"))
    except Exception:
        raise SystemExit(0)                       # 坏 JSON 不碰,交给人
    hooks = cfg.get("hooks") or {}
    for ev in list(hooks):
        kept = []
        for grp in hooks[ev] or []:
            inner = [h for h in (grp.get("hooks") or [])
                     if "/hooks/oc-" not in (h.get("command") or "")]
            if inner:
                kept.append({**grp, "hooks": inner})
        if kept:
            hooks[ev] = kept
        else:
            del hooks[ev]
    if hooks:
        cfg["hooks"] = hooks
    else:
        cfg.pop("hooks", None)
    sl = cfg.get("statusLine") or {}
    if "/oc/statusline" in (sl.get("command") or ""):
        cfg.pop("statusLine", None)
    json.dump(cfg, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(p, "a", encoding="utf-8").write("\n")
PY

command -v claude >/dev/null 2>&1 && claude mcp remove brain-mcp >/dev/null 2>&1 || true
[ "$KEEP_CODEX" = 0 ] && command -v codex >/dev/null 2>&1 \
  && codex mcp remove brain-mcp >/dev/null 2>&1 || true

echo "✅ 手侧已抹净(登录态/用户自有文件未动)。重新接入 = curl <脑>/oc | sh → 项目里 oc join"

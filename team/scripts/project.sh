#!/usr/bin/env bash
# team/scripts/project.sh — ADR 0007 projector(③物化层)
#
# 从 team/tools.yaml(① 声明真相源)派生某执行器的 tool 注册命令。
# 一次声明、处处派生:CC / Codex / 大脑各取自己 targets 命中的端点,物理表征永不手写。
#
# 用法:  team/scripts/project.sh <cc|codex|brain>
#   生成(generate)模式:打印该执行器应跑的注册命令。复制去跑,或将来加 --apply 真执行。
# 真相源 = team/tools.yaml;${OC_WIN_TS_IP} 等部署值从环境取,未设则原样保留供你填。
set -euo pipefail
TEAM_DIR="$(cd "$(dirname "$0")/.." && pwd)"
EXEC="${1:?用法: project.sh <cc|codex|brain> [--apply]}"
MODE="${2:-generate}"

# ── cc --apply:物化 CC work-mode 进 ~/.claude(ADR 0013 §八)──────────────────────
# 生成 agents/<role>.md(tools 从 tool-policy 最小授权;边界写进 description)+ 装 /work + hooks
# + 合并 settings + 打印 brain-mcp 手面注册。目标目录可用 OC_CC_HOME 覆盖(默认 ~/.claude;测试用临时目录)。
if [ "$EXEC" = "cc" ] && [ "$MODE" = "--apply" ]; then
python3 - "$TEAM_DIR" <<'PY'
import json, os, re, shutil, sys
import yaml

team = sys.argv[1]
HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
HARNESS = os.path.join(team, "bridge", "cc")

roster = yaml.safe_load(open(os.path.join(team, "roster.yaml"), encoding="utf-8")) or {}
defaults = roster.get("defaults", {}) or {}
roles = roster.get("roles", []) or []
pol = yaml.safe_load(open(os.path.join(HARNESS, "tool-policy.yaml"), encoding="utf-8")) or {}
classes = pol.get("classes", {}) or {}
role_class = pol.get("roles", {}) or {}
default_class = pol.get("default", "read_only")

# 活动项目 slug(项目级 profile 用,ADR 0024 修订):OC_PROJECT 优先,否则按 cwd 解析。
# 复用 brain-mcp 的规范解析器(ADR 0004),不另造第三套(避免 slug 漂移)。
active_slug = (os.environ.get("OC_PROJECT") or "").strip()
if not active_slug:
    try:
        sys.path.insert(0, os.path.abspath(os.path.join(team, "..", "brain-mcp")))
        from project import slug_from_path  # type: ignore
        active_slug = slug_from_path(os.getcwd()) or ""
    except Exception:
        active_slug = ""

for sub in ("agents", "commands", "hooks"):
    os.makedirs(os.path.join(HOME, sub), exist_ok=True)

PREAMBLE = ("你是 OC 的「{role}」执行 subagent(ADR 0011/0013 收窄单元)。只做交给你的【这一张卡】:"
            "用你被授予的工具在卡的 scope 内完成,做完返回**简明结果**(做了什么 + 是否满足验收)给 driver。\n"
            "铁律:① 你**没有看板/brain-mcp 工具**——board I/O 归 driver,你不碰;② 若这张卡要做的动作命中 "
            "**7 类硬门**(merge/push 主干·删数据·花钱·对外发送·改凭证·民族语言法务·改运行栈上线)→ **不要做**,"
            "返回 `BLOCKED: <门>`,由 driver 交回创始人 YES;③ 发现需别的角色/跨项目的活 → 在结果里说明(suggest),"
            "**不自己建卡/改 board 结构**;④ 只在本卡 scope 内行动,不顺手碰别的。")

made = []
for r in roles:
    name = r.get("name")
    hand = r.get("hand", defaults.get("hand", "claude-code"))
    if not name or hand == "none":
        continue
    # 项目级 profile:只在所属项目部署;别的项目 / 无项目上下文 → 跳过(下方 prune 删残留)。
    proj = (r.get("project") or "").strip()
    if proj and proj != active_slug:
        continue
    cls = role_class.get(name, default_class)
    tools = classes.get(cls) or classes.get("read_only") or ["Read", "Grep", "Glob"]
    skills = r.get("skills", []) or []
    mcp = r.get("mcp", []) or []
    fm = ["---", f"name: {name}", f"description: {(r.get('description','') or '')[:200]}",
          f"tools: {', '.join(tools)}"]
    if skills:
        fm.append(f"skills: {', '.join(skills)}")
    if mcp:
        fm.append(f"mcpServers: {', '.join(mcp)}")
    # 不写 model:继承 driver 会话模型(flat Max ②);绝不写 tc-code(那是 Hermes ①)。
    fm.append("---")
    body = (PREAMBLE.format(role=name) + "\n\n"
            f"职责与边界:{r.get('description','') or ''}\n")   # 全原生:description 含 【交付物】/【不做】
    with open(os.path.join(HOME, "agents", f"{name}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(fm) + "\n\n" + body)
    made.append((name, cls, tools))

# prune:roster 里存在但本次未部署的角色(别的项目的项目级 profile / hand=none)→ 删其 agent 残留。
# 只动 roster 定义的角色名,绝不碰用户自有的 agents(真·收敛,与下面 hooks prune 同philosophy)。
_deployed = {n for n, _, _ in made}
for _r in roles:
    _nm = _r.get("name")
    if _nm and _nm not in _deployed:
        _ap = os.path.join(HOME, "agents", f"{_nm}.md")
        if os.path.exists(_ap):
            os.remove(_ap)

# 命令(#6 per-hand 物化):commands/*.md 是单一 spec 源;按 frontmatter `surfaces:` 决定物化到哪些手。
# cc --apply 只装声明含 "cc" 的(缺省=[cc])。**绝不物化进 Hermes**——动词在 Hermes 是原生(见 commands/README.md)。
# Phase 1:命令 spec 提层到 bridge/commands(平台中立,不再挂 cc/ 下;按 surfaces 投到各手)。
_cmddir = os.path.join(team, "bridge", "commands")
def _cmd_surfaces(_p):
    try:
        _m = re.match(r"^---\n(.*?)\n---", open(_p, encoding="utf-8").read(), re.S)
        if not _m:
            return []   # 无 frontmatter(如 README.md)→ 不是命令 spec,不物化
        _s = (yaml.safe_load(_m.group(1)) or {}).get("surfaces")
        return _s if isinstance(_s, list) and _s else ["cc"]
    except Exception:
        return []
for _f in sorted(os.listdir(_cmddir)):
    if _f.endswith(".md") and "cc" in _cmd_surfaces(os.path.join(_cmddir, _f)):
        shutil.copyfile(os.path.join(_cmddir, _f), os.path.join(HOME, "commands", _f))
# 退役命令:删 HOME/commands 里已不再 ship 的 OC 命令(#4 /track 并入 /team;reflux→learn 改名)。只删点名的。
for _dep in ("track.md", "reflux.md"):
    _dp = os.path.join(HOME, "commands", _dep)
    if os.path.isfile(_dp):
        os.remove(_dp)

# hooks(声明驱动:读 bridge/cc/hooks.yaml → 复制 oc-<name>.sh + 幂等合并 settings.json)。
# ★加 hook = hooks/ 放脚本 + hooks.yaml 加一条;不改本脚本(ADR 0007 ③物化,范式可扩展)。
hreg = yaml.safe_load(open(os.path.join(HARNESS, "hooks.yaml"), encoding="utf-8")) or {}
spath = os.path.join(HOME, "settings.json")
settings = {}
if os.path.exists(spath):
    try:
        settings = json.load(open(spath, encoding="utf-8"))
    except Exception:
        settings = {}
settings.setdefault("hooks", {})
# prune:先清掉本 projector 管的所有 oc-*.sh hook(任意 event),再按 registry 重加 → 真·收敛
# (含删除/改 event:删了的、从 Stop 改到 SessionStart 的旧条目都会被清,不残留)。非 oc-* 的 hook 不动。
_oc_prefix = os.path.join(HOME, "hooks", "oc-")
for _ev in list(settings.get("hooks", {}).keys()):
    settings["hooks"][_ev] = [e for e in settings["hooks"][_ev] if _oc_prefix not in json.dumps(e)]
installed_hooks = []
for h in (hreg.get("hooks") or []):
    if not h.get("enabled", True):
        continue
    if h.get("scope", "global") != "global":
        continue            # role/project scope:范式预留,projector 暂只物化 global(见 hooks.yaml)
    nm, event, fil = h.get("name"), h.get("event"), h.get("file")
    if not (nm and event and fil):
        continue
    dst = os.path.join(HOME, "hooks", f"oc-{nm}.sh")
    shutil.copyfile(os.path.join(HARNESS, "hooks", fil), dst)
    os.chmod(dst, 0o755)
    lst = settings["hooks"].setdefault(event, [])
    if not any(dst in json.dumps(e) for e in lst):   # 幂等去重 by command(重复 apply 不长)
        lst.append({"hooks": [{"type": "command", "command": dst}]})
    installed_hooks.append(f"oc-{nm}({event})")
json.dump(settings, open(spath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# hooks/lib/:hook 共享 helper(gate-B 的 oc-gate.py 等)→ HOME/hooks/lib/(加 helper=放文件,不改本脚本)。
_libsrc = os.path.join(HARNESS, "hooks", "lib")
if os.path.isdir(_libsrc):
    _libdst = os.path.join(HOME, "hooks", "lib")
    os.makedirs(_libdst, exist_ok=True)
    for _lf in sorted(os.listdir(_libsrc)):
        if _lf.endswith((".py", ".sh")):
            _d = os.path.join(_libdst, _lf)
            shutil.copyfile(os.path.join(_libsrc, _lf), _d)
            os.chmod(_d, 0o755)

# 版本戳(跨机防漂移,ADR 0013):记下本次物化用的声明 git SHA + 仓库路径 + brain 端点。
# session-start hook 比对本地仓库 HEAD,落后就提醒"先 pull + 重跑 --apply"。
import subprocess
ts = os.environ.get("OC_TS_IP", "<OC_TS_IP>")
def _sha(d):
    try:
        o = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=5)
        return o.stdout.strip() if o.returncode == 0 else ""
    except Exception:
        return ""
stamp = {"sha": _sha(team), "repo": os.path.abspath(os.path.join(team, "..")),
         "ts_ip": ts, "agents": [n for n, _, _ in made]}
with open(os.path.join(HOME, ".oc-harness-version"), "w", encoding="utf-8") as f:
    json.dump(stamp, f, ensure_ascii=False, indent=2)

print(f"# ADR 0013 projector cc --apply → {HOME}  (active project: {active_slug or '<none>'})")
print(f"# agents 生成 {len(made)} 个:" + ", ".join(f"{n}({c})" for n, c, _ in made))
print(f"# /work、hooks({', '.join(installed_hooks)})、settings.json hooks 已装/合并。")
print("# ⬇ brain-mcp 手面:下面自动幂等注册(用户级常驻 → plain claude 即可用 OC)。")
PY

# P1:幂等注册 brain-mcp(用户级常驻)→ 之后 plain `claude` 也自带 OC 工具,不必先走 oc-cc.sh。
# 端口默认 8932(founder 座舱);远程/打工手设 OC_BRAIN_PORT=8930(失明)。端点 IP 同 oc-cc.sh:
# 本机 127.0.0.1;漫游设 OC_TS_IP。(claude mcp 写 ~/.claude.json,可用 CLAUDE_CONFIG_DIR 隔离。)
_IP="${OC_TS_IP:-127.0.0.1}"; _PORT="${OC_BRAIN_PORT:-8932}"; _URL="http://${_IP}:${_PORT}/mcp"
if command -v claude >/dev/null 2>&1; then
  _CUR="$(claude mcp get brain-mcp 2>/dev/null | grep -oE 'https?://[^ ]+' | head -1 || true)"
  if [ "$_CUR" = "$_URL" ]; then
    echo "# ✓ brain-mcp 已注册 → ${_URL}(plain claude 即可用 OC)"
  else
    claude mcp remove brain-mcp >/dev/null 2>&1 || true
    if claude mcp add --scope user brain-mcp --transport http "${_URL}" >/dev/null 2>&1; then
      echo "# ✅ 已注册 brain-mcp(用户级)→ ${_URL}(plain claude 即可用 OC,无需 oc-cc.sh)"
    else
      echo "# ⚠️ brain-mcp 自动注册失败,手动:claude mcp add --scope user brain-mcp --transport http ${_URL}"
    fi
  fi
else
  echo "# ⚠️ 未找到 claude CLI,手动注册:claude mcp add --scope user brain-mcp --transport http ${_URL}"
fi
exit 0
fi

python3 - "$TEAM_DIR/tools.yaml" "$EXEC" <<'PY'
import os
import re
import sys
import yaml

path, ex = sys.argv[1], sys.argv[2]
if ex not in ("cc", "codex", "brain"):
    sys.exit(f"executor 必须是 cc|codex|brain,收到 {ex!r}")
d = yaml.safe_load(open(path, encoding="utf-8")) or {}
tools = d.get("tools") or {}


def wants(targets):
    targets = targets or []
    if ex in ("cc", "codex"):
        return ("any-mcp" in targets) or (ex in targets)
    return True   # brain 取全部


def sub(s):  # ${VAR} → env,未设留原样供填
    return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), m.group(0)), s or "")


print(f"# ADR 0007 projector → executor='{ex}'  (源:team/tools.yaml)")
n = 0
for name, h in tools.items():
    if not wants(h.get("targets")):
        continue
    n += 1
    tr, ep = h.get("transport"), sub(h.get("endpoint", ""))
    if tr == "cli":
        print(f"# {name}: CLI(非 MCP),本地装 '{ep}';见 {h.get('ref', 'docs')}")
    elif ex == "cc":
        flag = "--transport http" if tr == "http" else "--transport stdio --"
        print(f"claude mcp add --scope user {name} {flag} {ep}")
    elif ex == "codex":
        print(f"# codex MCP '{name}' ({tr}) {ep}   (Codex 配置格式见 engines.yaml codex.config)")
    else:  # brain
        print(f"# hermes-home/config.yaml mcp_servers.{name}: {{transport: {tr}, url: {ep}}}")
if n == 0:
    print("# (无 targets 命中此执行器的 tool)")
PY

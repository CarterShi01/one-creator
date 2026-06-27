#!/usr/bin/env bash
# team/bridge/cc/apply.sh — CC 平台 adapter(materialize_cc;ADR 0007 ③物化 / ADR 0013 §八)
#
# 由派发器 `team/bridge/project.sh cc --apply` 调用(TEAM_DIR 经 env 传入)。
# 物化 CC work-mode 进 ~/.claude:生成 agents/<role>.md(tools 从 tool-policy 最小授权;边界写进
# description)+ 装命令(按 surfaces)+ hooks + 合并 settings + 注册 brain-mcp 手面。
# 目标目录可用 OC_CC_HOME 覆盖(默认 ~/.claude;测试用临时目录)。
#
# ★ 加一个 L2 平台 = 加 bridge/<platform>/apply.sh(一个 adapter 文件,不碰本文件、不碰别的平台)。
set -euo pipefail
# TEAM_DIR:派发器传入;直接跑时从自身位置回推(render/cc/../../.. = team)。
SELF="$(readlink -f "$0" 2>/dev/null || echo "$0")"
TEAM_DIR="${TEAM_DIR:-$(cd "$(dirname "$SELF")/../../.." && pwd)}"

python3 - "$TEAM_DIR" <<'PY'
import json, os, re, shutil, sys
import yaml

team = sys.argv[1]
HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
HARNESS = os.path.join(team, "materialize", "render", "cc")

roster = yaml.safe_load(open(os.path.join(team, "core", "roster.yaml"), encoding="utf-8")) or {}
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

for sub in ("agents", "agents-library", "commands", "hooks"):
    os.makedirs(os.path.join(HOME, sub), exist_ok=True)

# ADR 0038/0039 物化模型(2026-06-22 定稿:全加载 + 运行期硬门):
#   全部角色 spec **同时**写【库 agents-library/】(= OC 角色权威清单,给 PreToolUse 门判定用)+
#   【可见位 agents/】(全加载,CC 启动时全进注册表 —— CC 不热重载,所以物理全装、不靠文件增删)。
#   运行期"用什么开什么"由 **PreToolUse 门 oc-squad-gate** 实现:每次 Agent 调用读【本项目 squad 缓存】,
#   非 squad 的 OC 角色 → permissionDecision:deny(内置 agent 放行)。选 B:squad 未配置 = 全拦 OC 角色。
#   → enable/disable 改 squad 缓存即【即时生效、零重启】(门每次调用 live 读);彻底绕开"CC 不热重载"。
LIBDIR = os.path.join(HOME, "agents-library")
ACTIVEDIR = os.path.join(HOME, "agents")

# 纯 spec preamble(ADR 0038):profile 文件 = 干净角色 spec,**无"卡"字样**。card 收窄壳
# (本卡 scope / 不碰 board / suggest-not-create)由 /work 在 spawn 时临场注入;7 硬门是手的全局规则
# (driver SOUL / CLAUDE.md),不在每个 profile 里兜。这样同一 spec 服务【本地委派】与【/work 跑卡】两途。
PREAMBLE = ("你是 OC 的「{role}」角色。在被委派的任务 scope 内,用你被授予的工具完成,"
            "返回简明结果(做了什么 + 是否满足验收)。职责与边界见下。")

# ADR 0034 v2:hand/project/skills/mcp/description 经 roster_resolver.role_view 派生(v2 结构 labels/descriptor/bind)。
sys.path.insert(0, os.path.join(team, "materialize", "resolve"))
import roster_resolver as rres

made = []
for r in roles:
    v = rres.role_view(r, roster)
    name = v["name"]
    hand = v["hand"]
    if not name or hand == "hermes":
        continue
    # 项目级 profile:只在所属项目部署;别的项目 / 无项目上下文 → 跳过(下方 prune 删残留)。
    proj = v["project"]
    if proj != "*" and proj != active_slug:
        continue
    cls = role_class.get(name, default_class)
    tools = classes.get(cls) or classes.get("read_only") or ["Read", "Grep", "Glob"]
    skills = v["skills"]
    mcp = v["mcp"]
    fm = ["---", f"name: {name}", f"description: {(v['description'] or '')[:200]}",
          f"tools: {', '.join(tools)}"]
    if skills:
        fm.append(f"skills: {', '.join(skills)}")
    if mcp:
        fm.append(f"mcpServers: {', '.join(mcp)}")
    # 不写 model:继承 driver 会话模型(flat Max ②);绝不写 tc-code(那是 Hermes ①)。
    fm.append("---")
    body = (PREAMBLE.format(role=name) + "\n\n"
            f"职责与边界:{v['description'] or ''}\n")   # 全原生:description 含 【交付物】/【不做】
    doc = "\n".join(fm) + "\n\n" + body
    # 全加载:同时写库(OC 角色权威清单,给门用)+ 可见位(CC 启动全进注册表)。运行期由 PreToolUse 门收窄。
    with open(os.path.join(LIBDIR, f"{name}.md"), "w", encoding="utf-8") as f:
        f.write(doc)
    with open(os.path.join(ACTIVEDIR, f"{name}.md"), "w", encoding="utf-8") as f:
        f.write(doc)
    made.append((name, cls, tools))

# prune:roster 里存在但本次未部署的角色(别的项目的项目级 profile / hand=none)→ 删其库 + 可见位残留。
# 只动 roster 定义的角色名,绝不碰用户自有的 agents(真·收敛)。
_deployed = {n for n, _, _ in made}
for _r in roles:
    _nm = _r.get("name")
    if _nm and _nm not in _deployed:
        for _d in (LIBDIR, ACTIVEDIR):
            _ap = os.path.join(_d, f"{_nm}.md")
            if os.path.exists(_ap):
                os.remove(_ap)

# 命令(#6 per-hand 物化):commands/*.md 是单一 spec 源;按 frontmatter `surfaces:` 决定物化到哪些手。
# cc --apply 只装声明含 "cc" 的(缺省=[cc])。**绝不物化进 Hermes**——动词在 Hermes 是原生(见 commands/README.md)。
# Phase 1:命令 spec 提层到 bridge/commands(平台中立,不再挂 cc/ 下;按 surfaces 投到各手)。
_cmddir = os.path.join(team, "materialize", "render", "commands")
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

# hooks(声明驱动:读平台中立 bridge/hooks.yaml → intent 映射成 CC 事件 → 复制 oc-<name>.sh + 幂等合并)。
# ★加 ambient 注入 = hooks/ 放脚本 + hooks.yaml 加一条;不改本 adapter(ADR 0007 ③物化,范式可扩展)。
# intent→CC 事件映射(Phase 3):平台中立意图点落到 CC 自家 hook 事件;别的平台 adapter 各自映射/降级。
INTENT_TO_CC_EVENT = {
    "session-start": "SessionStart",
    "periodic-nudge": "UserPromptSubmit",
    "post-turn": "PostToolUse",
    "pre-tool": "PreToolUse",
}
hreg = yaml.safe_load(open(os.path.join(team, "materialize", "render", "hooks.yaml"), encoding="utf-8")) or {}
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
        continue            # role/project scope:范式预留,adapter 暂只物化 global(见 hooks.yaml)
    nm, fil = h.get("name"), h.get("file")
    event = INTENT_TO_CC_EVENT.get(h.get("intent"))   # 平台中立 intent → CC 事件
    if not (nm and event and fil):
        continue
    dst = os.path.join(HOME, "hooks", f"oc-{nm}.sh")
    shutil.copyfile(os.path.join(HARNESS, "hooks", fil), dst)
    os.chmod(dst, 0o755)
    lst = settings["hooks"].setdefault(event, [])
    if not any(dst in json.dumps(e) for e in lst):   # 幂等去重 by command(重复 apply 不长)
        _entry = {"hooks": [{"type": "command", "command": dst}]}
        _matcher = h.get("matcher")                  # 选填:CC 工具名匹配(如 PreToolUse 只在 Agent|Task 触发,省全局开销)
        if _matcher:
            _entry["matcher"] = _matcher
        lst.append(_entry)
    installed_hooks.append(f"oc-{nm}({event})")
json.dump(settings, open(spath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# hooks/lib/:hook 共享 helper(gate-B 的 oc-gate.py 等)→ HOME/hooks/lib/(加 helper=放文件,不改本脚本)。
# 来源两处,都平铺进同一个 hooks/lib/(运行期 import 无需包路径):
#   ① CC 专属 adapter/helper:render/cc/hooks/lib/(squad_gate.py 等本平台件)
#   ② hand-neutral 内核:    render/_shared/(squad_policy.py 等 —— codex/L2 adapter 复用同一份,ADR 0050)
_libdst = os.path.join(HOME, "hooks", "lib")
os.makedirs(_libdst, exist_ok=True)
for _libsrc in (os.path.join(HARNESS, "hooks", "lib"),
                os.path.join(HARNESS, "..", "_shared")):
    if not os.path.isdir(_libsrc):
        continue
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
_ocdir = os.path.join(HOME, "oc")                 # 手全局戳/缓存收进 ~/.claude/oc/(= session-start 读处)
os.makedirs(_ocdir, exist_ok=True)
with open(os.path.join(_ocdir, "harness-version"), "w", encoding="utf-8") as f:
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

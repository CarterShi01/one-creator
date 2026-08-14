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
PYTHON_BIN="${PYTHON:-python3}"

"$PYTHON_BIN" - "$TEAM_DIR" <<'PY'
import json, os, shutil, sys
import yaml

team = sys.argv[1]
HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
HARNESS = os.path.join(team, "materialize", "compile", "cc")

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
# (本卡 scope / 不碰 board / suggest-not-create)由 /do 在 spawn 时临场注入;风险审批门已于 2026-07-28 整体拆除
# (driver SOUL / CLAUDE.md),不在每个 profile 里兜。这样同一 spec 服务【本地委派】与【/do 跑卡】两途。
PREAMBLE = ("你是 OC 的「{role}」角色。在被委派的任务 scope 内,用你被授予的工具完成,"
            "返回简明结果(做了什么 + 是否满足验收)。职责与边界见下。")

# ADR 0034 v2:hand/project/skills/mcp/description 经 roster_resolver.role_view 派生(v2 结构 labels/descriptor/bind)。
sys.path.insert(0, os.path.join(team, "materialize", "model"))
import roster_resolver as rres
import re as _re

# 渐进式暴露(2026-08-07,docs/design/hand-oc-contact-surface.md §4):OC 从不用自动委派
# (用户打 /do,/do 决定派谁)——description 字段唯一的消费者是 CC 的自动匹配,故常驻 frontmatter
# 只需一个短名,完整【交付物】/【不做】边界搬进正文(只在该 agent 被调用时读)+ /do 的角色目录(P2)。
# roster 角色可选 `short:` 字段覆盖派生结果(派生效果不佳时人工兜底)。
def _short_desc(desc, override=None):
    if override:
        return override.strip()[:14]
    s = (desc or "").strip()
    s = _re.split(r"【", s)[0]         # 砍掉【交付物】/【不做】
    s = _re.split(r"[:：]", s)[0]      # 取角色名/开头短语
    s = _re.split(r"[(（]", s)[0]      # 砍括号补语,避免半截截断
    return s.strip(" ;;")[:14] or (desc or "").strip()[:14]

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
    fm = ["---", f"name: {name}",
          f"description: {_short_desc(v['description'], r.get('short'))}",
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

# prune:roster 里存在但本次未部署的角色(别的项目的项目级 profile / 非 claude-code Hand)→ 删其库 + 可见位残留。
# 只动 roster 定义的角色名,绝不碰用户自有的 agents(真·收敛)。
_deployed = {n for n, _, _ in made}
for _r in roles:
    _nm = _r.get("name")
    if _nm and _nm not in _deployed:
        for _d in (LIBDIR, ACTIVEDIR):
            _ap = os.path.join(_d, f"{_nm}.md")
            if os.path.exists(_ap):
                os.remove(_ap)

# 命令(flat-artifact-kinds:command 一等 kind):清单从 render/emit.py hand-global 解析
# (capability catalog kind:command,hand ∈ {'*',claude-code}),策略从 hands.yaml capability-matrix
# (projection.emit.command);本体在 core/commands/<name>.md。不再 listdir + 读 frontmatter surfaces。
# **绝不物化进 Hermes**——动词在 Hermes 原生(matrix hermes.emit.command=skip;见 commands/README.md)。
sys.path.insert(0, os.path.join(team, "materialize", "compile"))
import emit as _emit
_cmddir = os.path.join(team, "core", "commands")
if _emit.emit_strategy("claude-code", "command") == "native":
    for _r in _emit.commands_for_hand("claude-code"):
        _src = os.path.join(_cmddir, f"{_r['name']}.md")
        if os.path.isfile(_src):
            shutil.copyfile(_src, os.path.join(HOME, "commands", f"{_r['name']}.md"))
# 退役命令:删 HOME/commands 里已不再 ship 的 OC 命令。只删点名的:
# /track 并入协作面;reflux→learn 改名。
for _dep in ("track.md", "reflux.md"):
    _dp = os.path.join(HOME, "commands", _dep)
    if os.path.isfile(_dp):
        os.remove(_dp)

# hooks(flat-artifact-kinds:hook 一等 kind):清单从 render/emit.py hand-global 解析
# (capability catalog kind:hook,hand ∈ {'*',claude-code},enabled != false),策略从 capability-matrix
# (projection.emit.hook=native)→ intent 映射成 CC 事件 → 复制 oc-<name>.sh + 幂等合并 settings.json。
# ★加 ambient 注入 = render/cc/hooks/ 放脚本 + capability catalog 加一条 kind:hook;不改本 adapter(范式可扩展)。
INTENT_TO_CC_EVENT = {
    "session-start": "SessionStart",
    "periodic-nudge": "UserPromptSubmit",
    "post-turn": "PostToolUse",
    "pre-tool": "PreToolUse",
}
_cc_hooks = _emit.hooks_for_hand("claude-code") if _emit.emit_strategy("claude-code", "hook") == "native" else []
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
_hooksdir = os.path.join(HOME, "hooks")
_oc_prefix = os.path.join(_hooksdir, "oc-")
for _ev in list(settings.get("hooks", {}).keys()):
    settings["hooks"][_ev] = [e for e in settings["hooks"][_ev] if _oc_prefix not in json.dumps(e)]
# prune 文件本身(2026-08-07 修):上面只清了 settings.json 里的条目,HOME/hooks/oc-*.sh 文件从未被
# 删过 —— 一个 hook 从 registry 退役后,文件在手上原地变孤儿(不再受 settings 驱动,但依然在磁盘上,
# 容易被误当"仍在生效"读)。按 registry 重装前,先把所有既存 oc-*.sh 清空,再按下面的循环只落
# registry 里点名的那些 → 真·收敛(与命令面第 121-141 行"退役命令"同一套纪律,只是 hook 这边此前漏了)。
if os.path.isdir(_hooksdir):
    for _f in os.listdir(_hooksdir):
        if _f.startswith("oc-") and _f.endswith(".sh"):
            os.remove(os.path.join(_hooksdir, _f))
installed_hooks = []
for h in _cc_hooks:         # emit.hooks_for_hand 已过滤 enabled + hand;此处只再滤 scope
    if h.get("scope", "global") != "global":
        continue            # role/project scope:范式预留,adapter 暂只物化 global(见 hands.yaml capability-matrix)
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

# statusLine(L3【人】通道,docs/design/hand-oc-contact-surface.md §2/§4):渐进式暴露的第三条通道
# ——给人看的东西不进 agent context,常驻成本恒为 0 字。特例写法同 runner(下方 ADR 0094 块):
# 单一件、不经 flat-artifact-kinds 的 command/hook 两个已注册 kind(statusLine 是 CC settings 的
# 独立字段,非 hook 事件),直接铺文件 + 写 settings 字段,不为它单开第三个 kind。
_slsrc = os.path.join(HARNESS, "statusline.sh")
if os.path.isfile(_slsrc):
    _sldst_dir = os.path.join(HOME, "oc")
    os.makedirs(_sldst_dir, exist_ok=True)
    _sldst = os.path.join(_sldst_dir, "statusline.sh")
    shutil.copyfile(_slsrc, _sldst)
    os.chmod(_sldst, 0o755)
    settings["statusLine"] = {"type": "command", "command": _sldst, "refreshInterval": 5}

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

# runner(ADR 0094):无条件铺 `oc run` 进 ~/.oc/runner/,`enabled: false` 只在配置不存在时写。
# 装是无条件的、开不是——两道合取的机器侧,不加勾选框、不多问一步。
sys.path.insert(0, os.path.join(team, "materialize", "compile"))
import _shared.runner_bootstrap as _runner_bootstrap
_runner = _runner_bootstrap.deploy(team)
if _runner:
    print(f"# runner 已铺 → {_runner['dst']}" +
          (f"(新写默认配置 {_runner['config_path']},enabled: false)" if _runner["wrote_config"] else "(配置已存在,未覆盖)"))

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
# ADR 0055:版本 = 制品内容哈希(bundle 路经 OC_HARNESS_VERSION 传入);有 repo 仍用 git SHA。
stamp = {"sha": os.environ.get("OC_HARNESS_VERSION") or _sha(team),
         "repo": os.path.abspath(os.path.join(team, "..")),
         "ts_ip": ts, "agents": [n for n, _, _ in made]}
_ocdir = os.path.join(HOME, "oc")                 # 手全局戳/缓存收进 ~/.claude/oc/(= session-start 读处)
os.makedirs(_ocdir, exist_ok=True)
with open(os.path.join(_ocdir, "harness-version"), "w", encoding="utf-8") as f:
    json.dump(stamp, f, ensure_ascii=False, indent=2)

print(f"# ADR 0013 projector cc --apply → {HOME}  (active project: {active_slug or '<none>'})")
print(f"# agents 生成 {len(made)} 个:" + ", ".join(f"{n}({c})" for n, c, _ in made))
print(f"# /do /next、hooks({', '.join(installed_hooks)})、settings.json hooks 已装/合并。")
print("# ⬇ brain-mcp 手面:下面自动幂等注册(用户级常驻 → plain claude 即可用 OC)。")
PY

# P1:幂等注册 brain-mcp(用户级常驻)→ 之后 plain `claude` 也自带 OC 工具,不必先走 oc-cc.sh。
# 端口默认 8932(founder 座舱);远程/打工手设 OC_BRAIN_PORT=8930(失明)。端点 IP 同 oc-cc.sh:
# 本机 127.0.0.1;漫游设 OC_TS_IP。(claude mcp 写 ~/.claude.json,可用 CLAUDE_CONFIG_DIR 隔离。)
if [ "${OC_SKIP_MCP_REGISTER:-0}" = "1" ]; then
  _URL="${OC_BRAIN:+${OC_BRAIN%/}/mcp}"
  _URL="${_URL:-http://${OC_TS_IP:-127.0.0.1}:${OC_BRAIN_PORT:-8932}/mcp}"
  echo "# ⚠️ 已按 OC_SKIP_MCP_REGISTER 跳过 CLI 注册；目标 brain-mcp → ${_URL}"
elif command -v claude >/dev/null 2>&1; then
  _CUR="$(claude mcp get brain-mcp 2>/dev/null | grep -oE 'https?://[^ ]+' | head -1 || true)"
  # 修 clobber bug(2026-07-09 实测):不带 OC_TS_IP 跑 --apply 曾把已注册的 tailnet 端点
  # 覆盖成 127.0.0.1 死端点还报 ✅。规则:显式 env 最高;否则【尊重既有注册】(只换端口时保 host);
  # 全无才落 127.0.0.1 默认。
  #
  # ★ 2026-07-26(ADR 0072 公网路径):**OC_BRAIN 是完整基址,优先级最高,直接用不拼装**。
  #   公网网关是 `https://mcp.<域名>`(TLS 终止在 nginx、无独立端口)——
  #   按 IP:PORT 拼会得到 `http://mcp.<域名>:8932/mcp`:协议错、端口错,又一个死端点。
  if [ -n "${OC_BRAIN:-}" ]; then
    _URL="${OC_BRAIN%/}/mcp"
  else
    _IP="${OC_TS_IP:-}"
    if [ -z "$_IP" ] && [ -n "$_CUR" ]; then
      _IP="${_CUR#*://}"; _IP="${_IP%%/*}"; _IP="${_IP%%:*}"
    fi
    _IP="${_IP:-127.0.0.1}"; _PORT="${OC_BRAIN_PORT:-8932}"; _URL="http://${_IP}:${_PORT}/mcp"
  fi
  # 经公网网关时必须带准入头,否则注册了个必然 401 的端点(手侧表现为"工具一个都没有")。
  _HDR=""
  [ -n "${OC_TOKEN:-}" ] && _HDR="Authorization: Bearer ${OC_TOKEN}"
  if [ "$_CUR" = "$_URL" ]; then
    echo "# ✓ brain-mcp 已注册 → ${_URL}(plain claude 即可用 OC)"
  else
    claude mcp remove brain-mcp >/dev/null 2>&1 || true
    if claude mcp add --scope user brain-mcp --transport http "${_URL}" ${_HDR:+--header "$_HDR"} >/dev/null 2>&1; then
      echo "# ✅ 已注册 brain-mcp(用户级)→ ${_URL}${_HDR:+(带准入头)}"
      # 探活,别假 ✅:注册了个连不上的端点必须当场喊出来
      if command -v curl >/dev/null 2>&1 && ! curl -s -o /dev/null -m 4 -w '%{http_code}' \
           ${OC_TOKEN:+-H "Authorization: Bearer ${OC_TOKEN}"} "${_URL}" 2>/dev/null | grep -qE '^(2|3|4)'; then
        echo "# ⚠️ 注册端点探活失败(${_URL})—— 经公网网关请确认 OC_BRAIN/OC_TOKEN;tailnet 请查 OC_TS_IP 与 ACL"
      fi
    else
      echo "# ⚠️ brain-mcp 自动注册失败,手动:claude mcp add --scope user brain-mcp --transport http ${_URL}${_HDR:+ --header \"$_HDR\"}"
    fi
  fi
else
  _URL="${OC_BRAIN:+${OC_BRAIN%/}/mcp}"
  _URL="${_URL:-http://${OC_TS_IP:-127.0.0.1}:${OC_BRAIN_PORT:-8932}/mcp}"
  echo "# ⚠️ 未找到 claude CLI,手动注册:claude mcp add --scope user brain-mcp --transport http ${_URL}"
fi

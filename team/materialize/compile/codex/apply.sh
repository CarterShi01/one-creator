#!/usr/bin/env bash
# team/bridge/codex/apply.sh — Codex 平台 adapter(materialize_codex)
#
# 由派发器 `team/bridge/project.sh codex --apply` 调用(TEAM_DIR 经 env 传入)。
# 物化 OC work-mode 进 Codex(CODEX_HOME):AGENTS.md(work-mode + squad 名单 + ambient 降级)
# + per-role `agents/<role>.toml`(subagents,只写本项目 squad)+ brain-mcp `codex mcp add` 注册。
#
# ★加一路 L2 = 写这一个 adapter 文件(派发器/brain-mcp/CC 全不碰)。平台能力差异都收在此:
#   · squad(ADR 0038 选 B):2026 新版 codex-cli 已支持 subagents(`~/.codex/agents/<name>.toml`)。
#     但 Codex PreToolUse 不覆盖 subagent 调用、SubagentStart 不能 block → **无 hook 硬门**(和 CC 不同);
#     故 Codex 的 squad 门 = **文件在不在**:只写 enabled 角色的 .toml,B 未配置=不写任何 = 就当没 team。
#     改 squad 要**重 apply**(Codex 无 live 门)。⚠️ 需 codex-cli 版本带 subagents(0.138.0 可能 predate);
#     spawn 是**显式-only**(无 description 自动委派)。富字段(mcp_servers/skills.config/model)待上盒核验 schema 再加。
#   · ambient:Codex 无 ambient hook → 降级成 AGENTS.md standing 指令。
#   · MCP(总闸):`codex mcp add <name> --url <URL>`(写 config.toml [mcp_servers].url),brain-mcp HTTP 直连。
#
# 跨机部署模型(2026-06-22 实测纠正):**本器在 founder 侧(Ubuntu)跑** —— 它要查脑 :8932 squad_get
#       (cockpit-only)+ 读 repo;而 Codex 盒子(Windows)**够不到 :8932**(worker 只通 :8930,设计如此)、
#       **无 repo、无 git-bash**。故:Ubuntu 跑本器(OC_CODEX_HOME=<staging>)生成 squad-filtered agents/*.toml,
#       再 **ship 到盒子 CODEX_HOME**(本次经 a-win 写文件;长久走 git/projects_sync)。别为跑本器放开 :8932 给盒子。
#       已上盒验证:codex 0.141 识别 OC 生成的 agents/<role>.toml + spawn_agent 可委派。见 docs/codex-onboarding-runbook.md。
#
# env:OC_CODEX_HOME/CODEX_HOME(目标,默认 ~/.codex)· OC_TS_IP(brain tailnet IP)·
#     OC_BRAIN_PORT(默认 8930 = worker/thin 面;座舱手设 8932)· OC_PROJECT(活动项目 slug)。
set -euo pipefail
SELF="$(readlink -f "$0" 2>/dev/null || echo "$0")"
TEAM_DIR="${TEAM_DIR:-$(cd "$(dirname "$SELF")/../../.." && pwd)}"   # render/codex/../../.. = team

python3 - "$TEAM_DIR" <<'PY'
import os, sys
import yaml

team = sys.argv[1]
HOME = os.path.expanduser(os.environ.get("OC_CODEX_HOME") or os.environ.get("CODEX_HOME") or "~/.codex")

roster = yaml.safe_load(open(os.path.join(team, "core", "roster.yaml"), encoding="utf-8")) or {}
defaults = roster.get("defaults", {}) or {}
roles = roster.get("roles", []) or []
# flat-artifact-kinds:command/hook 清单从 render/emit.py hand-global 解析(resources.yaml),策略从 capability-matrix。
sys.path.insert(0, os.path.join(team, "materialize", "compile"))
import emit as _emit
_hook_strat = _emit.emit_strategy("codex", "hook")        # degrade(Codex 无 hook → AGENTS standing)
_codex_hooks = _emit.hooks_for_hand("codex") if _hook_strat != "skip" else []

# 活动项目 slug:复用 brain-mcp 规范解析器(同 CC adapter,不另造)。
active_slug = (os.environ.get("OC_PROJECT") or "").strip()
if not active_slug:
    try:
        sys.path.insert(0, os.path.abspath(os.path.join(team, "..", "brain-mcp")))
        from project import slug_from_path  # type: ignore
        active_slug = slug_from_path(os.getcwd()) or ""
    except Exception:
        active_slug = ""

os.makedirs(HOME, exist_ok=True)

# 部署集 = 全局角色 ∪ project==活动 slug 的角色(同 CC adapter 的项目感知)。
# ADR 0034 v2:hand/project 在 labels,经 role_view 派生。
sys.path.insert(0, os.path.join(team, "materialize", "model"))
import roster_resolver as rres
deployed = []
for r in roles:
    v = rres.role_view(r, roster)
    if not v["name"] or v["hand"] == "hermes":
        continue
    proj = v["project"]
    if proj != "*" and proj != active_slug:
        continue
    deployed.append(v)

# ── squad(ADR 0038 选 B):Codex 现已支持 subagents(agents/<name>.toml)。Codex 的 PreToolUse 不覆盖
#    subagent 调用、SubagentStart 不能 block → 无 hook 硬门;故 Codex 用**文件在不在**当门:**只写 enabled
#    (本项目 squad)角色的 .toml**;选 B:squad 未配置 → 不写任何角色 .toml = 就当没 team。改 squad 要重 apply。
#    squad 真相在脑(squad_get 是 cockpit :8932 意图;deploy 是 founder 动作,查 :8932 不破 worker 失明)。
squad_roles = None   # None = 脑不可达/无法判定;[] = 明确空(B 全拦);[...] = enabled 名单
try:
    sys.path.insert(0, os.path.join(team, "materialize", "compile", "cc", "hooks", "lib"))
    import oc_mcp  # 生产侧共享 brain-mcp 客户端
    _ip = os.environ.get("OC_TS_IP", "")
    if _ip and active_slug:
        _got = oc_mcp.call(f"http://{_ip}:8932/mcp", "squad_get", {"project": active_slug}, timeout=6)
        if isinstance(_got, dict) and "enabled" in _got:
            squad_roles = list((_got.get("enabled") or {}).get("profiles") or [])
except Exception:
    squad_roles = None

# 选 B:squad 明确空 / 未配置 → 不写角色 .toml。脑不可达(None)→ 保守也不写(Codex 是远程 worker,
# 宁空不擅自全暴露 = 守 B)。enabled 角色 = squad ∩ deployed。
_deployed_names = {v["name"] for v in deployed}
_enabled = [n for n in (squad_roles or []) if n in _deployed_names]
_by_name = {v["name"]: v for v in deployed}

# 工具策略 → Codex sandbox_mode(读类=read-only,写类=workspace-write)。复用 CC tool-policy 能力分级。
_pol = {}
try:
    _pol = yaml.safe_load(open(os.path.join(team, "materialize", "compile", "cc", "tool-policy.yaml"), encoding="utf-8")) or {}
except Exception:
    _pol = {}
_role_class = _pol.get("roles", {}) or {}
_default_class = _pol.get("default", "read_only")
def _sandbox(name):
    cls = _role_class.get(name, _default_class)
    return "workspace-write" if "write" in cls else "read-only"

def _toml_str(s):
    return '"' + (s or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'

agents_dir = os.path.join(HOME, "agents")
os.makedirs(agents_dir, exist_ok=True)
_written = []
for name in _enabled:
    v = _by_name[name]
    desc = (v["description"] or "")[:300]
    dev_instr = (f"你是 OC 的「{name}」角色。在被委派的任务 scope 内完成,返回简明结果"
                 f"(做了什么 + 是否满足验收)。职责与边界:{desc}")
    toml = [f"name = {_toml_str(name)}",
            f"description = {_toml_str(desc)}",
            f"developer_instructions = {_toml_str(dev_instr)}",
            f"sandbox_mode = {_toml_str(_sandbox(name))}"]
    # 注:mcp_servers / skills.config / model 等富字段待上盒子核验 codex .toml schema 后再加(日后增强)。
    with open(os.path.join(agents_dir, f"{name}.toml"), "w", encoding="utf-8") as f:
        f.write("\n".join(toml) + "\n")
    _written.append(name)
# prune:agents/ 里属于 OC 部署角色但本次未 enable 的 .toml → 删(只动 OC 角色名,不碰用户自有)。
for name in _deployed_names:
    p = os.path.join(agents_dir, f"{name}.toml")
    if name not in _written and os.path.isfile(p):
        os.remove(p)

# AGENTS.md:Codex always-on 指令(global $CODEX_HOME/AGENTS.md;profile/project 两轴 → 单文件汇总)。
lines = [
    "# OC work-mode — Codex(generated by team/bridge/codex/apply.sh)",
    "",
    f"active project: {active_slug or '<none>'}",
    "",
    "## 你是 OC 的一只手(Codex)",
    "领脑(Hermes)派的活、干、回写;**不编排、不抢写 board 结构**(那是脑的事)。",
    "铁律:① 经 MCP 的 brain-mcp 工具领卡/回写(work_next→work_context→干→work_signal);",
    "② 发现别的角色/跨项目的活只 suggest,不自建卡;③ 只在本卡 scope 内动。",
    "",
    "## standing ambient 指令(Codex 无 hook → 由你自觉遵守;= CC 的 ambient hook 降级)",
]
# hook 降级(capability-matrix emit.hook=degrade):emit.hooks_for_hand 已过滤 enabled+hand;此处再滤 scope。
if _hook_strat == "degrade":
    for h in _codex_hooks:
        if h.get("scope", "global") != "global":
            continue
        lines.append(f"- **{h.get('intent')}**:{h.get('description', h.get('name'))}")

lines += [
    "",
    "## 记忆 / learn 轻说明",
    "若平台或用户提示要写本地记忆:只关于本机/本手偏好的留给平台原生 memory;需要跨机器、跨手、跨会话共享的项目经验,提醒用户改走 /learn 分流,或明确调用 learn_deposit 写入 OC 项目 memory。不要把同一条同时塞进本地 memory 和 OC memory。",
]

# 命令降级(capability-matrix emit.command=degrade;Codex 无 slash → 提该意图时读对应 spec 照做)。
# 清单从 emit.commands_for_hand('codex')(resources.yaml kind:command,hand∈{'*',codex}),本体在 core/commands/;
# description 从注册表取(不再解析 frontmatter surfaces)。spec 随 AGENTS.md ship 到盒子本地(盒子无 repo → 离线可读)。
cmd_dir = os.path.join(team, "core", "commands")
cmd_out = os.path.join(HOME, "oc-commands")   # 盒子本地 spec 副本(盒子无 repo → 随 AGENTS.md ship,指针指本地)
cmd_lines = []
if _emit.emit_strategy("codex", "command") == "degrade" and os.path.isdir(cmd_dir):
    os.makedirs(cmd_out, exist_ok=True)
    for _r in _emit.commands_for_hand("codex"):
        _nm = _r["name"]
        _src = os.path.join(cmd_dir, f"{_nm}.md")
        if not os.path.isfile(_src):
            continue
        txt = open(_src, encoding="utf-8").read()
        open(os.path.join(cmd_out, f"{_nm}.md"), "w", encoding="utf-8").write(txt)
        cmd_lines.append(f"- **/{_nm}**:{_r.get('description', '')}"
                         f"(无 slash;有此意图时读 `$CODEX_HOME/oc-commands/{_nm}.md` 照其步骤做)")
    for _dep in ("work.md", "team.md"):
        _dp = os.path.join(cmd_out, _dep)
        if os.path.isfile(_dp):
            os.remove(_dp)
if cmd_lines:
    lines += ["", "## 命令(Codex 无 slash → 提这意图时照对应 spec 做;spec 已随附 oc-commands/,离线可读)"] + cmd_lines

lines += [
    "",
    "## 本项目 squad(已 enable 的角色 = agents/<name>.toml;选 B:未 enable 的不在、不可委派)",
]
if _enabled:
    for name in _enabled:
        lines.append(f"- **{name}** — {_by_name[name]['description']}")
else:
    lines.append("-(空:本项目 squad 未配置 = 就当没 team;先启用需要的角色,再重 apply 才出现)")
lines += [
    "",
    "## 你的 brain-mcp 工具面(经 MCP 注入;= 你能调的意图工具)",
    "thin/worker 面(:8930):work_next/work_context/work_signal/work_alive/work_changes/work_report · "
    "learn_deposit · recall_memory/recall_notebook/recall_board(仅本人卡)。整板视野/规划/写原语**够不到**(ADR 0011 手失明)。",
    "",
]
agents_md = os.path.join(HOME, "AGENTS.md")
with open(agents_md, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

# runner(ADR 0094):无条件铺 `oc run` 进 ~/.oc/runner/(hand-neutral,不挂在 CODEX_HOME 下),
# `enabled: false` 只在配置不存在时写。装是无条件的、开不是——两道合取的机器侧。
import _shared.runner_bootstrap as _runner_bootstrap
_runner = _runner_bootstrap.deploy(team)
if _runner:
    print(f"# runner 已铺 → {_runner['dst']}" +
          (f"(新写默认配置 {_runner['config_path']},enabled: false)" if _runner["wrote_config"] else "(配置已存在,未覆盖)"))

print(f"# [codex adapter] materialize → {HOME}")
print(f"# AGENTS.md 生成(部署池 {len(deployed)} 角色 · standing ambient 降级自 resources.yaml kind:hook)")
_squad_note = ("脑不可达/未判定→保守空" if squad_roles is None else
               ("未配置=B 全拦,无 .toml" if not _enabled else f"squad={_written}"))
print(f"# agents/*.toml(subagents,只写本项目 squad,选 B):{len(_written)} 个 — {_squad_note}")
print("# skills 投影(roster.skills → CODEX_HOME/skills/<name>/SKILL.md)走 projector(ruler 后端);本器只落 AGENTS.md + MCP。")
print("#")
# brain-mcp 注册:同机有 codex CLI + 有真端点 → **自动注册**(像 CC apply 那样,无需人再敲);
# 否则(跨机 / 没 codex / 没端点)→ 打印命令供复制到 codex 主机跑。
#
# ★ 2026-07-26(ADR 0072 公网路径):OC_BRAIN 是**完整基址**,优先级最高、直接用不拼装。
#   公网网关是 `https://mcp.<域名>`(TLS 终止在 nginx、无独立端口)——
#   按 IP:PORT 拼会得到 `http://mcp.<域名>:8930/mcp`:协议错、端口错,又一个死端点。
import shutil, subprocess
_brain = (os.environ.get("OC_BRAIN", "") or "").rstrip("/")
_ip = os.environ.get("OC_TS_IP", "")
_port = os.environ.get("OC_BRAIN_PORT", "8930")
_tok = os.environ.get("OC_TOKEN", "")
if _brain:
    _url = f"{_brain}/mcp"
    _have_ep = True
else:
    _url = f"http://{_ip or '<OC_TS_IP>'}:{_port}/mcp"
    _have_ep = bool(_ip)
# 经公网网关时必须带准入头,否则注册了个必然 401 的端点(手侧表现为"工具一个都没有")。
_hdr = ["--header", f"Authorization: Bearer {_tok}"] if _tok else []
_hdr_hint = f' --header "Authorization: Bearer $OC_TOKEN"' if _tok else ""
if _have_ep and shutil.which("codex"):
    subprocess.run(["codex", "mcp", "remove", "brain-mcp"], capture_output=True)
    _r = subprocess.run(["codex", "mcp", "add", "brain-mcp", "--url", _url] + _hdr,
                        capture_output=True, text=True)
    if _r.returncode == 0:
        print(f"# ✅ 自动注册 brain-mcp → {_url}{'(带准入头)' if _tok else ''}(本机 codex)")
    else:
        # 老版 codex 可能不认 --header:退一步不带头重试,并如实说清后果
        _r2 = subprocess.run(["codex", "mcp", "add", "brain-mcp", "--url", _url],
                             capture_output=True, text=True) if _hdr else _r
        if _hdr and _r2.returncode == 0:
            print(f"# ⚠ 本机 codex 不支持 --header,已注册无头端点 → {_url}")
            print("#   经公网网关会 401。升级 codex,或改用 tailnet 直连端点。")
        else:
            print(f"# ⚠ 自动注册失败(rc={_r.returncode}):{(_r.stderr or '').strip()[:140]}")
            print(f"#   手动:codex mcp add brain-mcp --url {_url}{_hdr_hint}")
else:
    print("# ⬇ 注册脑(本机无 codex CLI 或未设端点 → 复制到 codex 主机跑):")
    print(f"codex mcp add brain-mcp --url {_url}{_hdr_hint}")
PY

# resources.yaml 里 mcp targets 命中 codex 的外部 MCP → 复用派发器 generate 段(已输出真 `codex mcp add` 命令)。
exec env -u TEAM_DIR bash "$TEAM_DIR/materialize/compile/dispatch.sh" codex
